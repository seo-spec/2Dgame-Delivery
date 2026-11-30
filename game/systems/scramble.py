"""중앙 스크램블의 제한된 보행자와 신호 주기."""
from math import hypot
from game.world.npc_art import load_npc_sheet
from game.systems.static_collision import CircleObstacle, circle_touches_bounds
from pico2d import draw_line

class Scramble:
    def __init__(self, traffic):
        self.traffic = traffic
        self.elapsed = 0.0
        self.started = False
        self.people = []
        self.images = [load_npc_sheet('commuter', i) for i in range(2)]
        self.park_people = [
            Walker((x, 1780), (x, 2380), self.images[i%2])
            for i,x in enumerate((1800,1840,1880,1920,2240,2280,2320,2360))]

    def advance(self, dt, player, radius, obstacles):
        self.elapsed += dt
        for person in self.park_people:
            if not person.active:
                person.end, person.origin = person.origin, person.end
                person.active = True
            person.advance(dt,player,radius,obstacles)
        phase = self.elapsed % 56
        occupied = any(2440 < v.pose[0] < 2960 and 2440 < v.pose[1] < 2960
                       for v in self.traffic.vehicles)
        if phase < 16:
            self.started = False
        if 24 <= phase < 26 and not self.started and not occupied:
            self.started = True
            ports = [(2468,2468),(2932,2468),(2932,2932),(2468,2932)]
            for i in range(12):
                a = ports[i%4]
                b = ports[(i%4 + (2 if i<8 else 1))%4]
                shift = (i//4-1)*24
                self.people.append(Walker((a[0]+shift,a[1]),(b[0]+shift,b[1]),self.images[i%2]))
        for p in self.people:
            p.advance(dt,player,radius,obstacles)
        self.people = [p for p in self.people if p.active]
        for signal in self.traffic.scramble_signals:
            signal.scramble_hold = bool(self.people)
            signal.elapsed = self.elapsed
            signal.state = signal.state_at(self.elapsed)

    def draw(self, camera):
        for p in (*self.people, *self.park_people):
            p.draw(camera)

class Walker:
    def __init__(self, start, end, image):
        self.x,self.y = start
        self.end = end
        self.origin = start
        self.image = image
        self.active = True
        self.time = 0.0
        self.obstacle_id = CircleObstacle(0,0,9).obstacle_id

    def circles(self):
        return (CircleObstacle(self.x,self.y,9,self.obstacle_id),)

    def bounds(self):
        return self.x-9,self.y-9,self.x+9,self.y+9

    def advance(self, dt, player, radius, obstacles):
        dx,dy=self.end[0]-self.x,self.end[1]-self.y
        length=hypot(dx,dy)
        if length<1:
            self.active=False
            return
        step=min(length,45*dt)
        x,y=self.x+dx/length*step,self.y+dy/length*step
        if hypot(x-player[0],y-player[1])<radius+12:
            return
        if any(circle_touches_bounds(x,y,9,o.bounds) for o in obstacles if hasattr(o,'bounds')):
            return
        self.x,self.y=x,y
        self.time+=dt

    def draw(self, camera):
        x,y=camera.world_to_screen(self.x,self.y)
        if not (camera.viewport_left-32<x<camera.viewport_left+camera.viewport_width+32
                and camera.viewport_bottom-60<y<camera.viewport_bottom+camera.viewport_height):
            return
        dx,dy=self.end[0]-self.x,self.end[1]-self.y
        facing=(0 if dx>0 else 2) if abs(dx)>abs(dy) else (3 if dy>0 else 1)
        self.image.clip_draw(int(self.time*6)%4*64,(3-facing)*64,64,64,round(x),round(y+28),64,64)
