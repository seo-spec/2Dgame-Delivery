"""보행 구역에서 여러 목적지를 골라 이동한다. 차도 횡단은 하지 않는다."""
from collections import deque
from math import atan2, hypot
from random import Random
from heapq import heappop, heappush
from itertools import count
from game.core import loading_feedback
from game.systems.static_collision import (CircleObstacle, is_circle_path_clear,
                                           _sweep_round, circle_touches_bounds)


class WalkingNetwork:
    STEP = 16

    def __init__(self, bounds, road_map, obstacles, landmarks=(), walk_areas=()):
        self.bounds = bounds
        self.road_map = road_map
        self.walk_areas = walk_areas
        l,b,r,t = bounds
        nearby = tuple(o for o in obstacles if not
                       (o.bounds[2]<l-10 or o.bounds[0]>r+10 or o.bounds[3]<b-10 or o.bounds[1]>t+10))
        self.edges = {}
        size = (road_map.width,road_map.height)
        def off_road(x,y):
            return self.off_road(x,y)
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
        self.destinations = tuple(dict.fromkeys(p for p in
                                 (self.nearest(point) for point in landmarks) if p is not None))

    def off_road(self,x,y):
        # 역 문 앞의 지정된 보행 연결부만 허용한다. 일반 차도 횡단은 허용하지 않는다.
        return not any(self.road_map.is_point_on_road(x+dx,y+dy)
                       and not any(l<=x+dx<=r and b<=y+dy<=t for l,b,r,t in self.walk_areas)
                       for dx,dy in ((0,0),(-10,0),(10,0),(0,-10),(0,10)))

    def nearest(self, point):
        return min(self.edges,key=lambda p:hypot(p[0]-point[0],p[1]-point[1]),default=None)

    def trip(self, start, previous, rng, blocked=(), destination=None, recent=(), heading=None):
        blocked = set(blocked)
        # 방향을 상태에 포함해 같은 길이일 때 잦은 꺾임·즉시 뒤돌기를 피한다.
        origin = (start,heading)
        parents = {origin:None}
        costs = {origin:0.0}
        best = {}
        serial = count()
        queue = [(0.0,next(serial),origin)]
        while queue:
            cost,_,state = heappop(queue)
            if cost != costs[state]:
                continue
            node,direction = state
            if node not in best:
                best[node] = state
            for neighbor in self.edges[node]:
                if neighbor in blocked:
                    continue
                dx,dy = neighbor[0]-node[0],neighbor[1]-node[1]
                turn = Pedestrian.direction(dx,dy)
                extra = 0 if direction is None or turn==direction else 12
                if direction is not None and (turn,direction) in ((0,3),(3,0),(1,2),(2,1)):
                    extra = 40
                successor = (neighbor,turn)
                total = cost+self.STEP+extra
                if total < costs.get(successor,float('inf')):
                    costs[successor] = total
                    parents[successor] = state
                    heappush(queue,(total,next(serial),successor))
        if destination is not None:
            if destination not in best or destination==start:
                return []
            goal = destination
        else:
            choices = [p for p in self.destinations if p in best and p!=start]
            if not choices:
                choices = [p for p in best if p!=start]
            fresh = [p for p in choices if p not in recent and p!=previous]
            choices = fresh or [p for p in choices if p!=previous] or choices
            far = [p for p in choices if costs[best[p]]>=96]
            choices = far or choices
            if not choices:
                return []
            goal = rng.choice(choices)
        path = [best[goal]]
        while parents[path[-1]] is not None:
            path.append(parents[path[-1]])
        return [state[0] for state in reversed(path)][1:]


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
        self.destination = self.path[-1] if self.path else None
        self.recent_destinations = deque([start],maxlen=3)
        self.walk_speed = 0.0
        self.waiting_time = 0.0
        self.replan_cooldown = 0.0
        self.completed_trips = 0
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

    def occupied_nodes(self, obstacles, player_end, player_radius):
        dynamic = [o for o in obstacles if isinstance(o,CircleObstacle)
                   and circle_touches_bounds(o.x,o.y,o.radius+12,self.network.bounds)]
        dynamic.append(CircleObstacle(*player_end,player_radius+5,-1))
        return {point for point in self.network.edges if any(
            hypot(point[0]-o.x,point[1]-o.y)<o.radius+12 for o in dynamic)}

    def advance(self, dt, road_map, obstacles, player_start, player_end, player_radius):
        self.velocity = (0.0,0.0)
        self.moving = False
        if dt<=0:
            return
        self.replan_cooldown = max(0.0,self.replan_cooldown-dt)
        if self.pause_remaining>0:
            self.walk_speed = 0.0
            self.pause_remaining=max(0.0,self.pause_remaining-dt)
            return
        if not self.path:
            start = (self.x,self.y)
            if start in self.network.edges:
                self.path = self.network.trip(start,self.previous_origin,self.rng,
                                              blocked=self.occupied_nodes(obstacles,player_end,player_radius),
                                              destination=self.destination,
                                              recent=self.recent_destinations,heading=self.facing)
                self.trip_origin = start
                if self.path:
                    self.destination = self.path[-1]
            if not self.path:
                self.pause_remaining = .6
                self.walk_speed = 0.0
                return
        target = self.path[0]
        dx,dy = target[0]-self.x,target[1]-self.y
        length = hypot(dx,dy)
        self.walk_speed = min(self.speed,self.walk_speed+50*dt)
        step = min(length,self.walk_speed*dt)
        nx,ny = target if step>=length else (self.x+dx/length*step,self.y+dy/length*step)
        blocked = not is_circle_path_clear(self.x,self.y,nx,ny,10,obstacles,
                                          (road_map.width,road_map.height))
        blocked |= not self.network.off_road(nx,ny)
        blocked |= (hypot(nx-player_start[0],ny-player_start[1])<player_radius+15
                    or _sweep_round(*player_start,player_end[0]-player_start[0],
                                    player_end[1]-player_start[1],nx,ny,player_radius+15) is not None)
        if blocked:
            self.walk_speed = 0.0
            self.waiting_time += dt
            # 막힌 사람/운석이 점유한 노드를 제외하고 경로를 다시 고른다.
            # 마주친 두 사람이 동시에 후퇴하지 않도록 고유 ID로 양보 순서를 정한다.
            yielding = any(isinstance(o,CircleObstacle) and o.radius<=10
                           and o.obstacle_id<self.obstacle_id
                           and hypot(o.x-self.x,o.y-self.y)<42 for o in obstacles)
            delay = .65 if yielding else 1.4
            if self.waiting_time>=delay and self.replan_cooldown<=0:
                occupied = self.occupied_nodes(obstacles,player_end,player_radius)
                if (self.x,self.y) in self.network.edges:
                    alternative = self.network.trip((self.x,self.y),self.previous_origin,
                                                    self.rng,occupied,self.destination,
                                                    self.recent_destinations,self.facing)
                    if alternative:
                        self.path = alternative
                elif self.segment_origin is not None and self.waiting_time>=delay+.4:
                    self.path = [self.segment_origin]
                self.replan_cooldown = 1.0
            return
        self.waiting_time = 0.0
        self.moving = True
        self.facing = self.direction(dx,dy)
        self.angle = atan2(dy,dx)
        self.velocity = ((nx-self.x)/dt,(ny-self.y)/dt)
        self.x,self.y = nx,ny
        self.walk_time += step/self.speed
        if step>=length:
            self.segment_origin = target
            self.path.pop(0)
            if not self.path and target==self.destination:
                self.recent_destinations.append(self.destination)
                self.destination = None
                self.completed_trips += 1
                # 매 도착/후퇴마다 오래 쉬지 않는다. 실제 이동 세 번에 한 번만 짧게 쉰다.
                self.pause_remaining = (self.rng.uniform(.5,1.2)
                                        if self.completed_trips%3==0 else 0.0)
                self.previous_origin = self.trip_origin

    def draw(self, camera):
        sx,sy=camera.world_to_screen(self.x,self.y)
        if (sx+32<camera.viewport_left or sx-32>camera.viewport_left+camera.viewport_width
                or sy+60<camera.viewport_bottom or sy>camera.viewport_bottom+camera.viewport_height):
            return
        frame=int(self.walk_time*6)%4 if self.moving else 1
        self.image.clip_draw(frame*64,(3-self.facing)*64,64,64,round(sx),round(sy+28),64,64)
