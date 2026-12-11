import json
import unittest
from unittest.mock import Mock, patch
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

    def test_market_pickup_draws_without_matching_delivery_destination(self):
        from game.ui import delivery_markers as markers
        offer = self.orders[4]
        self.assertEqual(offer.pickup, (1280, 496, 1420, 584))
        self.assertNotEqual(offer.get_zone_bounds(), offer.pickup)
        camera = SimpleNamespace(viewport_left=0, viewport_bottom=0, viewport_width=1000,
                                 viewport_height=720, world_to_screen=lambda x, y: (x-1000, y-300))
        bike = SimpleNamespace(x=1350, y=540, collision_radius=37, cargo_list=[])
        with patch.object(markers, "_image", return_value=Mock()), patch.object(
                markers, "load_npc_sheet", side_effect=OSError), patch.object(markers.ZoneMarkers, "_tint"):
            zones = markers.ZoneMarkers(camera, bike, self.stage, [offer], (0, 0, 100, 100))
            zones.draw()
            zones.icons["pickup"].draw.assert_called()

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

    def test_crossing_spawns_one_without_advancing_wave_schedule(self):
        road = SimpleNamespace(config={"stage_id": 3, "buildings": []}, tile_size=600,
                               width=4800, height=4800, geometry=SimpleNamespace(road_width=240))
        waves = MeteorWaves(road, ())
        waves.start(0)
        due = waves.next_wave_at
        bike = SimpleNamespace(x=2000, y=900, speed=200, angle=0, collision_radius=16)
        waves.navigation = Mock(player_radius=16)
        waves.navigation.check.return_value = (True, "")
        result = waves.update(1, bike, [], [])
        self.assertEqual(len(result), 1)
        self.assertTrue(result[0].crossing)
        self.assertEqual((waves.wave_number, waves.next_wave_at), (0, due))
        self.assertEqual(waves.update(1.1, bike, [], result), [])

    def test_offer_card_closes_on_return(self):
        from game.ui.delivery_panel import DeliveryPanel
        label = Mock()
        panel = DeliveryPanel(label, Mock())
        with patch.object(panel, "_box"):
            for state, expected in [(StageState.DELIVERING, "픽업 가능"),
                                    (StageState.RETURNING, "미수락 · 종료"),
                                    (StageState.CLEAR, "미수락 · 종료")]:
                self.stage.state = state
                label.reset_mock()
                panel.draw(1000, 720, self.orders, {}, self.stage)
                texts = [call.args[2] for call in label.draw.call_args_list]
                self.assertEqual(texts.count(expected), 3)
