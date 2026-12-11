import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from game.config.stages import STAGE_2
from game.modes.play_mode import build_order_plan, restore_orders
from game.objects.cargo import Cargo
from game.systems.meteor_waves import MeteorWaves
from game.systems.stage import GameController, StageState


class MarketTests(unittest.TestCase):
    def setUp(self):
        data = json.loads(Path(STAGE_2.map_path).read_text(encoding="utf8"))
        self.buildings = {b["id"]: b for b in data["buildings"]}
        self.plan = build_order_plan(STAGE_2, data["buildings"])
        self.orders = list(restore_orders(self.plan, self.buildings))
        self.cargo = [Cargo(h.cargo_id) for h in self.orders if h.accepted_at is not None]
        self.stage = GameController(stage_config=STAGE_2)
        self.stage.start_delivery()

    def deliver(self, house, when):
        left, bottom, _, _ = house.get_zone_bounds()
        self.assertTrue(house.try_deliver(left, bottom, self.cargo, when))
        return house.reward

    def test_basic_orders_suffice(self):
        self.assertEqual(len(self.cargo), 4)
        revenue = sum(self.deliver(h, h.deadline) for h in self.orders[:4])
        self.assertEqual(revenue, 2300)
        self.stage.evaluate(self.orders, revenue, self.cargo)
        self.assertEqual(self.stage.state, StageState.RETURNING)

    def test_optional_can_rescue_shortfall_and_must_be_delivered(self):
        for h in self.orders[:4]:
            self.deliver(h, h.deadline)
        self.stage.evaluate(self.orders, 1800, self.cargo)
        self.assertEqual(self.stage.state, StageState.DELIVERING)
        h = self.orders[4]
        self.assertTrue(h.accept(140))
        self.assertFalse(h.accept(141))
        self.assertEqual(h.get_customer_mood(141), "만족")
        self.cargo.append(Cargo(h.cargo_id))
        self.stage.elapsed_time = 141
        self.stage.evaluate(self.orders, 2100, self.cargo)
        self.assertEqual(self.stage.state, StageState.DELIVERING)
        expected = h.expected_reward(self.cargo[-1], 141)
        self.assertEqual(self.deliver(h, 141), expected)
        self.stage.evaluate(self.orders, 1800 + expected, self.cargo)
        self.assertEqual(self.stage.state, StageState.RETURNING)

    def test_replay_restores_pickups_and_order_details(self):
        self.orders[4].accept(10)
        self.deliver(self.orders[0], 12)
        replay = list(restore_orders([h.order_spec for h in self.orders], self.buildings))
        self.assertEqual([h.order_spec for h in replay], self.plan)
        self.assertFalse(any(h.delivered for h in replay))
        self.assertEqual([h.accepted_at for h in replay], [0]*4 + [None]*3)

    def test_late_upper_bound_matches_settlement(self):
        h = self.orders[0]
        self.stage.elapsed_time = h.deadline + 1
        self.stage.target_revenue = 400
        self.stage.evaluate([h], 0, self.cargo)
        self.assertEqual(self.stage.remaining_max_revenue, self.deliver(h, h.deadline + 1))
        self.assertEqual(self.stage.state, StageState.FAILED)

    def test_crossing_announced_only_on_approach_to_outer_junction(self):
        road = SimpleNamespace(config={"stage_id": 3}, tile_size=600,
                               geometry=SimpleNamespace(road_width=240))
        waves = MeteorWaves(road, ())
        bike = SimpleNamespace(x=2000, y=900, speed=200, angle=0)
        self.assertEqual(waves.downtown_crossing(bike), (2700, 2700))
        bike.x = 2800
        self.assertIsNone(waves.downtown_crossing(bike))
