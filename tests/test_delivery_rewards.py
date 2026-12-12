import unittest
from collections import deque
from types import SimpleNamespace

from game.objects.cargo import Cargo
from game.systems.delivery import DeliveryHouse
from game.systems.stage import GameController, StageState, navigation_target, combo_bonus, settlement
from game.ui.hud import CargoDebugText


class DeliveryRewardsTests(unittest.TestCase):
    def setUp(self):
        self.stage = GameController(target_revenue=1250)
        self.stage.start_delivery()
        self.houses = [DeliveryHouse(i, 3+i, 4, str(i), (0, 0), (2, 2), 500, 10+i, str(i))
                       for i in range(3)]
        self.cargo = [Cargo(h.cargo_id) for h in self.houses]

    def deliver(self, index, elapsed=1):
        house = self.houses[index]
        self.assertTrue(house.try_deliver(house.x, house.y, self.cargo, elapsed))
        self.stage.score_delivery(house, self.cargo[index])
        return house.reward

    def test_combo_can_reach_target(self):
        revenue = self.deliver(0, 7)
        self.stage.evaluate(self.houses[:2], revenue, self.cargo)
        self.assertEqual(self.stage.state, StageState.DELIVERING)
        self.assertEqual(self.stage.remaining_max_revenue, 650)
        revenue += self.deliver(1, 7)
        self.stage.evaluate(self.houses[:2], revenue, self.cargo)
        self.assertEqual(self.stage.state, StageState.RETURNING)
        self.assertEqual(self.stage.best_combo, 2)
        self.assertFalse(self.houses[1].try_deliver(4, 4, self.cargo, 7))

    def test_damaged_and_slow_deliveries_break_combo(self):
        self.deliver(0)
        self.cargo[1].current_durability = 99
        self.deliver(1)
        self.assertEqual(self.stage.combo, 0)
        self.deliver(2, 10)
        self.assertEqual(self.stage.perfect_count, 1)

    def test_impact_and_grades(self):
        self.deliver(0)
        self.stage.register_impact()
        self.assertEqual(self.stage.combo, 0)
        self.assertIsNone(self.stage.grade(1500))
        self.stage.state = StageState.CLEAR
        self.assertEqual(self.stage.grade(1250), 'C')
        self.assertEqual(self.stage.grade(1500), 'A')
        self.stage.accidents = 0
        self.assertEqual([self.stage.grade(r) for r in (1250, 1375, 1500)], ['B', 'A', 'S'])

    def test_navigation_changes_after_delivery(self):
        self.assertEqual(navigation_target(self.houses[::-1], 0, 0), ('0', 3, 4, 5))
        self.deliver(0)
        self.assertEqual(navigation_target(self.houses, 0, 0)[0], '1')
        self.deliver(1)
        self.houses[2].accepted_at = None
        self.houses[2].pickup = (-4, -5, -2, -3)
        self.assertEqual(navigation_target(self.houses, 0, 0), ('+2', -3, -4, 5))
        self.assertEqual(navigation_target(self.houses, 0, 0, (-1,-1,1,1))[0], '배달소')

    def test_effects_expire(self):
        hud = CargoDebugText.__new__(CargoDebugText)
        hud.combo_break_time = 0
        hud.bursts, hud.floating, hud.delivery_feedback = deque(), [], []
        for kind in ('coin', 'impact'):
            hud.burst(SimpleNamespace(x=0, y=0), kind)
        hud.update_delivery_feedback(.31)
        self.assertEqual(len(hud.bursts), 1)
        hud.update_delivery_feedback(.25)
        self.assertFalse(hud.bursts)

    def test_combo_cap_and_future_income(self):
        self.assertEqual([combo_bonus(i) for i in range(7)], [0, 0, 50, 100, 150, 200, 200])
        self.stage.evaluate(self.houses, 0, self.cargo)
        maximum = self.stage.remaining_max_revenue
        self.assertEqual([self.deliver(i) for i in range(3)], [600, 650, 700])
        self.assertEqual(maximum, 1950)

    def test_settlement_matches_actual_income(self):
        self.cargo[2].current_durability = 80
        income = self.deliver(0) + self.deliver(1) + self.deliver(2, 14) - 100
        items = settlement(self.houses, 100)
        self.assertEqual([amount for _, amount in items], [1500, 200, 50, -150, -70, -100])
        self.assertEqual(sum(amount for _, amount in items), income)

    def test_deadlines_and_perfect_cutoff(self):
        self.assertEqual(navigation_target(self.houses, 0, 0, elapsed=10)[0], '0')
        self.assertEqual(navigation_target(self.houses, 0, 0, elapsed=10.1)[0], '1')
        self.assertTrue(self.houses[0].perfect_possible(self.cargo[0], 7))
        self.assertFalse(self.houses[0].perfect_possible(self.cargo[0], 7.01))
        self.cargo[0].current_durability = 99.99
        self.assertFalse(self.houses[0].perfect_possible(self.cargo[0], 7))

    def test_high_income_requires_quality_for_top_grades(self):
        self.stage.state = StageState.CLEAR
        self.stage.scored_count = 3
        self.assertEqual(self.stage.grade(1600), 'B')
        self.stage.perfect_count = 1
        self.assertEqual(self.stage.grade(1600), 'A')
        self.stage.perfect_count = 2
        self.assertEqual(self.stage.grade(1600), 'S')
        self.stage.accidents = 2
        self.assertEqual(self.stage.grade(1600), 'C')
