"""건물 출입과 실제 정차에 연결된 유한 보행. 배회/임의 재등장은 하지 않는다."""
from math import hypot
from game.systems.city_pedestrians import Pedestrian
from game.systems.static_collision import is_circle_path_clear


class Commuter(Pedestrian):
    def __init__(self, spec, image, network):
        super().__init__({**spec,'points':[spec['source']]},image,network)
        self.spec = spec
        self.state = 'hidden'
        self.timer = spec.get('delay',0)
        self.opacity = 0.0
        self.active = False
        self.reversed_trip = False
        self.queue_slot = None
        if spec.get('initial_queue'):
            point = network.nearest(spec['destination'])
            if point is not None and hypot(point[0]-spec['destination'][0],point[1]-spec['destination'][1])<=20:
                self.x,self.y = point
                self.path = []
                self.destination = None
                self.state = 'queue'
                self.active = True
                self.opacity = 1.0
                self.facing = 0
                self.queue_slot = point

    def circles(self):
        return super().circles() if self.active else ()

    def begin(self, obstacles, road_map, player_end, player_radius, destination_override=None):
        source_port = self.spec['destination'] if self.reversed_trip else self.spec['source']
        source = self.network.nearest(source_port)
        destination_port = destination_override or (self.spec['source'] if self.reversed_trip else self.spec['destination'])
        destination = self.network.nearest(destination_port)
        if source is None or destination is None or source==destination:
            return False
        if any(hypot(node[0]-port[0],node[1]-port[1])>20 for node,port in
               ((source,source_port),(destination,destination_port))):
            return False  # 문이 막혔을 때 다른 위치에서 나타나는 것으로 덮지 않는다.
        if (hypot(source[0]-player_end[0],source[1]-player_end[1])<player_radius+16
                or not is_circle_path_clear(*source,*source,10,obstacles,(road_map.width,road_map.height))):
            return False
        path = self.network.trip(source,None,self.rng,
                                 blocked=self.occupied_nodes(obstacles,player_end,player_radius),
                                 destination=destination)
        if not path:
            return False
        self.x,self.y = source
        self.path = path
        self.destination = destination
        self.segment_origin = source
        self.trip_origin = source
        self.walk_speed = self.waiting_time = self.replan_cooldown = self.pause_remaining = 0.0
        self.velocity = (0.0,0.0)
        self.moving = False
        self.opacity = 0.0
        self.state = 'emerging'
        self.timer = .35
        self.active = True
        self.queue_slot = destination if self.spec['role']=='boarding' else None
        self.facing = self.direction(path[0][0]-source[0],path[0][1]-source[1])
        return True

    def enter(self):
        self.state = 'entering'
        self.timer = .35
        self.facing = 0 if self.spec['role']=='boarding' else 3
        self.moving = False
        self.velocity = (0.0,0.0)

    def advance(self, dt, road_map, obstacles, player_start, player_end, player_radius):
        if not self.active:
            self.timer = max(0.0,self.timer-dt)
            return
        if self.state in ('emerging','entering'):
            self.timer = max(0.0,self.timer-dt)
            self.opacity = 1-self.timer/.35 if self.state=='emerging' else self.timer/.35
            if self.timer<=0:
                if self.state=='emerging':
                    self.state = 'walking'
                else:
                    self.active = False
                    self.state = 'hidden'
                    self.queue_slot = None
                    self.timer = self.spec.get('interval',24)
                    if self.spec.get('alternate'):
                        self.reversed_trip = not self.reversed_trip
            return
        if self.state=='queue':
            self.velocity = (0.0,0.0)
            self.moving = False
            return
        super().advance(dt,road_map,obstacles,player_start,player_end,player_radius)
        if self.destination is None:
            if self.spec['role']=='boarding':
                self.state = 'queue'
                self.facing = 0
                self.moving = False
                self.velocity = (0.0,0.0)
            else:
                self.enter()

    def draw(self,camera):
        if not self.active:
            return
        # 공유 시트이므로 그린 직후 불투명도를 반드시 복원한다.
        self.image.opacify(self.opacity)
        try:
            sx,sy = camera.world_to_screen(self.x,self.y)
            if (sx+32<camera.viewport_left or sx-32>camera.viewport_left+camera.viewport_width
                    or sy+60<camera.viewport_bottom or sy>camera.viewport_bottom+camera.viewport_height):
                return
            frame = int(self.walk_time*6)%4 if self.moving else 1
            # 충돌 발 위치는 유지하고 출입 순간에만 문 방향으로 짧게 들어가는 시각 효과를 준다.
            offset = (1-self.opacity)*4 if self.spec['role']!='boarding' else -(1-self.opacity)*6
            if self.state not in ('entering','emerging'):
                offset = 0
            self.image.clip_draw(frame*64,(3-self.facing)*64,64,64,
                                 round(sx),round(sy+28+offset),64,64)
        finally:
            self.image.opacify(1.0)


class CityCommuters:
    def __init__(self, road_map, people):
        self.road_map = road_map
        self.people = people
        self.was_dwelling = False
        self.alighted = False
        self.queue_slots = tuple(dict.fromkeys(p.network.nearest(p.spec['destination'])
                                for p in people if p.spec['role']=='boarding'))

    def advance(self,dt,vehicles,static,hazards,player_start,player_end,player_radius):
        bus = next((v for v in vehicles if v.kind=='bus' and v.dwell_remaining>.05
                    and v.speed==0),None)
        if bus is not None and not self.was_dwelling:
            self.alighted = False
        self.was_dwelling = bus is not None
        for person in self.people:
            others = [c for v in vehicles for c in v.circles()]
            others.extend(c for p in self.people if p is not person for c in p.circles())
            obstacles = (*static,*hazards,*others)
            walking = any(p is not person and p.network is person.network and p.active
                          and p.state in ('walking','emerging','entering')
                          for p in self.people)
            role = person.spec['role']
            claimed = {p.queue_slot for p in self.people if p is not person and p.active
                       and p.spec['role']=='boarding'}
            if person.state=='queue':
                dock = person.network.nearest(person.spec.get('boarding_point',person.spec['destination']))
                if hypot(person.x-dock[0],person.y-dock[1])<5:
                    if (bus is not None and bus.dwell_remaining>.4
                            and hypot(person.x-bus.pose[0],person.y-bus.pose[1])<80):
                        person.enter()
                elif dock not in claimed:
                    if not any(hypot(p.x-dock[0],p.y-dock[1])<28
                               for p in self.people if p is not person and p.active):
                        path = person.network.trip((person.x,person.y),None,person.rng,destination=dock)
                        if path:
                            person.path = path
                            person.destination = dock
                            person.segment_origin = (person.x,person.y)
                            person.pause_remaining = 0
                            person.state = 'walking'
                            person.queue_slot = dock
            if not person.active and person.timer<=0:
                if role=='alighting':
                    if bus is not None and bus.dwell_remaining>.7 and not self.alighted:
                        if person.begin(obstacles,self.road_map,player_end,player_radius):
                            self.alighted = True
                elif not walking and (role=='store' or bus is None):
                    if role=='boarding':
                        free = next((slot for slot in self.queue_slots if slot not in claimed),None)
                        if free is not None:
                            person.begin(obstacles,self.road_map,player_end,player_radius,free)
                    else:
                        person.begin(obstacles,self.road_map,player_end,player_radius)
            person.advance(dt,self.road_map,obstacles,player_start,player_end,player_radius)
