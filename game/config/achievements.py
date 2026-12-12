"""개인별 도전 과제와 전 스테이지 S등급 달성 여부."""
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from game.config import progress
from game.core import debug_view


TASKS = {
    'rookie': ('신입 배달원', '1스테이지 클리어'),
    'perfect': ('고객 만족 100%', '한 판에서 수락한 배송 모두 PERFECT'),
    'lawful': ('모범 시민', '신호 위반 없이 클리어'),
    'safe': ('베스트 드라이버', '충돌 없이 클리어'),
    'combo': ('콤보의 달인', '연속 PERFECT 5회'),
    'market': ('장사의 신', '시장에서 추가 주문 3건 모두 배송'),
    'meteor': ('운석도 피해간다', '운석 피해 없이 도심 클리어'),
    'legend': ('골목길의 전설', '세 스테이지에서 각각 S등급 달성'),
}


class Achievements:
    def __init__(self, path, records):
        self.path = path
        try:
            data = json.loads(path.read_text(encoding='utf8'))
        except (ValueError, OSError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        keys = data.get('earned')
        ranks = data.get('s_stages')
        self.earned = {key for key in TASKS if isinstance(keys, list) and key in keys}
        self.s_stages = {i for i in (1, 2, 3) if isinstance(ranks, list) and i in ranks}
        if '1' in records:
            self.earned.add('rookie')
        self.dirty = False

    def save(self):
        temp = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile('w', dir=self.path.parent, encoding='utf8', delete=False) as f:
                temp = Path(f.name)
                json.dump(dict(earned=sorted(self.earned), s_stages=sorted(self.s_stages)), f)
            temp.replace(self.path)
            self.dirty = False
        except OSError as error:
            print(f'[도전 과제 저장 실패] {error}')
            if temp:
                temp.unlink(missing_ok=True)

    def check(self, stage, controller, houses, *, grade=None, violations=None):
        if debug_view.developer_mode:
            return []
        offers = [h for h in houses if h.pickup is not None]
        accepted = [h for h in houses if h.accepted_at is not None]
        met = {
            'combo': controller.best_combo >= 5,
            'market': stage == 2 and len(offers) == 3 and all(h.delivered for h in offers),
            'perfect': grade is not None and bool(accepted) and controller.perfect_count == len(accepted)
                       and all(h.delivered for h in accepted),
        }
        if grade is not None:
            if grade == 'S' and stage not in self.s_stages:
                self.s_stages.add(stage)
                self.dirty = True
            met.update(rookie=stage == 1, lawful=violations == 0, safe=controller.accidents == 0,
                       meteor=stage == 3 and not controller.meteor_damage,
                       legend=self.s_stages == {1, 2, 3})
        new = [key for key in TASKS if met.get(key) and key not in self.earned]
        self.earned.update(new)
        if new or self.dirty:
            self.save()
        return [TASKS[key][0] for key in new]


book = Achievements(progress.SAVE_PATH.with_name('achievements.json'), progress.records)
