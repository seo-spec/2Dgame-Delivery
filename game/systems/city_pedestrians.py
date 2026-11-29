"""보도 안의 짧은 왕복 보행. 플레이어/장애물 앞에서는 기다린다."""
from math import atan2, hypot
from game.systems.static_collision import (CircleObstacle, is_circle_path_clear,
                                           _sweep_round)


class Pedestrian:
    def __init__(self, spec, image):
        self.a, self.b = spec['points']
        self.length = hypot(self.b[0]-self.a[0],self.b[1]-self.a[1])
        if self.length <= 0:
            raise ValueError('보행 경로가 비어 있습니다.')
        self.progress = self.length*2*spec.get('phase',0.0)
        self.speed = spec.get('speed',24.0)
        self.variant = spec.get('variant',0) % 2
        self.image = image
        self.obstacle_id = CircleObstacle(0,0,9).obstacle_id
        self.velocity = (0.0,0.0)
        self.walk_time = 0.0
        self.moving = False

    def position_at(self, progress):
        step = progress % (2*self.length)
        ratio = step/self.length if step <= self.length else 2-step/self.length
        angle = atan2(self.b[1]-self.a[1],self.b[0]-self.a[0])
        return (self.a[0]+(self.b[0]-self.a[0])*ratio,
                self.a[1]+(self.b[1]-self.a[1])*ratio,angle)

    @property
    def pose(self):
        return self.position_at(self.progress)

    def circles(self):
        x,y,_=self.pose
        return (CircleObstacle(x,y,9,self.obstacle_id),)

    def bounds(self):
        x,y,_=self.pose
        return x-9,y-9,x+9,y+9

    def advance(self, dt, road_map, obstacles, player_start, player_end, player_radius):
        x,y,_=self.pose
        nx,ny,_=self.position_at(self.progress+self.speed*dt)
        blocked = not is_circle_path_clear(x,y,nx,ny,10,obstacles,(road_map.width,road_map.height))
        blocked |= any(road_map.is_point_on_road(px,py) for px,py in
                       ((nx,ny),(nx-10,ny),(nx+10,ny),(nx,ny-10),(nx,ny+10)))
        blocked |= (hypot(nx-player_start[0],ny-player_start[1]) < player_radius+15
                    or _sweep_round(*player_start,player_end[0]-player_start[0],
                                    player_end[1]-player_start[1],nx,ny,player_radius+15) is not None)
        self.moving = not blocked
        if blocked:
            self.velocity=(0.0,0.0)
        else:
            self.progress=(self.progress+self.speed*dt)%(2*self.length)
            self.velocity=((nx-x)/dt,(ny-y)/dt)
            self.walk_time+=dt

    def draw(self, camera):
        x,y,_=self.pose
        sx,sy=camera.world_to_screen(x,y)
        if (sx+18 < camera.viewport_left or sx-18 > camera.viewport_left+camera.viewport_width
                or sy+46 < camera.viewport_bottom or sy > camera.viewport_bottom+camera.viewport_height):
            return
        frame=int(self.walk_time*6)%4 if self.moving else 1
        self.image.clip_draw(frame*64,(1-self.variant)*64,64,64,round(sx),round(sy+20),32,48)
