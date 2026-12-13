"""Dusk lighting and paved frontages for the two urban stages."""
from math import cos, sin
from pathlib import Path

from pico2d import load_image
from game.world.depot_ambience import soft_image

ART = Path(__file__).resolve().parents[2] / 'assets/images/city_evening'


class CityEvening:
    def __init__(self, camera, config):
        self.camera = camera
        self.tint = load_image(str(ART / 'dusk.png'))
        self.pavers = load_image(str(ART / 'pavers.png'))
        self.shadow = soft_image((9, 13, 19))
        self.shadow.opacify(.64)
        self.light = soft_image((255, 210, 120))
        self.frontages = []
        self.windows = []
        for item in config['buildings']:
            x, y = item['position']
            w, h = item['size']
            station = 'station_v2' in item.get('resource', '')
            base = y - h * (.46 if station else .39)
            self.frontages.append((x, base, w + 16, 68 if station else 48, True))
            if item['asset'] != 'delivery_depot':
                for side in (-1, 1):
                    self.windows.append((x + side * w * .22, y - h * .16, w * .18))
        for prop in config.get('props', []):
            if prop['asset'] == 'bench':
                x, y = prop['position']
                if prop['id'].startswith('s3_plaza_'):
                    self.frontages.append((x-8, y-8, 156, 58, False))
                else:
                    self.frontages.append((x, y-8, prop['size'][0]+36, 54, False))
        self.lamps = config.get('street_lamps', [])

    def visible(self, x, y, w, h):
        c = self.camera
        return (c.viewport_left-w/2 < x < c.viewport_left+c.viewport_width+w/2 and
                c.viewport_bottom-h/2 < y < c.viewport_bottom+c.viewport_height+h/2)

    def draw_ground(self):
        for x, base, w, h, building in self.frontages:
            sx, sy = self.camera.world_to_screen(x, base)
            if self.visible(sx, sy, w, h):
                self.pavers.clip_draw(0, 0, int(w), h, round(sx), round(sy))
                if building:
                    self.shadow.draw(sx + 4, sy + 7, w, h * .9)

    def glow(self, x, y, width, height):
        sx, sy = self.camera.world_to_screen(x, y)
        if self.visible(sx, sy, width, height):
            self.light.draw(sx, sy, width, height)

    def draw_lights(self, bike, traffic, elapsed=0):
        c = self.camera
        self.tint.draw(c.viewport_left + c.viewport_width/2, c.viewport_bottom + c.viewport_height/2,
                       c.viewport_width, c.viewport_height)
        for x, y, width in self.windows:
            if self.visible(*c.world_to_screen(x, y), width, 24):
                self.light.opacify(.54 + .16 * sin(elapsed * .65 + x + y))
                self.glow(x, y, width, 24)
                self.glow(x, y, width * .55, 11)
        self.light.opacify(.32)
        for x, y in self.lamps:
            self.glow(x+8, y+60, 105, 90)
            self.glow(x+8, y, 110, 46)
        self.light.opacify(.85)
        for x, y in self.lamps:
            self.glow(x+8, y+60, 38, 30)
            self.glow(x+8, y+60, 14, 10)
        for vehicle in traffic.vehicles:
            x, y, angle = vehicle.pose
            fx, fy = cos(angle), sin(angle)
            for side in (-.32, .32):
                self.glow(x+fx*vehicle.length*.48-fy*vehicle.width*side,
                          y+fy*vehicle.length*.48+fx*vehicle.width*side, 13, 13)
        self.glow(bike.x+cos(bike.angle)*30, bike.y+sin(bike.angle)*30, 20, 20)
