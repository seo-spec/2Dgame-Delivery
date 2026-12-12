"""공통 스테이지 설정. 미완성 단계는 맵 대체 없이 진입을 차단한다."""
from dataclasses import dataclass
from pathlib import Path
from game.config.progress import records

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class StageConfig:
    stage_id: int
    name: str
    map_path: str
    world_size: tuple[int, int] | None
    time_limit: float
    target_revenue: int
    deliveries: tuple[tuple[str, str, int, float], ...]
    ready: bool = False
    shuffle_deadlines: bool = True

    def require_ready(self):
        if not self.ready or self.world_size is None:
            raise ValueError(f'{self.stage_id}스테이지는 제작 중입니다: {self.map_path}')
        if not (ROOT / self.map_path).is_file():
            raise FileNotFoundError(f'스테이지 맵이 없습니다: {self.map_path}')
        return self


STAGE_1 = StageConfig(
    1, '초보 배달원', 'data/maps/sample_map.json', (3600, 2700), 150.0, 2500,
    (('A집', 'sample_cargo_01', 500, 45.0), ('B집', 'sample_cargo_02', 550, 65.0),
     ('C집', 'sample_cargo_03', 600, 90.0), ('D집', 'sample_cargo_04', 650, 115.0),
     ('E집', 'sample_cargo_05', 700, 140.0)), ready=True)

# 시장 기본 4건의 정상 정산 합계는 2300원이다. 뒤의 3건은 현장 픽업이다.
# 초기안: 240초, 아래 기본비/마감. 전용 시장 골목 맵 크기는 4200×3000이다.
# 클리어 기록으로 다음 실행 시 해금을 복원한다.
STAGE_2 = StageConfig(
    2, '골목길 배달', 'data/maps/stage2_map.json', (4200, 3000), 240.0, 2000,
    tuple((f'{chr(65 + i)}집', f'stage2_cargo_{i + 1:02d}', fee, deadline)
          for i, (fee, deadline) in enumerate(((500, 55.0), (550, 80.0), (600, 105.0),
                                               (650, 130.0), (650, 55.0), (700, 65.0),
                                               (750, 75.0)))), ready=True, shuffle_deadlines=False)
# 3단계 주행 검토용 초기안. 교통·스크램블 신호는 후속 단계에서 연결한다.
STAGE_3 = StageConfig(
    3, '도심 배달 전쟁', 'data/maps/stage3_map.json', (4800, 4800), 420.0, 5600,
    tuple((f'{chr(65+i)}집', f'stage3_cargo_{i+1:02d}', 650+i*25, 90.0+i*35)
          for i in range(9)), ready=True, shuffle_deadlines=False)
STAGES = {1: STAGE_1, 2: STAGE_2, 3: STAGE_3}
_selected_stage_id = 1
_unlocked_stage_ids = {1} | {int(key) + 1 for key in records if int(key) + 1 in STAGES}


def is_stage_unlocked(stage_id):
    return stage_id in _unlocked_stage_ids and stage_id in STAGES and STAGES[stage_id].ready


def reset_progress():
    from game.config import progress
    from game.config.achievements import book

    # 두 번째 파일을 지울 수 없으면 첫 번째 파일도 원래대로 복구한다.
    try:
        previous = progress.SAVE_PATH.read_bytes()
    except FileNotFoundError:
        previous = None
    if previous is not None:
        progress.SAVE_PATH.unlink()
    try:
        book.path.unlink(missing_ok=True)
    except OSError:
        if previous is not None:
            progress.SAVE_PATH.write_bytes(previous)
        raise
    records.clear()
    book.earned.clear()
    book.s_stages.clear()
    book.dirty = False
    _unlocked_stage_ids.clear()
    _unlocked_stage_ids.add(1)
    select_stage(1)


def unlock_next_stage(stage):
    following = get_next_stage(stage)
    if following is not None:
        _unlocked_stage_ids.add(following.stage_id)


def toggle_stage_two_lock():
    targets = {stage_id for stage_id, stage in STAGES.items() if stage_id > 1 and stage.ready}
    if targets.issubset(_unlocked_stage_ids):
        _unlocked_stage_ids.difference_update(targets)
    else:
        _unlocked_stage_ids.update(targets)
    return is_stage_unlocked(2)


def get_stage(stage_id=1):
    return STAGES[stage_id]


def get_selected_stage():
    return get_stage(_selected_stage_id)


def get_next_stage(stage):
    following = STAGES.get(stage.stage_id+1)
    return following.require_ready() if following is not None and following.ready else None


def select_stage(stage_id):
    global _selected_stage_id
    stage = get_stage(stage_id).require_ready()
    _selected_stage_id = stage.stage_id
    return stage
