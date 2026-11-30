"""건물 출입 생명주기·정류장 조건·실제 맵 동선의 창 없는 검사."""
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from game.systems.city_pedestrians import WalkingNetwork
from game.systems.city_commuters import Commuter, CityCommuters
from game.systems.static_collision import RectObstacle


class CommuterTests(unittest.TestCase):
    def setUp(self):
        self.map=SimpleNamespace(width=500,height=500,is_point_on_road=lambda x,y:False)
        self.net=WalkingNetwork((32,32,224,128),self.map,[])
        self.spec=dict(id='test',role='building',source=[32,32],destination=[128,32],speed=32)

    def test_finite_journey_disappears_and_has_no_invisible_collision(self):
        p=Commuter(self.spec,None,self.net)
        self.assertEqual(p.circles(),())
        self.assertTrue(p.begin([],self.map,(450,450),18))
        for _ in range(300):
            p.advance(.05,self.map,[],(450,450),(450,450),18)
            if not p.active:
                break
        self.assertFalse(p.active)
        self.assertEqual((p.x,p.y),self.net.nearest(self.spec['destination']))
        self.assertEqual(p.circles(),())
        self.assertEqual(p.completed_trips,1)

    def test_boarding_waits_for_actual_bus_dwell(self):
        p=Commuter({**self.spec,'role':'boarding'},None,self.net)
        p.active=True;p.state='queue';p.x=128;p.y=32
        manager=CityCommuters(self.map,[p])
        bus=SimpleNamespace(kind='bus',dwell_remaining=0,speed=20,pose=(128,0,0),circles=lambda:())
        manager.advance(.1,[bus],[],[],(450,450),(450,450),18)
        self.assertEqual(p.state,'queue')
        bus.speed=0;bus.dwell_remaining=2
        manager.advance(.1,[bus],[],[],(450,450),(450,450),18)
        self.assertEqual(p.state,'entering')

    def test_alighting_only_once_per_station_visit(self):
        p=Commuter({**self.spec,'role':'alighting'},None,self.net)
        manager=CityCommuters(self.map,[p])
        bus=SimpleNamespace(kind='bus',dwell_remaining=0,speed=0,pose=(32,0,0),circles=lambda:())
        manager.advance(.1,[bus],[],[],(450,450),(450,450),18)
        self.assertFalse(p.active)
        bus.dwell_remaining=2
        manager.advance(.1,[bus],[],[],(450,450),(450,450),18)
        self.assertTrue(p.active)
        p.active=False;p.state='hidden';p.timer=0
        manager.advance(.1,[bus],[],[],(450,450),(450,450),18)
        self.assertFalse(p.active)

    def test_actual_station_door_and_bus_routes_are_connected(self):
        from tools.build_ground_cache import ground_inputs
        model,_=ground_inputs(2)
        obstacles=[]
        for item in model.config['buildings']+model.config['props']:
            collision=item.get('collision')
            if collision:
                x,y=(item['position'][i]+collision.get('offset',[0,0])[i] for i in (0,1))
                w,h=collision['size']
                obstacles.append(RectObstacle((x-w/2,y-h/2,x+w/2,y+h/2)))
        for item in model.config['buildings']:
            zone=item.get('delivery_zone') or item.get('pickup_zone')
            if zone:
                x,y=(item['position'][i]+zone['offset'][i] for i in (0,1))
                w,h=zone['size']
                obstacles.append(RectObstacle((x-w/2,y-h/2,x+w/2,y+h/2)))
        root=Path(__file__).resolve().parents[1]
        data=json.loads((root/model.config['traffic_routes_file']).read_text(encoding='utf-8'))
        for spec in data['pedestrian_journeys']:
            with self.subTest(role=spec['role']):
                net=WalkingNetwork(spec['walk_bounds'],model,obstacles,walk_areas=spec['walk_areas'])
                p=Commuter(spec,None,net)
                self.assertTrue(p.begin(obstacles,model,(750,520),18))
                self.assertTrue(p.path)
                for node in p.path:
                    self.assertIn(node,net.edges)
                for _ in range(1200):
                    p.advance(.05,model,obstacles,(750,520),(750,520),18)
                    if not p.active or p.state=='queue':
                        break
                self.assertEqual(p.state,'queue' if spec['role']=='boarding' else 'hidden')
                if spec.get('alternate'):
                    self.assertTrue(p.reversed_trip)
                    self.assertTrue(p.begin(obstacles,model,(750,520),18))
                    for _ in range(1200):
                        p.advance(.05,model,obstacles,(750,520),(750,520),18)
                        if not p.active:
                            break
                    self.assertEqual(p.state,'hidden')
                    self.assertFalse(p.reversed_trip)
                    self.assertEqual((p.x,p.y),net.nearest(spec['source']))

    def test_queue_boards_in_order_then_allows_alighting(self):
        front=Commuter({**self.spec,'id':'front','role':'boarding','initial_queue':True,
                        'destination':[128,32],'boarding_point':[128,32]},None,self.net)
        rear=Commuter({**self.spec,'id':'rear','role':'boarding','initial_queue':True,
                       'destination':[160,32],'boarding_point':[128,32]},None,self.net)
        leaving=Commuter({**self.spec,'id':'leaving','role':'alighting',
                          'source':[128,32],'destination':[32,32]},None,self.net)
        bus=SimpleNamespace(kind='bus',dwell_remaining=3,speed=0,pose=(128,0,0),circles=lambda:())
        manager=CityCommuters(self.map,[front,rear,leaving])
        for _ in range(58):
            manager.advance(.05,[bus],[],[],(450,450),(450,450),18)
            bus.dwell_remaining-=.05
        self.assertFalse(front.active)
        self.assertFalse(rear.active)
        self.assertTrue(leaving.active)
        self.assertTrue(manager.alighted)

    def test_refill_reserves_free_slot_and_avoids_person_at_front(self):
        fresh=Commuter({**self.spec,'id':'fresh','role':'boarding','interval':24,
                        'destination':[128,32],'boarding_point':[128,32]},None,self.net)
        waiting=Commuter({**self.spec,'id':'waiting','role':'boarding','initial_queue':True,
                          'destination':[160,32],'boarding_point':[128,32]},None,self.net)
        # 이전 뒷사람이 앞자리로 이동한 뒤 새 승객이 도착하는 상황이다.
        waiting.x=128;waiting.y=32;waiting.queue_slot=(128,32)
        manager=CityCommuters(self.map,[fresh,waiting])
        manager.advance(.05,[],[],[],(450,450),(450,450),18)
        self.assertEqual(fresh.destination,(160,32))
        self.assertNotEqual(fresh.queue_slot,waiting.queue_slot)
        self.assertNotIn((128,32),fresh.path)

    def test_remote_store_runs_independently_of_station_and_bus(self):
        station=Commuter(self.spec,None,self.net)
        self.assertTrue(station.begin([],self.map,(450,450),18))
        other_net=WalkingNetwork((256,32,448,128),self.map,[])
        store=Commuter({**self.spec,'id':'store','role':'store','source':[288,32],
                       'destination':[384,32]},None,other_net)
        manager=CityCommuters(self.map,[station,store])
        bus=SimpleNamespace(kind='bus',dwell_remaining=2,speed=0,pose=(32,0,0),circles=lambda:())
        manager.advance(.05,[bus],[],[],(450,450),(450,450),18)
        self.assertTrue(station.active)
        self.assertTrue(store.active)


if __name__=='__main__':
    unittest.main()
