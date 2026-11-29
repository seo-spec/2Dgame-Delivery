"""구역별 고정 파일과 manifest로 관리하는 표시용 지면 캐시."""
import ast
from hashlib import sha256
import json
from pathlib import Path
import re
import tempfile
import zlib

ROOT = Path(__file__).resolve().parents[2]
CACHE_DIR = ROOT / '.tmp/ground-cache'
BUNDLED_CACHE_DIR = ROOT / 'assets/ground/title_match_v2'
VERSION = 2


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _rules(road_map):
    cached = getattr(road_map, '_ground_rules_signature', None)
    if cached is not None:
        return cached
    selected = {
        'road_finish.py': {'ASPHALT_TINT', 'PAINT_TINT', '_compose', '_road_mask', '_fade_alpha',
                           '_quiet_mask', '_grass_color', '_tint', '_strength', '_material_pixels', '_fade_axes',
                           '_paint_paving', '_paint_entrances', '_paint_markings', '_paint_extra_markings'},
        'start_scene_art.py': {'GROUND_BOUNDS', 'TINTS', 'ground_strength', 'ground_tint',
                               '_solid_ground_tint'},
        'road_geometry.py': {'GRASS_COLOR', 'SIDEWALK_COLOR', 'MARKING_COLOR'},
    }
    parts = []
    for filename in (*selected, 'ground_materials.py', 'neighborhood_finish.py'):
        tree = ast.parse((ROOT / 'game/world' / filename).read_text(encoding='utf-8'))
        nodes = []
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.Assign)):
                continue
            names = ({node.name} if isinstance(node, ast.FunctionDef)
                     else {t.id for t in node.targets if isinstance(t, ast.Name)})
            if filename not in selected and node not in tree.body:
                continue
            if filename in selected and not names.intersection(selected[filename]):
                continue
            if isinstance(node, ast.FunctionDef):
                node.decorator_list = []
                if (node.body and isinstance(node.body[0], ast.Expr)
                        and isinstance(node.body[0].value, ast.Constant)
                        and isinstance(node.body[0].value.value, str)):
                    node.body.pop(0)
            nodes.append(ast.dump(node, include_attributes=False))
        parts.append((filename, nodes))
    result = _digest(parts)
    road_map._ground_rules_signature = result
    return result


def cache_entry(road_map, config):
    """실제 지면 입력만 해당 구역의 합성 여백까지 추출한다."""
    padding = 0 if config.get('entrance_only') else 2
    left, bottom, right, top = config['bounds']
    region = (left - padding, bottom - padding, right + padding, top + padding)
    width, height = region[2] - region[0], region[3] - region[1]

    def intersects(bounds):
        return (bounds[0] < region[2] and bounds[2] > region[0]
                and bounds[1] < region[3] and bounds[3] > region[1])

    def mask_rectangles(rectangles):
        result = set()
        for l, b, r, t in rectangles:
            bounds = (max(0, round(l - region[0])), max(0, round(b - region[1])),
                      min(width, round(r - region[0])), min(height, round(t - region[1])))
            if bounds[0] < bounds[2] and bounds[1] < bounds[3]:
                result.add(bounds)
        return sorted(result)

    inputs = {'region': region, 'rules': _rules(road_map),
              'world_size': [road_map.width, road_map.height],
              'palette': road_map.config.get('ground_palette', {}),
              'roads': mask_rectangles(road_map.road_surface.rectangles),
              'entrance_only': bool(config.get('entrance_only'))}
    ids = {building.get('id') for building in road_map.config['buildings']}
    entries = []
    for path in config.get('entry_paths', []):
        if path['building_id'] not in ids or (path.get('standalone') and not config.get('entrance_only')):
            continue
        entries.extend((step, path[key]) for key, step in (('bounds', False), ('threshold', True))
                       if intersects(path[key]))
    inputs['entries'] = entries
    if not config.get('entrance_only'):
        sx, sy = road_map.spawn
        quiet = [(sx - 70, sy - 70, sx + 70, sy + 70)]
        for building in road_map.config['buildings']:
            for key in ('pickup_zone', 'delivery_zone'):
                zone = building.get(key)
                if zone:
                    x, y = [a + b for a, b in zip(building['position'], zone['offset'])]
                    hw, hh = [value / 2 + 12 for value in zone['size']]
                    quiet.append((x - hw, y - hh, x + hw, y + hh))
        inputs['quiet'] = mask_rectangles(quiet)
        sidewalks, markings = [], []
        from game.world.road_geometry import SIDEWALK_COLOR, MARKING_COLOR
        for tx, ty, connection in road_map.tiles:
            for l, b, r, t, color in road_map.geometry.tiles[connection]:
                if color == MARKING_COLOR:
                    w, h = r - l + 1, t - b + 1
                    if min(w, h) >= 5:
                        if w <= h:
                            l, r = l + 1, r - 1
                        else:
                            b, t = b + 1, t - 1
                elif color != SIDEWALK_COLOR:
                    continue
                bounds = (tx * road_map.tile_size + l, ty * road_map.tile_size + b,
                          tx * road_map.tile_size + r + 1, ty * road_map.tile_size + t + 1)
                (markings if color == MARKING_COLOR else sidewalks).append(bounds)
        for path in road_map.config.get('access_paths', []):
            l, b, r, t = path['bounds']
            sidewalks.append((l, b, r, t + 1))
        inputs['sidewalks'] = mask_rectangles(sidewalks)
        inputs['markings'] = mask_rectangles(markings)
        inputs['extra_markings'] = [m for m in road_map.config.get('road_markings', [])
                                    if intersects(m['bounds'])]
        yard = config.get('forecourt')
        inputs['forecourt'] = ({key: yard[key] for key in ('bounds', 'edge_fade')}
                               if yard and intersects(yard['bounds']) else None)
        layouts = []
        for layout in [config.get('city_blocks'), config.get('neighborhood'),
                       *config.get('neighborhoods', [])]:
            if not layout or not intersects(layout['bounds']):
                continue
            lb = layout['bounds']
            clip = [max(region[0], lb[0]), max(region[1], lb[1]),
                    min(region[2], lb[2]), min(region[3], lb[3])]
            surfaces = []
            for surface in layout['surfaces']:
                sb = surface['bounds']
                if sb[0] < clip[2] and sb[2] > clip[0] and sb[1] < clip[3] and sb[3] > clip[1]:
                    surfaces.append({key: surface[key] for key in ('bounds', 'material', 'radius', 'shape')
                                     if key in surface})
            bays = [b for b in layout.get('parking_bays', []) if intersects(b)]
            if surfaces or bays:
                layouts.append({'bounds': clip, 'surfaces': surfaces, 'parking_bays': bays,
                                'quiet_floor': bool(layout.get('quiet_floor'))})
        inputs['layouts'] = layouts
        fl, fb, fr, ft = config.get('fade_bounds', config['bounds'])
        fw = config['fade_width']
        inputs['fade'] = [edge if active else None for edge, active in (
            ((fl, fw), fl > 0 and region[0] < fl + fw),
            ((fr, fw), fr < road_map.width and region[2] > fr - fw),
            ((fb, fw), fb > 0 and region[1] < fb + fw),
            ((ft, fw), ft < road_map.height and region[3] > ft - fw))]
    if config.get('entrance_only'):
        identifier = config['entry_paths'][0]['building_id']
        name = 'entrance_' + re.sub(r'[^a-zA-Z0-9_-]', '_', identifier) + '.rgba.z'
    else:
        name = f'ground_x{left}_y{bottom}.rgba.z'
    stage_config = getattr(road_map, 'stage_config', None)
    if stage_config is not None and stage_config.stage_id != 1:
        name = f'stage{stage_config.stage_id}_' + name
    return {'name': name, 'inputs_sha256': _digest(inputs), 'bounds': list(config['bounds']),
            'size': [width, height], 'raw_bytes': width * height * 4}


def cache_path(road_map, config):
    return CACHE_DIR / cache_entry(road_map, config)['name']


def _manifest(directory):
    try:
        value = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
        if value.get('version') == VERSION and isinstance(value.get('regions'), dict):
            return value
    except (OSError, ValueError, AttributeError):
        pass
    return {'version': VERSION, 'format': 'zlib-compressed ABGR8888', 'regions': {}}


def read_pixels(path, expected_size, entry=None):
    for candidate in (path, BUNDLED_CACHE_DIR / path.name):
        pixels = _read_pixels(candidate, expected_size, entry)
        if pixels is not None:
            return pixels
    return None


def _read_pixels(path, expected_size, entry=None):
    try:
        record = None
        if entry is not None:
            record = _manifest(path.parent)['regions'].get(path.name)
            if not isinstance(record, dict) or any(record.get(k) != v for k, v in entry.items()):
                return None
        with path.open('rb') as stream:
            packed = stream.read(expected_size + 65537)
        if len(packed) > expected_size + 65536:
            return None
        if record is not None and (record.get('packed_bytes') != len(packed)
                                   or record.get('sha256') != sha256(packed).hexdigest()):
            return None
        decoder = zlib.decompressobj()
        pixels = decoder.decompress(packed, expected_size + 1)
        if (len(pixels) != expected_size or not decoder.eof
                or decoder.unused_data or decoder.unconsumed_tail):
            return None
        return pixels
    except (OSError, zlib.error):
        return None


def _atomic_write(path, data):
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.read_bytes() == data:
            return
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix='ground-', suffix='.tmp', delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def store_packed(path, packed, entry):
    """오프라인 준비와 실행 시 같은 manifest 형식으로 저장한다."""
    manifest = _manifest(path.parent)
    manifest['regions'][path.name] = {**entry, 'packed_bytes': len(packed),
                                     'sha256': sha256(packed).hexdigest()}
    _atomic_write(path, packed)
    _atomic_write(path.parent / 'manifest.json',
                  (json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode('utf-8'))


def write_pixels(path, pixels, entry=None):
    try:
        packed = zlib.compress(pixels, level=1)
        if entry is None:
            _atomic_write(path, packed)
        else:
            store_packed(path, packed, entry)
        return True
    except OSError:
        # 읽기 전용 설치/디스크 부족이어도 현재 합성 결과로 플레이한다.
        return False
