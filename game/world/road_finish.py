"""출발지 블록의 잔디·도로·포장을 초기화 시 합성하는 정적 도트 재질."""

import ctypes
from importlib import import_module
from time import perf_counter

from game.world.road_geometry import GRASS_COLOR, MARKING_COLOR, SIDEWALK_COLOR
from game.world.ground_materials import asphalt_shade, grass_color
from game.world.start_scene_art import ground_strength, ground_tint, TINTS
from game.world import ground_cache
from game.core import loading_feedback
from game.world.neighborhood_finish import paint_neighborhood


_pico = import_module('pico2d.pico2d')
ASPHALT_TINT = (65, 72, 75)
PAINT_TINT = (224, 217, 196)
_last_event_pump = 0.0


def _pump_loading_events():
    """창 메시지를 처리하고, 로딩 화면이 연결되어 있으면 입력/표시도 갱신한다."""
    global _last_event_pump
    now = perf_counter()
    if now - _last_event_pump >= 0.05:
        _pico.SDL_PumpEvents()
        loading_feedback.checkpoint()
        _last_event_pump = now


class RoadFinish:
    def __init__(self, road_map, config, *, prepare_texture=True):
        self.camera = road_map.camera
        self.ground_bounds = (0, 0, road_map.width, road_map.height)
        self.palette = road_map.config.get('ground_palette', {})
        self.left, self.bottom, right, top = config['bounds']
        # 합성 시 이웃 2px도 읽고 출력 시에는 잘라 내부 경계의 연석/음영을 일치시킨다.
        self.padding = 0 if config.get('entrance_only') else 2
        self.left -= self.padding
        self.bottom -= self.padding
        right += self.padding
        top += self.padding
        self.width = right - self.left
        self.height = top - self.bottom
        # 월드 끝에는 이어질 바깥 지면이 없으므로 불필요한 기본색 띠를 만들지 않는다.
        self.fade_bounds = config.get('fade_bounds', config['bounds'])
        fade_left, fade_bottom, fade_right, fade_top = self.fade_bounds
        self.fade_edges = (fade_left > 0, fade_right < road_map.width,
                           fade_bottom > 0, fade_top < road_map.height)
        self.image = None
        _pump_loading_events()
        try:
            entry = ground_cache.cache_entry(road_map, config)
            path = ground_cache.CACHE_DIR / entry['name']
        except OSError:
            path = None
        cached = ground_cache.read_pixels(path, self.width * self.height * 4, entry) if path else None
        self.cache_hit = cached is not None
        self.cache_saved = None
        if self.cache_hit:
            if prepare_texture:
                self.image = self._upload(cached)
            return
        pixels = self._compose(road_map, config)
        if prepare_texture:
            self.image = self._upload(pixels)
        self.cache_saved = ground_cache.write_pixels(path, pixels, entry) if path else False

    def _compose(self, road_map, config):
        """실행 시 누락 복구와 오프라인 준비가 공유하는 기존 픽셀 합성."""
        mask = self._road_mask(road_map.road_surface.rectangles)
        if config.get('entrance_only'):
            # 기존 재질 구역 밖에서는 진입부만 작은 투명 텍스처에 합성한다.
            pixels = bytearray(bytes((*GRASS_COLOR, 0)) * (self.width * self.height))
            self._paint_entrances(pixels, mask, road_map, config)
            return pixels
        quiet = self._quiet_mask(road_map)
        pixels = self._material_pixels(mask, quiet, config['fade_width'])
        sidewalk = self._paint_paving(pixels, mask, quiet, road_map, config)
        for layout in [config.get('city_blocks'), config.get('neighborhood'),
                       *config.get('neighborhoods', [])]:
            paint_neighborhood(self, pixels, mask, quiet, sidewalk,
                               layout, _pump_loading_events)
        self._paint_entrances(pixels, mask, road_map, config)
        self._paint_markings(pixels, mask, quiet, road_map)
        self._paint_extra_markings(pixels, mask, road_map)
        return pixels

    def _paint_extra_markings(self, pixels, mask, road_map):
        for marking in road_map.config.get('road_markings', []):
            left,bottom,right,top = marking['bounds']
            for wy in range(max(self.bottom,bottom), min(self.bottom+self.height,top)):
                if wy % 16 == 0:
                    _pump_loading_events()
                row = self.height-1-(wy-self.bottom)
                for wx in range(max(self.left,left), min(self.left+self.width,right)):
                    index = row*self.width+wx-self.left
                    if mask[index]:
                        color = marking.get('color', PAINT_TINT)
                        pixels[index*4:index*4+3] = bytes(color)

    def _road_mask(self, rectangles):
        """반열린 월드 사각형을 표시용 마스크로 변환한다. 판정 데이터는 수정하지 않는다."""
        mask = bytearray(self.width * self.height)
        for left, bottom, right, top in rectangles:
            x1 = max(0, round(left - self.left))
            x2 = min(self.width, round(right - self.left))
            y1 = max(0, round(bottom - self.bottom))
            y2 = min(self.height, round(top - self.bottom))
            if x1 >= x2 or y1 >= y2:
                continue
            stripe = b'\x01' * (x2 - x1)
            for y in range(y1, y2):
                if y % 16 == 0:
                    _pump_loading_events()
                start = (self.height - 1 - y) * self.width + x1
                mask[start:start + len(stripe)] = stripe
        return mask

    @staticmethod
    def _fade_alpha(position, extent, fade_width, fade_start=True, fade_end=True):
        ratio = min(1.0, (position + 0.5) / fade_width if fade_start else 1.0,
                    (extent - position - 0.5) / fade_width if fade_end else 1.0)
        return round(255 * ratio * ratio * (3 - 2 * ratio))

    def _quiet_mask(self, road_map):
        """출발 위치와 실제 상호작용 구역 주변의 표시용 여백."""
        spawn_x, spawn_y = road_map.spawn
        rectangles = [(spawn_x - 70, spawn_y - 70, spawn_x + 70, spawn_y + 70)]
        for building in road_map.config['buildings']:
            for key in ('pickup_zone', 'delivery_zone'):
                zone = building.get(key)
                if zone is None:
                    continue
                x = building['position'][0] + zone['offset'][0]
                y = building['position'][1] + zone['offset'][1]
                half_w, half_h = zone['size'][0] / 2 + 12, zone['size'][1] / 2 + 12
                rectangles.append((x - half_w, y - half_h, x + half_w, y + half_h))
        return self._road_mask(rectangles)

    def _tint(self, wx, wy, color, material, base=None):
        tinted = ground_tint(wx, wy, color, material, base, bounds=self.ground_bounds)
        if material in self.palette and self._strength(wx, wy):
            tinted = tuple(max(0, min(255, c + target - original))
                           for c, target, original in zip(tinted, self.palette[material], TINTS[material]))
        return tinted

    def _strength(self, wx, wy):
        return ground_strength(wx, wy, self.ground_bounds)

    def _grass_color(self, wx, wy, quiet):
        return self._tint(wx, wy, grass_color(wx, wy, quiet), 'grass', GRASS_COLOR)

    def _material_pixels(self, mask, quiet, fade_width):
        pixels = bytearray(self.width * self.height * 4)
        red, green, blue = ASPHALT_TINT
        fade_x, fade_y = self._fade_axes(fade_width)
        cells = {}
        previous_grid_y = None
        for row in range(self.height):
            if row % 16 == 0:
                _pump_loading_events()
            world_y = self.bottom + self.height - 1 - row
            grid_y = world_y // 2
            if grid_y != previous_grid_y:
                cells.clear()
                previous_grid_y = grid_y
            for x in range(self.width):
                index = row * self.width + x
                wx = self.left + x
                alpha = min(fade_x[x], fade_y[row])
                alpha = max(alpha, round(255 * self._strength(wx, world_y)))
                edge = (mask[index] and 2 <= x < self.width - 2
                        and 2 <= row < self.height - 2
                        and not (mask[index - 2] and mask[index + 2]
                                 and mask[index - self.width * 2] and mask[index + self.width * 2]))
                # 재질은 월드2px 단위다. 마스크·조용한 구역·연석·알파가 같은
                # 셀에서만 RGBA를 공유해 경계의 실제 1px 차이는 보존한다.
                key = (wx // 2, mask[index], quiet[index], bool(edge), alpha)
                rgba = cells.get(key)
                if rgba is None:
                    if not mask[index]:
                        color = self._grass_color(wx, world_y, quiet[index])
                    else:
                        shade = asphalt_shade(wx, world_y, quiet[index]) - (2 if edge else 0)
                        color = self._tint(wx, world_y,
                                            (red + shade, green + shade, blue + shade),
                                            'asphalt', ASPHALT_TINT)
                    rgba = bytes((*color, alpha))
                    cells[key] = rgba
                pixels[index * 4:index * 4 + 4] = rgba
        return pixels

    def _fade_axes(self, fade_width):
        """페이드는 구역의 내부 경계 대신 전체 적용 범위 바깥쪽에만 둔다."""
        left, bottom, right, top = self.fade_bounds
        fade_x = [self._fade_alpha((self.left + x) // 2 * 2 - left, right - left,
                                   fade_width, *self.fade_edges[:2])
                  for x in range(self.width)]
        fade_y = [self._fade_alpha((self.bottom + self.height - 1 - row) // 2 * 2 - bottom,
                                   top - bottom, fade_width, *self.fade_edges[2:])
                  for row in range(self.height)]
        return fade_x, fade_y

    def _paint_paving(self, pixels, road_mask, quiet, road_map, config):
        size = road_map.tile_size
        rectangles = [
            (tx * size + left, ty * size + bottom,
             tx * size + right + 1, ty * size + top + 1)
            for tx, ty, connection in road_map.tiles
            for left, bottom, right, top, color in road_map.geometry.tiles[connection]
            if color == SIDEWALK_COLOR
        ]
        for path in road_map.config.get('access_paths', []):
            left, bottom, right, top = path['bounds']
            rectangles.append((left, bottom, right, top + 1))
        sidewalk = self._road_mask(rectangles)
        forecourt = config.get('forecourt')
        yard = self._road_mask([forecourt['bounds']]) if forecourt else bytearray(len(sidewalk))
        fade_x, fade_y = self._fade_axes(config['fade_width'])
        for row in range(self.height):
            if row % 16 == 0:
                _pump_loading_events()
            wy = self.bottom + self.height - 1 - row
            for x in range(self.width):
                index = row * self.width + x
                if road_mask[index] or not (sidewalk[index] or yard[index]):
                    continue
                wx = self.left + x
                is_walk = bool(sidewalk[index])
                # 월드 좌표에 고정해 타일 경계와 카메라 이동에서 무늬를 이어 준다.
                block_w, block_h = (24, 24) if is_walk else (32, 32)
                block_row, local_y = divmod(wy, block_h)
                block_col, local_x = divmod(wx + (block_row % 2) * (block_w // 2), block_w)
                variation = (((block_col * 37 ^ block_row * 61) & 3) - 1) * 2
                shade = variation
                if local_x < 2 or local_y < 2:
                    shade -= 8 if is_walk else 5
                elif local_x < 4 or local_y >= block_h - 2:
                    shade += 4
                elif local_x >= block_w - 2 or local_y < 4:
                    shade -= 2
                if quiet[index]:
                    shade //= 3
                tint = (200, 189, 164) if is_walk else (166, 166, 151)
                tint = self._tint(wx, wy, tint, 'sidewalk' if is_walk else 'yard')
                alpha = min(fade_x[x], fade_y[row])
                alpha = max(alpha, round(255 * self._strength(wx, wy)))
                if is_walk:
                    # 차도 쪽 2px 면은 연석으로 표현한다. 모서리에서도 같은 마스크를 쓴다.
                    neighbors = (
                        (x >= 2, index - 2, 7),
                        (x < self.width - 2, index + 2, -10),
                        (row >= 2, index - self.width * 2, -10),
                        (row < self.height - 2, index + self.width * 2, 7),
                    )
                    curb = [tone for valid, adjacent, tone in neighbors
                            if valid and road_mask[adjacent]]
                    if curb:
                        shade = sum(curb) // len(curb)
                    else:
                        # 잔디와 맞닿는 바깥 2px은 낮은 대비의 이음부로 정리한다.
                        for valid, adjacent, _ in neighbors:
                            if valid and not sidewalk[adjacent] and not yard[adjacent]:
                                shade -= 3
                                break
                else:
                    left, bottom, right, top = forecourt['bounds']
                    edge = min(wx - left + 0.5, right - wx - 0.5,
                               wy - bottom + 0.5, top - wy - 0.5)
                    # 작업 마당의 외곽만 잔디로 짧게 섞고 보도와 차도는 우선 유지한다.
                    ratio = min(1.0, max(0.0, edge / forecourt['edge_fade']))
                    blend = ratio * ratio * (3 - 2 * ratio)
                    grass = self._grass_color(wx, wy, quiet[index])
                    # 외곽은 새 잔디와 먼저 섞은 뒤 구역 전체의 페이드를 적용한다.
                    color = tuple(round(base * (1 - blend) + (channel + shade) * blend)
                                  for base, channel in zip(grass, tint))
                    pixels[index * 4:index * 4 + 4] = bytes((*color, alpha))
                    continue
                pixels[index * 4:index * 4 + 4] = bytes(
                    (*[channel + shade for channel in tint], alpha))

        return sidewalk

    def _paint_entrances(self, pixels, road_mask, road_map, config):
        """표시용 진입부만 합성한다. RoadSurface나 건물 판정에 등록하지 않는다."""
        buildings = {item.get('id') for item in road_map.config['buildings']}
        for path in config.get('entry_paths', []):
            if path.get('standalone', False) and not config.get('entrance_only'):
                continue
            if path['building_id'] not in buildings:
                continue
            for bounds, is_step in ((path['bounds'], False), (path['threshold'], True)):
                left, bottom, right, top = bounds
                x1, x2 = max(self.left, left), min(self.left + self.width, right)
                y1, y2 = max(self.bottom, bottom), min(self.bottom + self.height, top)
                tint = (205, 191, 160) if is_step else (179, 174, 154)
                for wy in range(y1, y2):
                    if wy % 16 == 0:
                        _pump_loading_events()
                    row = self.height - 1 - (wy - self.bottom)
                    for wx in range(x1, x2):
                        index = row * self.width + wx - self.left
                        if road_mask[index]:
                            continue
                        local_x, local_y = wx - left, wy - bottom
                        shade = 0
                        if is_step:
                            shade = 5 if local_y >= top - bottom - 2 else -6 if local_y < 2 else 0
                        elif local_x % 24 < 2 or local_y % 16 < 2:
                            shade = -5
                        elif local_x % 24 < 4 or local_y % 16 >= 14:
                            shade = 3
                        offset = index * 4
                        # 독립 진입부도 기본 작업 마당과 같은 v2 재료를 쓴다.
                        base = tint if is_step else self._tint(wx, wy, tint, 'yard')
                        color = tuple(channel + shade for channel in base)
                        # 진입부 바깥2px은 기존 지면과 섞어 잔디 위에 얹힌 느낌을 줄인다.
                        if not is_step and min(local_x, right - wx - 1) < 2:
                            background = (self._grass_color(wx, wy, True)
                                          if config.get('entrance_only')
                                          else pixels[offset:offset + 3])
                            color = tuple((channel + background[c]) // 2
                                          for c, channel in enumerate(color))
                        pixels[offset:offset + 3] = bytes(color)
                        if config.get('entrance_only'):
                            pixels[offset + 3] = 255

    def _paint_markings(self, pixels, mask, quiet, road_map):
        for tile_x, tile_y, connection in road_map.tiles:
            for x1, y1, x2, y2, color in road_map.geometry.tiles[connection]:
                if color != MARKING_COLOR:
                    continue
                # 두꺼운 정지선·횡단보도는 중심을 유지하며 양쪽을 각각 1px 줄인다.
                width, height = x2 - x1 + 1, y2 - y1 + 1
                if min(width, height) >= 5:
                    if width <= height:
                        x1, x2 = x1 + 1, x2 - 1
                    else:
                        y1, y2 = y1 + 1, y2 - 1
                left = max(0, round(tile_x * road_map.tile_size + x1 - self.left))
                right = min(self.width, round(tile_x * road_map.tile_size + x2 + 1 - self.left))
                bottom = max(0, round(tile_y * road_map.tile_size + y1 - self.bottom))
                top = min(self.height, round(tile_y * road_map.tile_size + y2 + 1 - self.bottom))
                for y in range(bottom, top):
                    if y % 16 == 0:
                        _pump_loading_events()
                    row = self.height - 1 - y
                    for x in range(left, right):
                        index = row * self.width + x
                        if mask[index]:
                            wx, wy = self.left + x, self.bottom + y
                            pixels[index * 4:index * 4 + 3] = bytes(
                                self._tint(wx, wy, PAINT_TINT, 'marking'))

    def _upload(self, pixels):
        renderer = getattr(_pico, 'renderer', None)
        if not renderer:
            raise OSError('도로 재질을 준비할 렌더러가 없습니다.')
        texture = _pico.SDL_CreateTexture(
            renderer, _pico.SDL_PIXELFORMAT_ABGR8888,
            _pico.SDL_TEXTUREACCESS_STATIC, self.width, self.height,
        )
        if not texture:
            raise OSError('도로 재질 텍스처를 만들지 못했습니다.')
        buffer = ctypes.create_string_buffer(bytes(pixels))
        updated = _pico.SDL_UpdateTexture(texture, None, buffer, self.width * 4)
        blended = _pico.SDL_SetTextureBlendMode(texture, _pico.SDL_BLENDMODE_BLEND)
        if updated != 0 or blended != 0:
            _pico.SDL_DestroyTexture(texture)
            raise OSError('도로 재질 텍스처를 준비하지 못했습니다.')
        _pico.SDL_SetTextureScaleMode(texture, 0)
        return _pico.Image(texture)

    def draw(self):
        left, bottom = self.camera.world_to_screen(self.left + self.padding,
                                                   self.bottom + self.padding)
        width = self.width - 2 * self.padding
        height = self.height - 2 * self.padding
        camera = self.camera
        if (left + width <= camera.viewport_left
                or left >= camera.viewport_left + camera.viewport_width
                or bottom + height <= camera.viewport_bottom
                or bottom >= camera.viewport_bottom + camera.viewport_height):
            return
        self.image.clip_draw(self.padding, self.padding, width, height,
                             round(left) + width / 2, round(bottom) + height / 2,
                             width, height)
