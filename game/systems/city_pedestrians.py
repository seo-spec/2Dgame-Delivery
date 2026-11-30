"""보행 구역에서 여러 목적지를 골라 이동한다. 차도 횡단은 하지 않는다."""
from collections import deque
from math import atan2, hypot
from random import Random
from game.core import loading_feedback
from game.systems.static_collision import (CircleObstacle, is_circle_path_clear,
                                           _sweep_round, circle_touches_bounds)


class WalkingNetwork:
    STEP = 16

    def __init__(self, bounds, road_map, obstacles):
        l,b,r,t = bounds
        nearby = tuple(o for o in obstacles if not
                       (o.bounds[2]<l-10 or o.bounds[0]>r+10 or o.bounds[3]<b-10 or o.bounds[1]>t+10))
        self.edges = {}
        size = (road_map.width,road_map.height)
        def off_road(x,y):
            return not any(road_map.is_point_on_road(x+dx,y+dy)
                           for dx,dy in ((0,0),(-10,0),(10,0),(0,-10),(0,10)))
        for x in range(l,r+1,self.STEP):
            loading_feedback.checkpoint()
            for y in range(b,t+1,self.STEP):
                if off_road(x,y) and not any(circle_touches_bounds(x,y,10,o.bounds) for o in nearby):
                    self.edges[x,y] = []
        for (x,y),neighbors in self.edges.items():
            for other in ((x+self.STEP,y),(x,y+self.STEP)):
                if (other in self.edges and off_road((x+other[0])/2,(y+other[1])/2)
                        and is_circle_path_clear(x,y,*other,10,nearby,size)):
                    neighbors.append(other)
                    self.edges[other].append((x,y))

    def nearest(self, point):
        return min(self.edges,key=lambda p:hypot(p[0]-point[0],p[1]-point[1]),default=None)

    def trip(self, start, previous, rng):
        parents = {start:None}
        distances = {start:0}
        queue = deque([start])
        while queue:
            node = queue.popleft()
            for neighbor in self.edges[node]:
                if neighbor not in parents:
                    parents[neighbor] = node
                    distances[neighbor] = distances[node]+1
                    queue.append(neighbor)
        farthest = max(distances.values())
        candidates = [p for p,n in distances.items() if n>=max(4,farthest*.65) and p!=previous]
        if not candidates:
            candidates = [p for p in parents if p!=start and p!=previous]
        if not candidates:
            candidates = [p for p in parents if p!=start]
        if not candidates:
            return []
        path = [rng.choice(candidates)]
        while parents[path[-1]] is not None:
            path.append(parents[path[-1]])
        return list(reversed(path))[1:]


class Pedestrian:
    def __init__(self, spec, image, network):
        self.network = network
        self.rng = Random(spec['id'])
        points = spec['points']
        initial = points[int(spec.get('phase',0)*len(points)) % len(points)]
        start = network.nearest(initial)
        self.x,self.y = start if start is not None else initial
        self.speed = spec.get('speed',24.0)
        self.image = image
        self.obstacle_id = CircleObstacle(0,0,9).obstacle_id
        self.velocity = (0.0,0.0)
        self.walk_time = 0.0
        self.moving = False
        self.pause_remaining = self.rng.uniform(0.0,1.5)
        self.facing = 0
        self.angle = -1.5707963267948966
        self.previous_origin = None
        self.trip_origin = start
        self.segment_origin = start
        self.path = [] if start is None else network.trip(start,None,self.rng)
        self.waiting_time = 0.0
        if start is None or not self.path:
            print(f"[보행] {spec['id']}: 연결된 보행 경로가 없어 대기합니다.")

    @staticmethod
    def direction(dx,dy):
        if abs(dx)>abs(dy):
            return 2 if dx>0 else 1
        return 3 if dy>0 else 0

    @property
    def pose(self):
        return self.x,self.y,self.angle

    def circles(self):
        return (CircleObstacle(self.x,self.y,9,self.obstacle_id),)

    def bounds(self):
        return self.x-9,self.y-9,self.x+9,self.y+9

    def advance(self, dt, road_map, obstacles, player_start, player_end, player_radius):
        self.velocity = (0.0,0.0)
        self.moving = False
        if dt<=0:
            return
        if self.pause_remaining>0:
            self.pause_remaining=max(0.0,self.pause_remaining-dt)
            return
        if not self.path:
            start = (self.x,self.y)
            if start in self.network.edges:
                self.path = self.network.trip(start,self.previous_origin,self.rng)
                self.trip_origin = start
            if not self.path:
                self.pause_remaining = 2.0
                return
        target = self.path[0]
        dx,dy = target[0]-self.x,target[1]-self.y
        length = hypot(dx,dy)
        step = min(length,self.speed*dt)
        nx,ny = target if step>=length else (self.x+dx/length*step,self.y+dy/length*step)
        blocked = not is_circle_path_clear(self.x,self.y,nx,ny,10,obstacles,
                                          (road_map.width,road_map.height))
        blocked |= any(road_map.is_point_on_road(px,py) for px,py in
                       ((nx,ny),(nx-10,ny),(nx+10,ny),(nx,ny-10),(nx,ny+10)))
        blocked |= (hypot(nx-player_start[0],ny-player_start[1])<player_radius+15
                    or _sweep_round(*player_start,player_end[0]-player_start[0],
                                    player_end[1]-player_start[1],nx,ny,player_radius+15) is not None)
        if blocked:
            self.waiting_time += dt
            # 마주 보고 막히면 마지막 연결점까지 물러나 다른 목적지를 고른다.
            if self.waiting_time>=2.5:
                if (self.x,self.y) in self.network.edges:
                    self.path = self.network.trip((self.x,self.y),target,self.rng)
                elif self.segment_origin is not None:
                    self.path = [self.segment_origin]
                self.pause_remaining = self.rng.uniform(.3,1.0)
                self.waiting_time = 0.0
            return
        self.waiting_time = 0.0
        self.moving = True
        self.facing = self.direction(dx,dy)
        self.angle = atan2(dy,dx)
        self.velocity = ((nx-self.x)/dt,(ny-self.y)/dt)
        self.x,self.y = nx,ny
        self.walk_time += dt
        if step>=length:
            self.segment_origin = target
            self.path.pop(0)
            if not self.path:
                self.pause_remaining = self.rng.uniform(1.2,3.8)
                self.previous_origin = self.trip_origin

    def draw(self, camera):
        sx,sy=camera.world_to_screen(self.x,self.y)
        if (sx+32<camera.viewport_left or sx-32>camera.viewport_left+camera.viewport_width
                or sy+60<camera.viewport_bottom or sy>camera.viewport_bottom+camera.viewport_height):
            return
        frame=int(self.walk_time*6)%4 if self.moving else 1
        self.image.clip_draw(frame*64,(3-self.facing)*64,64,64,round(sx),round(sy+28),64,64)
