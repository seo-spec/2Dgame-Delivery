"""역할별 별도 자산·표정/방향 셀·발 기준선과 폴백 연결 검사."""
import hashlib
import json
import unittest
from unittest.mock import patch
from game.world import npc_art


class NpcArtTests(unittest.TestCase):
    def test_role_assets_are_distinct_and_cells_share_foot_baseline(self):
        frames=json.loads((npc_art.NPC_DIR/'frames.json').read_text(encoding='utf-8'))
        signatures=set()
        for name in (*npc_art.CUSTOMERS,*npc_art.COMMUTERS):
            signatures.add(hashlib.sha256((npc_art.NPC_DIR/name).read_bytes()).hexdigest())
            customer=name in npc_art.CUSTOMERS
            frame=frames[name]
            self.assertEqual(len(frame['cells']),3 if customer else 16)
            self.assertEqual(frame['reference_size'],[192,64] if customer else [256,256])
            for cell in frame['cells']:
                x,y,w,h=cell['target_rect']
                self.assertEqual(h,56)
                self.assertEqual((y+h)%64,60)
                self.assertLessEqual(x%64+w,64)
                sx,sy,sw,sh=cell['source_rect']
                self.assertGreater(sw*sh,0)
                self.assertLessEqual(sx+sw,frame['source_rect'][2])
                self.assertLessEqual(sy+sh,frame['source_rect'][3])
        self.assertEqual(len(signatures),4)

    def test_role_loader_uses_separate_sheets_and_texture_sizes(self):
        with patch.object(npc_art,'load_compact_image',return_value='image') as loader:
            self.assertEqual(npc_art.load_npc_sheet('customer',1),'image')
            loader.assert_called_with(npc_art.CUSTOMERS[1],(192,64),npc_art.NPC_DIR)
            npc_art.load_npc_sheet('commuter',0)
            loader.assert_called_with(npc_art.COMMUTERS[0],(256,256),npc_art.NPC_DIR)

    def test_customer_load_failure_keeps_original_fallback(self):
        with patch.object(npc_art,'load_compact_image',side_effect=OSError('missing')):
            with patch.object(npc_art,'load_image',return_value='original') as loader:
                self.assertEqual(npc_art.load_npc_sheet('customer',0),'original')
                self.assertTrue(loader.call_args.args[0].endswith('customer_moods_v1.png'))


if __name__=='__main__':
    unittest.main()
