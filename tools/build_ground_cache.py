"""창 없이 개발/배포 지면 캐시를 준비한다. 게임/테스트 실행 아님."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def ground_inputs(stage_id=1):
    # 생성자(이미지 로드/SDL 전송/게임 객체 생성)는 호출하지 않는다.
    from game.config.stages import get_stage
    from game.world.road_map import RoadMap
    from game.world.road_geometry import RoadGeometry
    from game.world.road_surface import RoadSurface, access_road_bounds

    model = RoadMap.__new__(RoadMap)
    model.stage_config = get_stage(stage_id).require_ready()
    model.camera = None
    model.config = json.loads((ROOT / model.stage_config.map_path).read_text(encoding='utf-8'))
    model.width, model.height = model.stage_config.world_size
    model.tile_size = model.config['tile_size']
    model.columns, model.rows = model.width // model.tile_size, model.height // model.tile_size
    model.spawn, model.roads = model.config['spawn'], {}
    for start, end in model.config['road_segments']:
        model._add_segment(start, end)
    model.tiles = [(x, y, model.roads.get((x, y), 0))
                   for y in range(model.rows) for x in range(model.columns)]
    model.geometry = RoadGeometry(model.tile_size, model.config.get('road_width_ratio', 0.4),
                                  model.config.get('lane_count', 2))
    rectangles = [(x * model.tile_size + l, y * model.tile_size + b,
                   x * model.tile_size + r + 1, y * model.tile_size + t + 1)
                  for x, y, connection in model.tiles
                  for l, b, r, t in model.geometry.road_tiles[connection]]
    for path in model.config.get('access_paths', []):
        rectangles.append(access_road_bounds(path))
    model.road_surface = RoadSurface(rectangles)
    finish = model.config['road_finish']
    regions = [finish['bounds'], *finish.get('extensions', [])]
    fade = [min(b[0] for b in regions), min(b[1] for b in regions),
            max(b[2] for b in regions), max(b[3] for b in regions)]
    configs = [{**finish, 'bounds': bounds, 'fade_bounds': fade} for bounds in regions]
    configs += [{'bounds': path['bounds'], 'entrance_only': True, 'entry_paths': [path]}
                for path in finish.get('entry_paths', []) if path.get('standalone')]
    return model, configs


def verify_cache(directory, entries):
    """배포 전 필수 자산 확인. 다른 폴더의 캐시로 누락을 숨기지 않는다."""
    from game.world import ground_cache
    for entry in entries:
        if ground_cache._read_pixels(directory / entry['name'], entry['raw_bytes'], entry) is None:
            raise OSError('캐시 누락/오래됨/손상: ' + str(directory / entry['name']))


def build_cache(target='local', stage_id=1):
    from game.world import ground_cache, road_finish
    model, configs = ground_inputs(stage_id)
    local, bundled = ground_cache.CACHE_DIR, ground_cache.BUNDLED_CACHE_DIR
    directory = local if target == 'local' else bundled
    other = bundled if target == 'local' else local
    old_pump = road_finish._pump_loading_events
    hits = copied = rebuilt = 0
    names = set()
    entries = []
    for config in configs:
        entry = ground_cache.cache_entry(model, config)
        if entry['name'] in names:
            raise ValueError('지면 캐시 파일명이 중복되었습니다: ' + entry['name'])
        names.add(entry['name'])
        entries.append(entry)
    try:
        ground_cache.CACHE_DIR = directory
        ground_cache.BUNDLED_CACHE_DIR = directory
        road_finish._pump_loading_events = lambda: None
        for config, entry in zip(configs, entries):
            path = directory / entry['name']
            if ground_cache._read_pixels(path, entry['raw_bytes'], entry) is not None:
                hits += 1
                continue
            pixels = ground_cache._read_pixels(other / entry['name'], entry['raw_bytes'], entry)
            if pixels is not None:
                if not ground_cache.write_pixels(path, pixels, entry):
                    raise OSError('지면 캐시 저장 실패: ' + str(path))
                copied += 1
            else:
                result = road_finish.RoadFinish(model, config, prepare_texture=False)
                if result.cache_saved is not True:
                    raise OSError('지면 캐시 저장 실패: ' + str(path))
                rebuilt += 1
        verify_cache(directory, entries)
    finally:
        ground_cache.CACHE_DIR, ground_cache.BUNDLED_CACHE_DIR = local, bundled
        road_finish._pump_loading_events = old_pump
    print(f'오프라인 자산 준비 ({target}): 기존 {hits}, 복사 {copied}, 생성 {rebuilt}; '
          f'필수 캐시 {len(entries)}개 확인 (게임 실행 없음)')
    return directory, entries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', choices=('local', 'bundled'), default='local')
    parser.add_argument('--stage', type=int, default=1)
    args = parser.parse_args()
    build_cache(args.target, args.stage)


if __name__ == '__main__':
    main()
