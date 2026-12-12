import unittest

from game.systems.stage import StageState
from game.ui.progress_hud import objective_hint


class ObjectiveTests(unittest.TestCase):
    def test_next_action(self):
        for state, completed, revenue, expected in (
            (StageState.WAITING, 0, 0, '배달소에서 수령'),
            (StageState.DELIVERING, 3, 1900, '진행 상태'),
            (StageState.DELIVERING, 4, 1900, '+ 추가 픽업 필요'),
            (StageState.DELIVERING, 3, 2000, '남은 배송 1건'),
            (StageState.RETURNING, 4, 2000, '배달소로 복귀'),
            (StageState.FAILED, 4, 1900, '진행 상태'),
        ):
            with self.subTest(state=state, completed=completed, revenue=revenue):
                self.assertEqual(objective_hint(state, completed, 4, revenue, 2000)[0], expected)
