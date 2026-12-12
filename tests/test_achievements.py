import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from game.config.achievements import Achievements, TASKS
from game.core import debug_view
from game.systems.stage import GameController


class AchievementTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'achievements.json'
        self.book = Achievements(self.path, {})
        self.run_state = GameController()
        self.orders = [SimpleNamespace(pickup=None, accepted_at=0, delivered=True) for _ in range(5)]

    def test_all_eight_across_restarts(self):
        self.run_state.best_combo = self.run_state.perfect_count = 5
        self.assertEqual(len(self.book.check(1,self.run_state,self.orders)), 1)
        self.assertEqual(len(self.book.check(1,self.run_state,self.orders,grade='S',violations=0)), 4)
        for order in self.orders[-3:]:
            order.pickup = (1,2,3,4)
        self.book.check(2,self.run_state,self.orders,grade='S',violations=0)
        book = Achievements(self.path, {})
        self.assertNotIn('legend', book.earned)
        self.assertIn('market', book.earned)
        self.assertEqual(len(book.check(3,self.run_state,self.orders,grade='S',violations=0)), 2)
        book = Achievements(self.path, {})
        self.assertEqual(book.earned, set(TASKS))
        self.assertEqual(book.check(3,self.run_state,self.orders,grade='S',violations=0), [])

    def test_no_false_awards(self):
        self.run_state.accidents = 1
        self.run_state.meteor_damage = True
        self.run_state.best_combo = self.run_state.perfect_count = 4
        self.book.check(3,self.run_state,self.orders,grade='C',violations=1)
        for order in self.orders[-3:]:
            order.pickup = (1,2,3,4)
        self.orders[-1].delivered = False
        self.book.check(2,self.run_state,self.orders)
        self.assertFalse(self.book.earned)

    def test_dev_mode_and_old_save(self):
        book = Achievements(self.path, {'1': {}})
        with patch.object(debug_view, 'developer_mode', True):
            book.check(3,self.run_state,self.orders,grade='S',violations=0)
        self.assertEqual(book.earned, {'rookie'})
        self.assertFalse(book.s_stages)
        self.assertFalse(self.path.exists())
