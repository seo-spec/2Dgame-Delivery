"""타이틀→선택→로딩, 미완성 진입 차단, Exit/뒤로가기와 클릭 판정."""
import unittest
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from game.config import stages
from game.modes import stage_select_mode as screen,title_mode,play_mode,loading_mode


class StageSelectTests(unittest.TestCase):
    def test_reset_confirmation_and_persistence(self):
        from game.config import progress, achievements
        def press(key, repeat=0):
            event = SimpleNamespace(type=screen.SDL_KEYDOWN, key=key, repeat=repeat)
            with patch.object(screen, 'get_events', return_value=[event]):
                screen.handle_events()

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'progress.json'
            path.write_text('{}')
            book = achievements.Achievements(path.with_name('achievements.json'), {'1': {}})
            book.s_stages.add(1)
            book.save()
            with (patch.object(progress, 'SAVE_PATH', path),
                  patch.object(achievements, 'book', book),
                  patch.object(stages, 'records', {'1': {}}),
                  patch.object(screen, 'reset_pending', False)):
                stages._unlocked_stage_ids.add(3)
                stages.select_stage(3)
                screen.selection = 2
                press(screen.SDLK_F8)
                press(screen.SDLK_F8, repeat=1)
                self.assertTrue(screen.reset_pending)
                press(screen.SDLK_ESCAPE)
                self.assertTrue(path.exists() and book.path.exists())
                self.assertTrue(stages.is_stage_unlocked(3))
                press(screen.SDLK_F8)
                press(screen.SDLK_F8)
                self.assertFalse(path.exists() or book.path.exists())
                self.assertFalse(book.earned or book.s_stages or stages.records)
                self.assertEqual(stages._unlocked_stage_ids, {1})
                self.assertEqual(stages.get_selected_stage().stage_id, 1)
                self.assertEqual(screen.selection, 0)

    def setUp(self):
        self.unlocked=stages._unlocked_stage_ids.copy()
        stages._unlocked_stage_ids.clear()
        stages._unlocked_stage_ids.update((1, 2))
        self.selected=stages.get_selected_stage().stage_id
        self.state=(screen.selection,screen.transition_pending,screen.error)
        screen.transition_pending=False

    def tearDown(self):
        stages._unlocked_stage_ids.clear()
        stages._unlocked_stage_ids.update(self.unlocked)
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
        self.assertIn('2스테이지를 클리어',screen.error)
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

    @patch.object(screen.debug_view, "developer_mode", True)
    def test_one_toggles_later_stages_and_ignores_key_repeat(self):
        stages._unlocked_stage_ids.discard(2)
        press=SimpleNamespace(type=screen.SDL_KEYDOWN,key=screen.SDLK_1,repeat=0)
        repeat=SimpleNamespace(type=screen.SDL_KEYDOWN,key=screen.SDLK_1,repeat=1)
        with patch.object(screen,'get_events',return_value=[press,repeat]):
            screen.handle_events()
        self.assertTrue(screen.available(2))
        self.assertTrue(screen.available(1))
        self.assertTrue(screen.available(3))
        with patch.object(screen,'get_events',return_value=[press]):
            screen.handle_events()
        self.assertFalse(screen.available(2))

    def test_locked_stage_cannot_start(self):
        stages._unlocked_stage_ids.discard(2)
        screen.selection=1
        with patch.object(screen.game_framework,'change_mode') as change:
            self.assertFalse(screen.activate_selection())
            change.assert_not_called()
        self.assertIn('클리어',screen.error)


if __name__=='__main__':
    unittest.main()
