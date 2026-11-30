"""F4 공통 치트의 5/7개 배송과 중복 정산·수령 조건 검사."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch,Mock
from game.modes import play_mode as play
from game.config.stages import STAGE_1,STAGE_2
from game.systems.stage import GameController,StageState
from game.systems.delivery import DeliveryHouse
from game.objects.cargo import Cargo


class DeliveryCheatTests(unittest.TestCase):
    def run_cheat(self,stage,start=True):
        controller=GameController(stage_config=stage)
        if start:controller.start_delivery()
        houses=[DeliveryHouse(str(i),100+i*200,100,cargo_id,(0,0),(80,80),fee,deadline,label)
                for i,(label,cargo_id,fee,deadline) in enumerate(stage.deliveries)]
        bike=SimpleNamespace(cargo_list=[Cargo(s[1]) for s in stage.deliveries] if start else [])
        notices=Mock();meteors=Mock()
        with patch.multiple(play,controller=controller,delivery_houses=houses,motorcycle=bike,
                            cargo_debug_text=notices,meteor_system=meteors,total_revenue=0):
            play.complete_all_deliveries()
            revenue=play.total_revenue
            play.complete_all_deliveries()
            self.assertEqual(play.total_revenue,revenue)
        return controller,houses,revenue,notices

    def test_stage_two_completes_all_seven_without_duplicate_rewards(self):
        controller,houses,revenue,notices=self.run_cheat(STAGE_2)
        self.assertEqual(len(houses),7)
        self.assertTrue(all(h.delivered for h in houses))
        self.assertEqual(controller.state,StageState.RETURNING)
        self.assertEqual(revenue,sum(h.reward for h in houses))
        self.assertEqual(notices.record_delivery_success.call_count,7)

    def test_stage_one_keeps_five_delivery_behavior(self):
        controller,houses,_,_=self.run_cheat(STAGE_1)
        self.assertEqual(len(houses),5)
        self.assertTrue(all(h.delivered for h in houses))
        self.assertEqual(controller.state,StageState.RETURNING)

    def test_pickup_is_still_required(self):
        controller,houses,revenue,notices=self.run_cheat(STAGE_2,False)
        self.assertEqual(controller.state,StageState.WAITING)
        self.assertFalse(any(h.delivered for h in houses))
        self.assertEqual(revenue,0)
        notices.record_delivery_success.assert_not_called()


if __name__=='__main__':
    unittest.main()
