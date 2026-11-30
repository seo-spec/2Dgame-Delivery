"""클리어 상태에서만 다음 단계 예약, 중복 입력 방지와 최종 타이틀 복귀."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from game.config import stages
from game.modes import play_mode, loading_mode, stage_select_mode
from game.systems.stage import StageState


class StageTransitionTests(unittest.TestCase):
    def setUp(self):
        self.unlocked=stages._unlocked_stage_ids.copy()
        stages._unlocked_stage_ids.clear()
        stages._unlocked_stage_ids.add(1)
        self.selected=stages.get_selected_stage().stage_id
        self.old=(play_mode.controller,play_mode.current_stage,play_mode._stage_transition_pending)
        play_mode._stage_transition_pending=False

    def tearDown(self):
        stages._unlocked_stage_ids.clear()
        stages._unlocked_stage_ids.update(self.unlocked)
        stages.select_stage(self.selected)
        play_mode.controller,play_mode.current_stage,play_mode._stage_transition_pending=self.old

    def test_stage_one_clear_queues_loading_for_stage_two_once(self):
        play_mode.current_stage=stages.STAGE_1
        play_mode.controller=SimpleNamespace(state=StageState.CLEAR)
        with patch.object(play_mode.game_framework,'change_mode') as change:
            self.assertTrue(play_mode.continue_after_clear())
            self.assertFalse(play_mode.continue_after_clear())
            change.assert_called_once_with(loading_mode)
        self.assertEqual(stages.get_selected_stage(),stages.STAGE_2)
        self.assertTrue(stages.is_stage_unlocked(2))

    def test_unfinished_stage_cannot_advance(self):
        play_mode.current_stage=stages.STAGE_1
        play_mode.controller=SimpleNamespace(state=StageState.WAITING)
        with patch.object(play_mode.game_framework,'change_mode') as change:
            self.assertFalse(play_mode.continue_after_clear())
            change.assert_not_called()

    def test_last_prepared_stage_returns_to_selection_without_stage_three(self):
        play_mode.current_stage=stages.STAGE_2
        play_mode.controller=SimpleNamespace(state=StageState.CLEAR)
        with patch.object(play_mode.game_framework,'change_mode') as change:
            self.assertTrue(play_mode.continue_after_clear())
            change.assert_called_once_with(stage_select_mode)
        self.assertEqual(stages.get_selected_stage(),stages.STAGE_2)


if __name__=='__main__':
    unittest.main()
