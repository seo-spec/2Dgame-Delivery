"""실제 구역에 서 있는 고객의 표정과 수령·배송 안내 표시."""

import ctypes
from importlib import import_module

from game.systems.delivery import select_delivery_target
from game.systems.stage import StageState
from game.ui.progress_hud import PICKUP_BLUE
from game.world.npc_art import load_npc_sheet


_pico = import_module('pico2d.pico2d')
ICON_SIZE = 24
NORMAL = (187, 178, 145)
ACTIVE = (244, 205, 112)
COMPLETE = (139, 175, 151)
MOOD_COLUMNS = {'만족': 0, '보통': 1, '불만': 2}
# 초기화 시 텍스처로 준비할 단순 UI 기호: 수령 화살표, 배송 핀, 복귀 집, 완료 체크.
GLYPHS = {
    'waiting': ('............', '.....##.....', '.....##.....', '.....##.....',
                '.....##.....', '.....##.....', '.....##.....', '............',
                '.....##.....', '.....##.....', '............', '............'),
    'pickup': ('............', '.....##.....', '.....##.....', '.....##.....',
               '...######...', '....####....', '.....##.....', '............',
               '..##....##..', '..##....##..', '..########..', '............'),
    'delivery': ('............', '....####....', '...######...', '..###..###..',
                 '..###..###..', '..########..', '...######...', '....####....',
                 '.....##.....', '.....##.....', '............', '............'),
    'return': ('............', '.....##.....', '....####....', '...######...',
               '..########..', '.###....###.', '..##....##..', '..##.##.##..',
               '..##.##.##..', '..########..', '............', '............'),
    'complete': ('............', '............', '.........##.', '........###.',
                 '.......###..', '..##..###...', '..######....', '...####.....',
                 '....##......', '............', '............', '............'),
}


def _image(width, height, rectangles):
    pixels = bytearray(width * height * 4)
    for left, bottom, right, top in rectangles:
        stripe = b'\xff\xff\xff\xff' * (right - left)
        for y in range(bottom, top):
            offset = ((height - 1 - y) * width + left) * 4
            pixels[offset:offset + len(stripe)] = stripe
    texture = _pico.SDL_CreateTexture(
        _pico.renderer, _pico.SDL_PIXELFORMAT_ABGR8888,
        _pico.SDL_TEXTUREACCESS_STATIC, width, height)
    if not texture:
        raise OSError('배송 위치 텍스처를 만들지 못했습니다.')
    buffer = ctypes.create_string_buffer(bytes(pixels))
    updated = _pico.SDL_UpdateTexture(texture, None, buffer, width * 4)
    blended = _pico.SDL_SetTextureBlendMode(texture, _pico.SDL_BLENDMODE_BLEND)
    if updated != 0 or blended != 0:
        _pico.SDL_DestroyTexture(texture)
        raise OSError('배송 위치 텍스처를 준비하지 못했습니다.')
    _pico.SDL_SetTextureScaleMode(texture, 0)
    return _pico.Image(texture)


class ZoneMarkers:
    def __init__(self, camera, motorcycle, controller, delivery_houses, pickup_bounds):
        self.camera = camera
        self.motorcycle = motorcycle
        self.controller = controller
        self.delivery_houses = delivery_houses
        self.pickup_bounds = pickup_bounds
        self.customers = {}
        for variant in range(2):
            try:
                image = load_npc_sheet('customer',variant)
                _pico.SDL_SetTextureScaleMode(image.texture, 0)
                self.customers[variant] = image
            except OSError as error:
                print(f'[배송 고객 이미지] 다른 외형 또는 바닥 기호 사용: {error}')
        self.icons = {
            kind: _image(12, 12, [(x, 11 - row, x + 1, 12 - row)
                                 for row, line in enumerate(lines)
                                 for x, pixel in enumerate(line) if pixel == '#'])
            for kind, lines in GLYPHS.items()
        }
        self.frames = {}
        self.waiting_plate = _image(20, 24, [(0, 0, 20, 24)])
        self.positions = {}
        self.customer_positions = {}
        self.customer_variants = {}
        left, bottom, right, _ = pickup_bounds
        # 배달소의 수령 구역은 건물 북쪽에 연결되어 있다.
        self._prepare(pickup_bounds, ((left + right) / 2, bottom - 1))
        for index, house in enumerate(delivery_houses):
            bounds = house.get_zone_bounds()
            if bounds is not None:
                self._prepare(bounds, (house.x, house.y))
                # 배송지 순서대로 남녀 외형을 섞고 실행 중에는 고정한다.
                self.customer_variants[tuple(bounds)] = index % 2
        for house in delivery_houses:
            if house.pickup is not None and house.pickup not in self.positions:
                left, _, right, top = house.pickup
                self._prepare(house.pickup, ((left + right) / 2, top + 1))

    def _prepare(self, bounds, building):
        left, bottom, right, top = bounds
        width, height = round(right - left), round(top - bottom)
        key = (width, height)
        if key not in self.frames:
            length = min(14, width // 4, height // 4)
            rectangles = []
            for x in (0, width - length):
                rectangles.extend(((x, 0, x + length, 2),
                                   (x, height - 2, x + length, height)))
            for y in (0, height - length):
                rectangles.extend(((0, y, 2, y + length),
                                   (width - 2, y, width, y + length)))
            self.frames[key] = _image(width, height, rectangles)
        inset = ICON_SIZE / 2 + 4
        candidates = [(x, y) for x in (left + inset, right - inset)
                      for y in (bottom + inset, top - inset)]
        # 입구 중심은 비우고 건물에서 먼 구역 안쪽 모서리를 우선한다.
        self.positions[tuple(bounds)] = tuple(sorted(
            candidates, key=lambda point: (point[0] - building[0]) ** 2
            + (point[1] - building[1]) ** 2, reverse=True))
        x, y = self.positions[tuple(bounds)][0]
        # 고객은 이동하지 않는 시각적 안내다. 발과 몸이 기존 구역 안에 들어오게 맞춘다.
        self.customer_positions[tuple(bounds)] = (
            right - 20,
            max(bottom + 8, min(top - 58, y)))

    def update(self):
        pass

    @staticmethod
    def _tint(image, color, alpha):
        _pico.SDL_SetTextureColorMod(image.texture, *color)
        _pico.SDL_SetTextureAlphaMod(image.texture, alpha)

    def _draw_marker(self, bounds, kind, active=False, mood='보통', show_customer=True):
        left, bottom, right, top = bounds
        camera = self.camera
        sx, sy = camera.world_to_screen(left, bottom)
        ex, ey = camera.world_to_screen(right, top)
        # 머리 위 미배송 표시가 보이는 동안에는 구역이 화면 아래로 나가도 그린다.
        extra_top = 26 if show_customer and kind == 'delivery' and self.customers else 0
        if (ex <= camera.viewport_left or sx >= camera.viewport_left + camera.viewport_width
                or ey + extra_top <= camera.viewport_bottom
                or sy >= camera.viewport_bottom + camera.viewport_height):
            return
        color = COMPLETE if kind == 'complete' else ACTIVE if active else NORMAL
        if kind == 'pickup' and self.controller.can_deliver():
            color = PICKUP_BLUE
        alpha = 130 if kind == 'complete' else 255 if active else 195
        frame = self.frames[(round(right - left), round(top - bottom))]
        self._tint(frame, color, alpha)
        frame.draw((sx + ex) / 2, (sy + ey) / 2, right - left, top - bottom)
        # 기다리는 고객은 배송지에만 표시한다. 배달소는 수령·복귀 기호를 사용한다.
        if show_customer and self.customers and kind in ('delivery', 'complete'):
            variant = self.customer_variants[tuple(bounds)]
            customer = self.customers.get(variant)
            if customer is None:
                customer = next(iter(self.customers.values()))
            x, y = self.customer_positions[tuple(bounds)]
            cx, cy = camera.world_to_screen(x, y)
            column = MOOD_COLUMNS.get(mood, 1)
            frame_width = customer.w // 3
            # 세 표정은 같은 캔버스·발 높이로 제작해 전환 시 위치가 바뀌지 않는다.
            _pico.SDL_SetTextureAlphaMod(customer.texture, 210 if kind == 'complete' else 255)
            customer.clip_draw(column * frame_width, 0, frame_width, customer.h,
                               round(cx), round(cy + 28), 64, 64)
            if kind == 'delivery':
                # 거리와 무관한 미배송 표시. 배송 완료가 되면 즉시 사라진다.
                self._tint(self.waiting_plate, (25, 40, 57), 240)
                self.waiting_plate.draw(round(cx), round(cy + 72), 20, 24)
                waiting = self.icons['waiting']
                self._tint(waiting, ACTIVE, 255)
                waiting.draw(round(cx), round(cy + 72), 20, 20)
            # 얼굴을 가리지 않는 옆쪽의 작은 역할 기호. 배송의 주 표시는 고객 자체다.
            if kind != 'delivery' or active:
                badge = self.icons[kind]
                self._tint(badge, color, 255)
                badge.draw(round(cx + 22), round(cy + 22), 16, 16)
            return
        icon = self.icons[kind]
        self._tint(icon, color, alpha)
        for x, y in self.positions[tuple(bounds)]:
            # 차체에 가려지는 기호는 다른 모서리로 옮긴다.
            clearance = self.motorcycle.collision_radius + ICON_SIZE / 2 + 4
            if ((x - self.motorcycle.x) ** 2 + (y - self.motorcycle.y) ** 2
                    < clearance ** 2):
                continue
            ix, iy = camera.world_to_screen(x, y)
            if (ix - ICON_SIZE / 2 < camera.viewport_left
                    or ix + ICON_SIZE / 2 > camera.viewport_left + camera.viewport_width
                    or iy - ICON_SIZE / 2 < camera.viewport_bottom
                    or iy + ICON_SIZE / 2 > camera.viewport_bottom + camera.viewport_height):
                continue
            icon.draw(round(ix), round(iy), ICON_SIZE, ICON_SIZE)
            break

    def notice_bounds(self):
        """안내 배너가 피해야 할 고객 몸체와 머리 위 표시의 화면 사각형."""
        if self.controller.state == StageState.WAITING or not self.customers:
            return []
        bounds = []
        for house in self.delivery_houses:
            if house.accepted_at is None:
                continue
            zone = house.get_zone_bounds()
            if zone is None:
                continue
            x, y = self.customer_positions[tuple(zone)]
            sx, sy = self.camera.world_to_screen(x, y)
            bounds.append((sx - 40, sy - 10, sx + 42, sy + (64 if house.delivered else 86)))
        return bounds

    def draw(self):
        state = self.controller.state
        left, bottom, right, top = self.pickup_bounds
        inside = left <= self.motorcycle.x <= right and bottom <= self.motorcycle.y <= top
        if state == StageState.WAITING:
            self._draw_marker(self.pickup_bounds, 'pickup', inside)
            # 수령 전에는 배달소만 안내하고 목적지 바닥선·기호도 공개하지 않는다.
            return
        elif state == StageState.RETURNING:
            self._draw_marker(self.pickup_bounds, 'return', inside)
        target = (select_delivery_target(self.delivery_houses, self.motorcycle.cargo_list,
                                        self.motorcycle.x, self.motorcycle.y)
                  if self.controller.can_deliver() else None)
        for house in self.delivery_houses:
            if house.accepted_at is None:
                if state == StageState.DELIVERING:
                    self._draw_marker(house.pickup, 'pickup', house.offer_at(self.motorcycle.x, self.motorcycle.y))
                continue
            bounds = house.get_zone_bounds()
            if bounds is not None:
                if house.delivered:
                    mood = house.delivered_mood or '보통'
                elif state == StageState.WAITING:
                    mood = '보통'
                else:
                    mood = house.get_customer_mood(self.controller.elapsed_time)
                self._draw_marker(bounds, 'complete' if house.delivered else 'delivery',
                                  house is target, mood, show_customer=state != StageState.WAITING)
