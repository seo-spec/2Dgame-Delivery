import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from game.config import progress
from game.systems.stage import GameController, StageState


class DeliveryProgressTests(unittest.TestCase):
    def test_dev_clear_preserves_normal_records_and_unlock_source(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'progress.json'
            with patch.object(progress, 'SAVE_PATH', path), patch.object(progress, 'records', {}):
                progress.record_clear(1, 'red', 2600, 8)
                original = path.read_bytes()
                with patch.object(progress.debug_view, 'developer_mode', True):
                    progress.record_clear(1, 'blue', 3900, 55)
                    progress.record_clear(2, 'blue', 4100, 80)
                self.assertEqual(path.read_bytes(), original)
                self.assertEqual(progress.records, progress.load_records(path))

    def test_replays_keep_independent_bests_and_unique_bikes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'progress.json'
            with patch.object(progress, 'SAVE_PATH', path), patch.object(progress, 'records', {}):
                progress.record_clear(1, 'red', 2900, 7)
                progress.record_clear(1, 'blue', 2800, 13)
                progress.record_clear(1, 'red', 2700, 4)
            row = progress.load_records(path)['1']
            self.assertEqual(row, dict(bikes=['blue', 'red'], revenue=2900, remaining=13))

    def test_return_has_no_deadline(self):
        for dt, expected in [(25, StageState.CLEAR), (60, StageState.CLEAR)]:
            with self.subTest(dt=dt):
                stage = GameController()
                stage.state = StageState.RETURNING
                stage.elapsed_time = 120
                stage.advance_time(dt)
                stage.check_return(0, 0, (-1, -1, 1, 1))
                self.assertEqual(stage.elapsed_time, 120)
                self.assertEqual(stage.return_elapsed, dt)
                self.assertEqual(stage.state, expected)
