"""보행 목적지 유지와 경로·실제 이동의 회귀 검사. SDL 창을 열지 않는다."""
import unittest
from random import Random
from types import SimpleNamespace
from game.systems.city_pedestrians import WalkingNetwork, Pedestrian


class PedestrianTests(unittest.TestCase):
    def setUp(self):
        self.map = SimpleNamespace(width=500,height=500,is_point_on_road=lambda x,y:False)
        self.network = WalkingNetwork((32,32,224,128),self.map,[],
                                      [(32,32),(224,32),(224,128),(32,128)])

    def test_blocked_goal_is_preserved_instead_of_replaced(self):
        goal = (224,128)
        self.assertEqual(self.network.trip((32,32),None,Random(0),[goal],goal),[])

    def test_path_has_few_turns_and_does_not_cross_blocked_nodes(self):
        wall = {(128,y) for y in range(32,113,16)}
        path = self.network.trip((32,32),None,Random(0),wall,(224,32))
        self.assertEqual(path[-1],(224,32))
        self.assertFalse(set(path)&wall)
        points = [(32,32),*path]
        directions = [(b[0]-a[0],b[1]-a[1]) for a,b in zip(points,points[1:])]
        self.assertLessEqual(sum(a!=b for a,b in zip(directions,directions[1:])),3)

    def test_recent_landmark_is_not_immediately_selected(self):
        recent = [(224,32),(224,128)]
        path = self.network.trip((32,32),None,Random(1),recent=recent)
        self.assertEqual(path[-1],(32,128))

    def test_acceleration_and_destination_arrival(self):
        person = Pedestrian(dict(id='walker',points=[(32,32)],speed=24),None,self.network)
        person.pause_remaining = 0
        goal = person.destination
        old = person.pose
        person.advance(.1,self.map,[],(450,450),(450,450),18)
        self.assertGreater(person.x+person.y,old[0]+old[1])
        self.assertLess(person.walk_speed,person.speed)
        self.assertEqual(person.destination,goal)
        for _ in range(2000):
            person.advance(.05,self.map,[],(450,450),(450,450),18)
            if person.completed_trips:
                break
        self.assertEqual((person.x,person.y),goal)
        self.assertEqual(person.completed_trips,1)
        self.assertEqual(person.pause_remaining,0)


if __name__=='__main__':
    unittest.main()
