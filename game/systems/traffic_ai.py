"""2단계의 직선/원호 경로 주행, 실제 신호와 장애물 대기. 외부 AI 의존성 없음."""
from dataclasses import dataclass, field
from math import atan2, cos, sin, hypot, pi, radians, ceil, floor, isfinite
import json
from pathlib import Path
from importlib import import_module

from pico2d import load_image, draw_line
from game.config.traffic import TRAFFIC_SPRITES
from game.world.start_scene_art import load_compact_image
from game.world.npc_art import load_npc_sheet
from game.systems.static_collision import (CircleObstacle, RectObstacle, circle_touches_bounds,
                                           _sweep_round)
from game.world.traffic_signal import TrafficSignal
from game.systems.city_pedestrians import WalkingNetwork
from game.systems.city_commuters import Commuter, CityCommuters
from game.core import loading_feedback

ROOT = Path(__file__).resolve().parents[2]
GAP = 8.0
BRAKING = 210.0
ACCELERATION = 90.0


class Route:
    def __init__(self, segments):
        self.parts = []
        self.length = 0.0
        for item in segments:
            if item['kind'] == 'line':
                a, b = item['start'], item['end']
                length = hypot(b[0] - a[0], b[1] - a[1])
            elif item['kind'] == 'arc':
                length = abs(radians(item['end_degrees'] - item['start_degrees'])) * item['radius']
            else:
                raise ValueError('지원하지 않는 교통 경로 종류')
            if not isfinite(length) or length <= 0:
                raise ValueError('교통 경로 길이는 양수여야 합니다.')
            self.parts.append((self.length, length, item))
            self.length += length
        if not self.parts:
            raise ValueError('교통 경로가 비어 있습니다.')
        # 데이터 로드 시 이음새를 검사한다. 잘못된 경로를 순간 이동으로 덮지 않는다.
        for index, (_, _, item) in enumerate(self.parts):
            a = self._pose(item, 1)
            b = self._pose(self.parts[(index + 1) % len(self.parts)][2], 0)
            if hypot(a[0] - b[0], a[1] - b[1]) > 0.01 or cos(a[2] - b[2]) < 0.999:
                raise ValueError('교통 경로 위치/방향이 연속되지 않습니다.')

    @staticmethod
    def _pose(item, ratio):
        if item['kind'] == 'line':
            a, b = item['start'], item['end']
            return (a[0] + (b[0] - a[0]) * ratio, a[1] + (b[1] - a[1]) * ratio,
                    atan2(b[1] - a[1], b[0] - a[0]))
        start, end = radians(item['start_degrees']), radians(item['end_degrees'])
        angle = start + (end - start) * ratio
        x, y = item['center']
        radius = item['radius']
        return x + cos(angle) * radius, y + sin(angle) * radius, angle + (pi/2 if end > start else -pi/2)

    def pose(self, distance):
        distance %= self.length
        for offset, length, item in self.parts:
            if distance < offset + length:
                return self._pose(item, (distance - offset) / length)
        return self._pose(self.parts[-1][2], 1)

    def signal_stop(self, signal, half_length):
        fx, fy = signal.forward_x, signal.forward_y
        rx, ry = fy, -fx
        x = signal.center[0] - fx * (signal.entry_distance + half_length + 4)
        y = signal.center[1] - fy * (signal.entry_distance + half_length + 4)
        for offset, length, item in self.parts:
            if item['kind'] != 'line':
                continue
            ax, ay, angle = self._pose(item, 0)
            dx, dy = cos(angle), sin(angle)
            along = (x-ax)*dx + (y-ay)*dy
            lane = (ax-x)*rx + (ay-y)*ry
            if dx*fx + dy*fy > 0.99 and 0 < lane < signal.road_width/2 and 0 <= along <= length:
                return offset + along
        return None

    def speed_ceiling(self, distance, maximum):
        """작은 골목 원호는 미리 감속하고 큰 외곽 원호는 기존 속도를 유지한다."""
        distance %= self.length
        ceiling = maximum
        for offset, length, item in self.parts:
            if item['kind'] != 'arc':
                continue
            corner_speed = (90.0 * item['radius']) ** .5
            ahead = 0.0 if offset <= distance < offset+length else (offset-distance) % self.length
            ceiling = min(ceiling, (corner_speed**2 + 2*BRAKING*ahead)**.5)
        return ceiling

    def junction_spans(self, center, radius):
        """진입 전에 차체까지 멈출 수 있도록 넓힌 교차로 구간을 초기화 때 구한다."""
        count = ceil(self.length/8)
        step = self.length/count
        inside = [hypot(self.pose(i*step)[0]-center[0],
                        self.pose(i*step)[1]-center[1]) <= radius for i in range(count)]
        spans = []
        if not any(inside) or all(inside):
            return spans
        for i in range(count):
            if inside[i] and not inside[i-1]:
                j = i+1
                while inside[j%count]:
                    j += 1
                spans.append((((i-1)*step)%self.length,(j-i+1)*step))
        return spans

    def point_distance(self, point):
        for offset,length,item in self.parts:
            if item['kind'] != 'line':
                continue
            x,y,angle=self._pose(item,0)
            along=(point[0]-x)*cos(angle)+(point[1]-y)*sin(angle)
            side=(point[0]-x)*sin(angle)-(point[1]-y)*cos(angle)
            if abs(side)<1 and 0<=along<=length:
                return offset+along
        raise ValueError('정류장이 차량 직선 경로 위에 없습니다.')


@dataclass
class Vehicle:
    route: Route
    kind: str
    image: object
    max_speed: float
    width: float
    length: float
    obstacle_id: int
    sprite_spec: dict
    distance: float = 0.0
    speed: float = 0.0
    state: str = '주행'
    velocity: tuple = (0.0, 0.0)
    stops: list = field(default_factory=list)
    served_stops: set = field(default_factory=set)
    dwell_remaining: float = 0.0

    @property
    def pose(self):
        return self.route.pose(self.distance)

    def circles(self, distance=None):
        x, y, angle = self.route.pose(self.distance if distance is None else distance)
        radius = self.width / 2
        offset = self.length / 2 - radius
        count=max(3,ceil(offset*2/radius)+1)
        return tuple(CircleObstacle(x + cos(angle)*part, y + sin(angle)*part, radius,self.obstacle_id)
                     for part in (-offset+offset*2*i/(count-1) for i in range(count)))

    def bounds(self):
        circles = self.circles()
        return (min(c.x-c.radius for c in circles), min(c.y-c.radius for c in circles),
                max(c.x+c.radius for c in circles), max(c.y+c.radius for c in circles))


class TrafficAI:
    def __init__(self, road_map, signals, static=()):
        self.road_map = road_map
        self.camera = road_map.camera
        self.images = {}
        self.vehicles = []
        self.pedestrians = []
        self.commuters = None
        self.signal_stops = {}
        self.previous_circles = {}
        self.motion_dt = 0.0
        self.signals = []
        self.junctions = []
        self.junction_owners = {}
        self.junction_requests = {}
        self.clock = 0.0
        self.scramble = None
        path = road_map.config.get('traffic_routes_file')
        if road_map.stage_config.stage_id not in (2, 3) or not path:
            return
        data = json.loads((ROOT / path).read_text(encoding='utf-8'))
        if not data.get('enabled'):
            return
        # 추가 데이터가 남아 있어도 십자 교차로에만 신호를 허용한다.
        # 화면·NPC·기존 벌금 시스템이 같은 신호 객체를 공유한다.
        for node in data.get('signal_nodes', []):
            column, row = node['tile']
            mask = road_map.roads.get((column, row), 0)
            center = ((column+.5)*road_map.tile_size, (row+.5)*road_map.tile_size)
            if mask != 15:
                continue
            if any(signal.center==center for signal in signals):
                continue  # 월드에서 이미 만든 십자 신호를 중복 생성하지 않는다.
            for fx, fy, incoming_bit in ((1,0,8),(-1,0,2),(0,1,4),(0,-1,1)):
                if mask & incoming_bit:
                    self.signals.append(TrafficSignal(self.camera, center, (fx,fy),
                                                     road_map.geometry.road_width,
                                                     road_map.geometry.sidewalk_width))
        all_signals = [*signals, *self.signals]
        self.scramble_signals = []
        if road_map.stage_config.stage_id == 3:
            from game.systems.scramble import Scramble
            self.scramble_signals = [s for s in all_signals if s.center == (2700,2700)]
            for signal in self.scramble_signals:
                signal.scramble = True
            self.scramble = Scramble(self)
        for spec in data['routes']:
            kind = spec['vehicle']
            if kind not in ('car', 'motorcycle', 'bus'):
                raise ValueError('지원하지 않는 교통 차량 종류')
            sprite_name = spec.get('sprite', 'orange_car' if kind == 'car' else 'motorcycle')
            sprite = TRAFFIC_SPRITES[sprite_name]
            if sprite_name not in self.images:
                if sprite.get('compact'):
                    image = load_compact_image(sprite['path'].name, sprite.get('texture_size',(32,64)),
                                               sprite['path'].parent)
                else:
                    image = load_image(str(sprite['path']))
                import_module('pico2d.pico2d').SDL_SetTextureScaleMode(image.texture, 0)
                self.images[sprite_name] = image
            width, length = sprite['width'], sprite['length']
            # 기존 장애물과 같은 ID 공급원을 사용한다. 차체의 모든 원은 한 차량 ID를 공유한다.
            obstacle_id = CircleObstacle(0,0,1).obstacle_id
            vehicle = Vehicle(Route(spec['segments']), kind, self.images[sprite_name],
                              float(spec['speed_initial']), width, length, obstacle_id, sprite)
            phase = float(spec.get('start_fraction', 0.0))
            if not isfinite(phase) or not 0 <= phase < 1:
                raise ValueError('교통 시작 위상은 0 이상 1 미만이어야 합니다.')
            vehicle.distance = vehicle.route.length * phase
            # 승하차 대기는 실제 맵의 정류장과 연결된 버스에만 허용한다.
            for stop in spec.get('stops',[]) if kind == 'bus' else ():
                station = next((item for item in road_map.config.get('props',[])
                                if item.get('id') == stop.get('station_id')
                                and item.get('asset') == 'bus_stop'),None)
                if station is None:
                    raise ValueError('버스 승하차 지점에 실제 정류장 연결이 없습니다.')
                if hypot(station['position'][0]-stop['point'][0],
                         station['position'][1]-stop['point'][1]) > 140:
                    raise ValueError('버스 승하차 위치가 정류장에서 너무 멉니다.')
                vehicle.stops.append((vehicle.route.point_distance(stop['point']),
                                      max(0.0,float(stop.get('dwell_seconds',3.0)))))
            if not isfinite(vehicle.max_speed) or vehicle.max_speed <= 0:
                raise ValueError('교통 차량 속도는 양수여야 합니다.')
            self.vehicles.append(vehicle)
            self.signal_stops[obstacle_id] = [(signal, stop) for signal in all_signals
                if (stop := vehicle.route.signal_stop(signal, length/2)) is not None]
        # 통행 순서를 차들이 서로 접촉하기 전에 결정한다. 교차로 밖 차간 대기는 기존 규칙이다.
        for tile,mask in road_map.roads.items():
            if mask.bit_count()<3:
                continue
            center = tuple((v+.5)*road_map.tile_size for v in tile)
            spans = {}
            for vehicle in self.vehicles:
                loading_feedback.checkpoint()
                spans[vehicle.obstacle_id] = vehicle.route.junction_spans(
                    center,road_map.geometry.road_width/2+vehicle.length/2+GAP+8)
            self.junctions.append(spans)
        placed = []
        occupied = set()
        for vehicle in self.vehicles:
            initial = vehicle.distance
            for offset in range(0,ceil(vehicle.route.length),32):
                vehicle.distance = (initial+offset)%vehicle.route.length
                if not all(road_map.is_circle_on_road(c.x,c.y,c.radius) for c in vehicle.circles()):
                    continue
                zones = {i for i,spans in enumerate(self.junctions)
                         if self._junction_position(vehicle,spans)[0]}
                if zones & occupied:
                    continue
                if any(hypot(a.x-b.x,a.y-b.y)<a.radius+b.radius+GAP+12
                       for a in vehicle.circles() for b in placed):
                    continue
                placed.extend(vehicle.circles())
                occupied.update(zones)
                break
            else:
                raise ValueError('교통 차량의 안전한 시작 위치를 찾지 못했습니다.')
        if data.get('pedestrian_journeys'):
            sheets=[]
            for index in range(2):
                sheet=load_npc_sheet('commuter',index)
                self.images[f'pedestrians_{index}']=sheet
                sheets.append(sheet)
            # 고객의 실제 상호작용 구역은 배경 보행자의 목적지에서 제외한다.
            forbidden = list(static)
            for building in road_map.config.get('buildings',[]):
                zone = building.get('delivery_zone') or building.get('pickup_zone')
                if zone:
                    x,y = (building['position'][i]+zone['offset'][i] for i in (0,1))
                    w,h = zone['size']
                    forbidden.append(RectObstacle((x-w/2,y-h/2,x+w/2,y+h/2)))
            networks = {}
            for spec in data['pedestrian_journeys']:
                bounds = tuple(spec['walk_bounds'])
                if bounds not in networks:
                    landmarks = [point for item in data['pedestrian_journeys']
                                 if tuple(item['walk_bounds'])==bounds
                                 for point in (item['source'],item['destination'])]
                    networks[bounds] = WalkingNetwork(bounds,road_map,forbidden,landmarks,
                                                      spec.get('walk_areas',()))
                self.pedestrians.append(Commuter(spec,sheets[spec.get('variant',0)%2],networks[bounds]))
            self.commuters = CityCommuters(road_map,self.pedestrians)

    @property
    def actors(self):
        walkers = self.scramble.people if self.scramble is not None else ()
        return (*self.vehicles,*(p for p in self.pedestrians if p.active),*walkers)

    @property
    def obstacles(self):
        return tuple(circle for vehicle in self.actors for circle in vehicle.circles())

    @property
    def meteor_obstacles(self):
        # 운석 생성/착지 때 현재 위치만 조회한다. 정적 내비게이션 캐시에 넣지 않는다.
        return tuple(RectObstacle(vehicle.bounds(), vehicle.obstacle_id) for vehicle in self.actors)

    def _obstacle_gap(self, vehicle, lookahead, obstacles, player_start, player_end, player_radius):
        nearby = []
        x, y, _ = vehicle.pose
        for obstacle in obstacles:
            if isinstance(obstacle, CircleObstacle):
                if hypot(obstacle.x-x, obstacle.y-y) > lookahead + vehicle.length + obstacle.radius:
                    continue
            else:
                if not circle_touches_bounds(x,y,lookahead+vehicle.length,obstacle.bounds):
                    continue
            nearby.append(obstacle)
        player_distance = hypot(player_start[0]-x, player_start[1]-y)
        player_travel = hypot(player_end[0]-player_start[0], player_end[1]-player_start[1])
        player_near = player_distance <= lookahead + vehicle.length + player_radius + player_travel + GAP
        if not nearby and not player_near:
            return lookahead, '주행'
        samples = max(1, ceil(lookahead / 5))
        for index in range(samples+1):
            advance = lookahead * index / samples
            _, _, heading = vehicle.route.pose(vehicle.distance + advance)
            right_x, right_y = sin(heading), -cos(heading)
            for circle in vehicle.circles(vehicle.distance + advance):
                for obstacle in nearby:
                    if isinstance(obstacle, CircleObstacle):
                        dx, dy = circle.x-obstacle.x, circle.y-obstacle.y
                        radii = circle.radius + obstacle.radius
                        blocked = (abs(dx*right_x + dy*right_y) <= radii + 2
                                   and hypot(dx, dy) <= radii + GAP)
                    else:
                        blocked = circle_touches_bounds(circle.x,circle.y,circle.radius+GAP,obstacle.bounds)
                    if blocked:
                        return max(0.0, advance - 5), '장애물 대기'
                # 플레이어가 이번 분할 프레임에 이동할 선분 전체를 본다.
                if player_near and (hypot(circle.x-player_start[0],circle.y-player_start[1]) <= circle.radius+player_radius+GAP
                    or _sweep_round(*player_start, player_end[0]-player_start[0],
                                    player_end[1]-player_start[1], circle.x,circle.y,
                                    circle.radius+player_radius+GAP) is not None):
                    return max(0.0, advance - 5), '플레이어 대기'
        return lookahead, '주행'

    @staticmethod
    def _junction_position(vehicle, spans):
        ahead = vehicle.route.length
        for start,length in spans.get(vehicle.obstacle_id,()):
            if (vehicle.distance-start)%vehicle.route.length <= length:
                return True,0.0
            ahead = min(ahead,(start-vehicle.distance)%vehicle.route.length)
        return False,ahead

    def _reserve_junctions(self):
        limits = {}
        for index,spans in enumerate(self.junctions):
            requests = []
            for vehicle in self.vehicles:
                inside,ahead = self._junction_position(vehicle,spans)
                horizon = vehicle.speed**2/(2*BRAKING)+vehicle.length+60
                key = (index,vehicle.obstacle_id)
                # 빨간 신호 앞의 차가 빈 교차로를 선점하지 않도록 한다.
                red = any(signal.state=='red' and
                          (stop-vehicle.distance)%vehicle.route.length
                          < ahead+vehicle.length+self.road_map.geometry.road_width
                          for signal,stop in self.signal_stops[vehicle.obstacle_id])
                if inside or (ahead<horizon and not red and vehicle.dwell_remaining<=0):
                    since = self.junction_requests.setdefault(key,self.clock)
                    requests.append((not inside,since,vehicle.obstacle_id,ahead))
                else:
                    self.junction_requests.pop(key,None)
            owner = self.junction_owners.get(index)
            if not any(r[2]==owner for r in requests):
                owner = min(requests,key=lambda r:(r[0],r[3],r[1],r[2]))[2] if requests else None
            # 이미 진입한 차는 차체가 완전히 빠져나갈 때까지 우선권을 유지한다.
            self.junction_owners[index] = owner
            for vehicle in self.vehicles:
                inside,ahead = self._junction_position(vehicle,spans)
                if vehicle.obstacle_id!=owner and not inside:
                    limits[vehicle.obstacle_id] = min(limits.get(vehicle.obstacle_id,float('inf')),
                                                      max(0.0,ahead-1.0))
        return limits

    def advance(self, dt, static, meteors, player_start, player_end, player_radius):
        if dt <= 0:
            return
        self.motion_dt = dt
        self.clock += dt
        if self.scramble is not None:
            self.scramble.advance(dt,player_end,player_radius,static)
        junction_limits = self._reserve_junctions()
        self.previous_circles = {v.obstacle_id:v.circles() for v in self.actors}
        # 같은 분할 프레임의 원형 충돌체를 한 번 만들고 공간별로 공유한다.
        buckets = {}
        cell_size = 256
        for circles in self.previous_circles.values():
            for circle in circles:
                key = (floor(circle.x/cell_size), floor(circle.y/cell_size))
                buckets.setdefault(key, []).append(circle)
        hazards = tuple(item if isinstance(item, CircleObstacle) else
                        CircleObstacle(item.x,item.y,item.radius,-item.creation_id)
                        for item in meteors)
        plans = []
        for vehicle in self.vehicles:
            if vehicle.dwell_remaining>0:
                vehicle.dwell_remaining=max(0.0,vehicle.dwell_remaining-dt)
                plans.append((vehicle,vehicle.distance,0.0,'정류장 대기'))
                continue
            # 검사 원들이 차체 앞끝까지 이미 포함한다. 중심 이동 거리에
            # 차체 전체 길이를 다시 더하지 않고 제동 거리와 반응 여유를 사용한다.
            lookahead = vehicle.speed**2 / (2*BRAKING) + vehicle.max_speed*.4 + GAP
            x, y, _ = vehicle.pose
            reach = lookahead + vehicle.length + 64
            others = [c
                      for bx in range(floor((x-reach)/cell_size), floor((x+reach)/cell_size)+1)
                      for by in range(floor((y-reach)/cell_size), floor((y+reach)/cell_size)+1)
                      for c in buckets.get((bx, by), ())
                      if c.obstacle_id != vehicle.obstacle_id]
            gap, reason = self._obstacle_gap(vehicle,lookahead,(*static,*hazards,*others),
                                              player_start,player_end,player_radius)
            if junction_limits.get(vehicle.obstacle_id,float('inf')) <= gap:
                gap,reason = junction_limits[vehicle.obstacle_id],'교차로 진입 대기'
            for signal, stop in self.signal_stops[vehicle.obstacle_id]:
                ahead = (stop-vehicle.distance) % vehicle.route.length
                if ahead > vehicle.route.length-4:
                    ahead = 0.0  # 정지 여유를 지났어도 앞부분이 실제 선을 넘기 전이면 대기한다.
                if signal.state == 'red' and ahead <= gap:
                    gap, reason = ahead, '신호 대기'
            for index,(stop,duration) in enumerate(vehicle.stops):
                passed=(vehicle.distance-stop)%vehicle.route.length
                if vehicle.length+20 < passed < vehicle.route.length/2:
                    vehicle.served_stops.discard(index)
                if index in vehicle.served_stops:
                    continue
                ahead=(stop-vehicle.distance)%vehicle.route.length
                if ahead<=gap:
                    gap,reason=ahead,f'정류장:{index}'
            # 제동 거리로 속도 상한을 정하고 이동량도 남은 거리로 제한한다.
            limit = min(vehicle.route.speed_ceiling(vehicle.distance, vehicle.max_speed),
                        (2*BRAKING*max(0.0,gap))**.5)
            if limit < vehicle.speed:
                speed = max(limit, vehicle.speed-BRAKING*dt)
            else:
                speed = min(limit, vehicle.speed+ACCELERATION*dt)
            advance = min(gap, (vehicle.speed+speed)*.5*dt)
            if advance >= gap and reason != '주행':
                speed = 0.0
                if vehicle.kind == 'bus' and reason.startswith('정류장:'):
                    index=int(reason.split(':')[1])
                    vehicle.served_stops.add(index)
                    vehicle.dwell_remaining=vehicle.stops[index][1]
            proposed = vehicle.distance + advance
            if not all(self.road_map.is_circle_on_road(c.x,c.y,c.radius) for c in vehicle.circles(proposed)):
                proposed, speed, reason = vehicle.distance, 0.0, '도로 경계 대기'
            if reason.startswith('정류장:'):
                reason = '정류장 접근' if vehicle.dwell_remaining<=0 else '정류장 대기'
            plans.append((vehicle, proposed, speed, reason))
        # 순차 갱신으로 앞 차량의 새 위치를 유리하게 보지 않도록 같은 스냅샷에서 결정한다.
        for vehicle, proposed, speed, reason in plans:
            ox, oy, _ = vehicle.pose
            vehicle.distance = proposed % vehicle.route.length
            x, y, _ = vehicle.pose
            vehicle.velocity = ((x-ox)/dt,(y-oy)/dt)
            vehicle.speed, vehicle.state = speed, reason
        if self.commuters is not None:
            self.commuters.advance(dt,self.vehicles,static,hazards,player_start,player_end,player_radius)

    def clip_player_motion(self, start, end, radius):
        """상대 이동 선분의 최초 접촉으로 플레이어 목표를 자른다."""
        fraction, hits, impacts = 1.0, set(), {}
        for vehicle in self.actors:
            old = self.previous_circles.get(vehicle.obstacle_id, vehicle.circles())
            for a,b in zip(old,vehicle.circles()):
                dx,dy = end[0]-start[0]-(b.x-a.x), end[1]-start[1]-(b.y-a.y)
                hit = _sweep_round(*start,dx,dy,a.x,a.y,radius+a.radius)
                if hit is None:
                    continue
                time = hit[0]
                if time < fraction-1e-8:
                    fraction, hits = time, {vehicle.obstacle_id}
                elif abs(time-fraction) <= 1e-8:
                    hits.add(vehicle.obstacle_id)
                impacts[vehicle.obstacle_id] = hypot(dx,dy)/max(self.motion_dt,1e-8)
        fraction = max(0.0, fraction-1e-6) if hits else fraction
        return (start[0]+(end[0]-start[0])*fraction,
                start[1]+(end[1]-start[1])*fraction, hits,
                max((impacts[key] for key in hits),default=0.0))

    def update(self):
        pass  # 분할 시뮬레이션의 명시적인 advance에서만 이동한다.

    def draw(self):
        camera = self.camera
        for signal in self.signals:
            # 실제 정지선을 짧은 흰 선으로 표시한다.
            fx,fy = signal.forward_x,signal.forward_y
            rx,ry = fy,-fx
            x = signal.center[0]-fx*signal.entry_distance+rx*signal.road_width/4
            y = signal.center[1]-fy*signal.entry_distance+ry*signal.road_width/4
            span = signal.road_width/4 - 3
            a = camera.world_to_screen(x-rx*span,y-ry*span)
            b = camera.world_to_screen(x+rx*span,y+ry*span)
            if (camera.viewport_left <= a[0] <= camera.viewport_left+camera.viewport_width
                    and camera.viewport_bottom <= a[1] <= camera.viewport_bottom+camera.viewport_height):
                draw_line(round(a[0]),round(a[1]),round(b[0]),round(b[1]),224,217,196)
        for vehicle in self.vehicles:
            x,y,angle = vehicle.pose
            sx,sy = camera.world_to_screen(x,y)
            margin = vehicle.length/2+2
            if (sx+margin < camera.viewport_left or sx-margin > camera.viewport_left+camera.viewport_width
                    or sy+margin < camera.viewport_bottom or sy-margin > camera.viewport_bottom+camera.viewport_height):
                continue
            spec = vehicle.sprite_spec
            lift = 0
            if vehicle.kind == 'car':
                lift = 2
                self._draw_vehicle_side(vehicle, sx, sy, angle, lift)
            vehicle.image.clip_composite_draw(*spec['clip'],angle-pi/2,'',round(sx),round(sy + lift),
                                               vehicle.width,vehicle.length)
        for person in sorted(self.pedestrians,key=lambda p:-p.y):
            person.draw(camera)
        if self.scramble is not None:
            self.scramble.draw(camera)

    @staticmethod
    def _draw_vehicle_side(vehicle, x, y, angle, lift):
        # 화면 아래를 향하는 차체 면만 보인다. 회전할수록 옆창의 투영 폭도 줄어든다.
        dx, dy = cos(angle), sin(angle)
        side = 1 if dx >= 0 else -1
        cx = x + side * dy * vehicle.width * 0.46
        cy = y - side * dx * vehicle.width * 0.46
        half = vehicle.length * 0.44
        depth = round(lift * abs(dx))
        for row in range(depth + 1):
            draw_line(round(cx - dx * half), round(cy - dy * half + lift - row),
                      round(cx + dx * half), round(cy + dy * half + lift - row), 54, 64, 68)

    def close(self):
        self.scramble = None
        self.commuters = None
        self.vehicles.clear()
        self.pedestrians.clear()
        self.signal_stops.clear()
        self.previous_circles.clear()
        self.signals.clear()
        self.images.clear()
