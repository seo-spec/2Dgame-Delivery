"""검증된 지면 캐시를 포함하는 Python 소스 배포 ZIP을 준비한다. EXE 빌드 아님."""
from pathlib import Path
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from build_ground_cache import build_cache, verify_cache


def main():
    from game.config.stages import STAGES
    ready_stages = [stage for stage in STAGES.values() if stage.ready]
    entries = []
    for stage in ready_stages:
        cache_dir, stage_entries = build_cache('bundled', stage.stage_id)
        entries.extend(stage_entries)
    if not ready_stages:
        raise ValueError('배포 가능한 스테이지가 없습니다.')
    destination = ROOT / '.tmp/release/AlleyDeliveryDemo-source.zip'
    destination.parent.mkdir(parents=True, exist_ok=True)
    files = {ROOT / 'main.py'}
    for folder in ('game', 'assets', 'data'):
        for path in (ROOT / folder).rglob('*'):
            if not path.is_file() or '__pycache__' in path.parts or path.suffix in ('.pyc', '.pyo'):
                continue
            if path.is_relative_to(cache_dir):
                continue
            if path.parent == ROOT / 'data' and (path.name == 'user_settings.json'
                                                or path.name.startswith('.user_settings-')):
                continue
            files.add(path)
    cache_files = [cache_dir / e['name'] for e in entries] + [cache_dir / 'manifest.json']
    files.update(cache_files)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=destination.parent, suffix='.zip', delete=False) as stream:
            temporary = Path(stream.name)
        with ZipFile(temporary, 'w', compression=ZIP_DEFLATED) as archive:
            for path in sorted(files):
                archive.write(path, path.relative_to(ROOT).as_posix())
        # 패키징 도중 입력/파일 변경도 성공으로 처리하지 않는다.
        verify_cache(cache_dir, entries)
        with ZipFile(temporary) as archive:
            from game.world.ground_cache import cache_entry
            from build_ground_cache import ground_inputs
            current_entries = []
            for stage in ready_stages:
                model, configs = ground_inputs(stage.stage_id)
                current_entries.extend(cache_entry(model, config) for config in configs)
            if current_entries != entries:
                raise OSError('배포 준비 도중 지면 입력이 변경되었습니다. 다시 준비하세요.')
            for path in cache_files:
                if archive.read(path.relative_to(ROOT).as_posix()) != path.read_bytes():
                    raise OSError('배포 ZIP의 캐시 내용이 일치하지 않습니다: ' + path.name)
        temporary.replace(destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    print('소스 배포본 준비 완료: ' + str(destination))
    print('Python 및 기존 게임 실행 의존성은 별도 필요합니다. 기존 EXE는 변경하지 않았습니다.')


if __name__ == '__main__':
    main()
