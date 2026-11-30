"""타이틀→선택→로딩, 미완성 진입 차단, Exit/뒤로가기와 클릭 판정."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from game.config import stages
from game.modes import stage_select_mode as screen,title_mode,play_mode,loading_mode


class StageSelectTests(unittest.TestCase):
    def setUp(self):
        self.selected=stages.get_selected_stage().stage_id
        self.state=(screen.selection,screen.transition_pending,screen.error)
        screen.transition_pending=False

    def tearDown(self):
        stages.select_stage(self.selected)
        screen.selection,screen.transition_pending,screen.error=self.state

    def test_title_start_opens_selection(self):
        with patch.object(title_mode,'selection',0):
            with patch.object(screen.game_framework,'change_mode') as change:
                self.assertTrue(title_mode.activate_selection())
                change.assert_called_once_with(screen)

    def test_stage_two_starts_once_through_loading(self):
        screen.selection=1
        with patch.object(screen.game_framework,'change_mode') as change:
            self.assertTrue(screen.activate_selection())
            self.assertFalse(screen.activate_selection())
            change.assert_called_once_with(loading_mode)
        self.assertEqual(stages.get_selected_stage(),stages.STAGE_2)

    def test_stage_three_is_not_replaced_by_another_map(self):
        screen.selection=2
        with patch.object(screen.game_framework,'change_mode') as change:
            self.assertFalse(screen.activate_selection())
            change.assert_not_called()
        self.assertIn('준비 중',screen.error)
        self.assertEqual(stages.get_selected_stage().stage_id,self.selected)

    def test_escape_returns_to_title(self):
        event=SimpleNamespace(type=screen.SDL_KEYDOWN,key=screen.SDLK_ESCAPE,repeat=0)
        with patch.object(screen,'get_events',return_value=[event]):
            with patch.object(screen.game_framework,'change_mode') as change:
                screen.handle_events()
                change.assert_called_once_with(title_mode)

    def test_click_uses_same_card_bounds_as_drawing(self):
        with patch.object(screen,'get_canvas_width',return_value=1280),patch.object(screen,'get_canvas_height',return_value=720):
            l,b,r,t=screen.card_bounds(1)
            event=SimpleNamespace(type=screen.SDL_MOUSEBUTTONDOWN,button=1,
                                  x=(l+r)/2,y=719-(b+t)/2)
            with patch.object(screen,'get_events',return_value=[event]):
                with patch.object(screen.game_framework,'change_mode') as change:
                    screen.handle_events()
                    change.assert_called_once_with(loading_mode)
            self.assertEqual(stages.get_selected_stage(),stages.STAGE_2)

    def test_pause_exit_returns_to_selection_and_keeps_stage_highlight(self):
        with patch.object(play_mode,'pause_selection',2),patch.object(play_mode,'current_stage',stages.STAGE_2):
            with patch.object(screen.game_framework,'change_mode') as change:
                self.assertFalse(play_mode.activate_pause_selection())
                change.assert_called_once_with(screen)
        self.assertEqual(stages.get_selected_stage(),stages.STAGE_2)


if __name__=='__main__':
    unittest.main()
