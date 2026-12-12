"""Personal stage records, stored outside the installation directory."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from game.core import debug_view

SAVE_PATH = Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'AlleyDelivery' / 'progress.json'
BIKES = ('standard', 'blue', 'red')


def load_records(path):
    try:
        data = json.loads(path.read_text(encoding='utf8'))
    except (OSError, ValueError):
        return {}
    records = {}
    for stage in ('1', '2', '3'):
        row = data.get(stage) if isinstance(data, dict) else None
        if not isinstance(row, dict) or not isinstance(row.get('bikes'), list):
            continue
        bikes = [bike for bike in BIKES if bike in row['bikes']]
        values = [row.get('revenue'), row.get('remaining')]
        if bikes and all(type(v) in (int, float) and 0 <= v < 1e10 for v in values):
            records[stage] = dict(bikes=bikes, revenue=int(values[0]), remaining=values[1])
    return records


records = load_records(SAVE_PATH)


def record_clear(stage_id, bike, revenue, remaining):
    # 개발 세션의 해금은 stages에서 메모리로만 유지한다.
    if debug_view.developer_mode:
        return
    key = str(stage_id)
    old = records.get(key, dict(bikes=[], revenue=0, remaining=0))
    records[key] = dict(bikes=[b for b in BIKES if b == bike or b in old['bikes']],
                        revenue=max(old['revenue'], revenue),
                        remaining=max(old['remaining'], remaining))
    temp = None
    try:
        SAVE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile('w', dir=SAVE_PATH.parent, encoding='utf8', delete=False) as file:
            temp = Path(file.name)
            json.dump(records, file, indent=2)
        temp.replace(SAVE_PATH)
    except OSError as error:
        print(f'[진행 저장 실패] {error}')
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
