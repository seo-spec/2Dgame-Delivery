"""비십자 신호 제거와 매점의 건물·도로 침범 회귀 검사."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from game.systems.traffic_ai import TrafficAI
from tools.build_ground_cache import ground_inputs


class Stage2VisualTests(unittest.TestCase):
    def test_legacy_t_signal_is_skipped_and_cross_signal_is_not_duplicated(self):
        model=SimpleNamespace(config={'traffic_routes_file':'unused.json'},camera=None,
                              stage_config=SimpleNamespace(stage_id=2),tile_size=300,
                              roads={(0,0):11,(1,0):15},
                              geometry=SimpleNamespace(road_width=112,sidewalk_width=14))
        data=dict(enabled=True,signal_nodes=[{'tile':[0,0]},{'tile':[1,0]}],routes=[])
        with patch('pathlib.Path.read_text',return_value=json.dumps(data)):
            traffic=TrafficAI(model,[])
            self.assertEqual(len(traffic.signals),4)
            self.assertTrue(all(s.center==(450,150) for s in traffic.signals))
            again=TrafficAI(model,traffic.signals)
            self.assertEqual(again.signals,[])

    def test_kiosks_do_not_overlap_buildings_or_asphalt(self):
        model,_=ground_inputs(2)
        def bounds(item):
            x,y=item['position'];w,h=item['size']
            return x-w/2,y-h/2,x+w/2,y+h/2
        def overlap(a,b):
            return a[0]<b[2] and a[2]>b[0] and a[1]<b[3] and a[3]>b[1]
        for prop in model.config['props']:
            if not prop.get('id','').startswith('s2_kiosk_'):
                continue
            with self.subTest(prop=prop['id']):
                area=bounds(prop)
                self.assertFalse(any(overlap(area,bounds(b)) for b in model.config['buildings']))
                self.assertFalse(any(overlap(area,r) for r in model.road_surface.rectangles))


if __name__=='__main__':
    unittest.main()
