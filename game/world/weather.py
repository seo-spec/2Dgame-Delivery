"""스테이지별 날씨. 지면 효과와 공중 입자를 별도 레이어에 그린다."""
from math import pi, sin, tau
from random import Random

from game.core import game_framework
from game.world.depot_ambience import soft_image


class Weather:
    def __init__(self, road_map):
        self.camera = road_map.camera
        self.surface = road_map.road_surface
        self.elapsed = 0.0
        stage = road_map.stage_config.stage_id
        rng = Random(713 + stage)
        self.leaves = []
        self.drops = []
        self.covers = []
        if stage == 1:
            colors = [soft_image(rgb) for rgb in ((245, 156, 40), (182, 78, 24), (218, 189, 55))]
            self.leaves = [(rng.random(), rng.random(), rng.uniform(30, 64), rng.choice(colors))
                           for _ in range(22)]
            return

        self.water = soft_image((193, 228, 255))
        self.mist = soft_image((232, 241, 248), lobed=True)
        self.rim = soft_image((22, 29, 38))
        self.metal = soft_image((147, 157, 163))
        self.drops = [(rng.random(), rng.random(), rng.random(), rng.uniform(.65, 1.05))
                      for _ in range(92 if stage == 2 else 145)]
        tile = road_map.tile_size
        offset = road_map.geometry.road_width * .31
        for (i, j), mask in road_map.roads.items():
            # 직선 도로의 가장자리 쪽에만 배치한다.
            if mask in (5, 10) and (i + j) % 3 == 0:
                x = (i + .5) * tile + (offset if mask == 5 else 0)
                y = (j + .5) * tile + (offset if mask == 10 else 0)
                if self.surface.contains_circle(x, y, 15):
                    self.covers.append((x, y))

    def update(self):
        # game_world가 물리 서브스텝마다 호출한다.

        self.elapsed += game_framework.frame_time

    def draw(self):
        c = self.camera
        for wx, wy in self.covers:
            x, y = c.world_to_screen(wx, wy)
            if not (-40 < x < c.viewport_width + 40 and -70 < y < c.viewport_height + 10):
                continue
            self.rim.draw(x, y, 45, 27)
            self.metal.draw(x, y, 32, 18)
            for dx in (-6, 0, 6):
                self.rim.draw(x + dx, y, 5, 12)
            for n in range(5):
                age = (self.elapsed * .55 + n / 5 + wx * .01) % 1
                drift = age * (13 + 8 * sin(self.elapsed * 2 + age * 5))
                self.mist.opacify(.36 * sin(age * pi))
                self.mist.draw(x + drift, y + age * 54, 14 + age * 35, 16 + age * 24)

        if self.drops:
            self.water.opacify(.78)
            for x, y, age in self._rain():
                if age >= .8 and self.surface.contains_point(x + c.x, y + c.y):
                    u = (age - .8) * 5
                    self.water.draw(x, y, 5 + 18 * u, 3)
                    for side in (-1, 1):
                        self.water.draw(x + side * 9 * u, y + 21 * u * (1-u), 4, 4)

    def _rain(self):
        c = self.camera
        for a, b, phase, duration in self.drops:
            cycle = self.elapsed / duration + phase
            # 같은 빗줄기의 착지점은 물방울이 사라질 때까지 월드에 고정한다.
            x = (a * c.viewport_width + int(cycle) * 317 - c.x) % c.viewport_width
            y = (b * c.viewport_height + int(cycle) * 211 - c.y) % c.viewport_height
            yield x, y, cycle % 1

    def draw_air(self):
        c = self.camera
        t = self.elapsed
        for a, b, speed, leaf in self.leaves:
            angle = a * tau + t * speed * .046
            x = (a * c.viewport_width + speed*t + 24*sin(angle) - c.x) % c.viewport_width
            y = (b * c.viewport_height - speed*t*.65 + 14*sin(angle*2) - c.y) % c.viewport_height
            leaf.composite_draw(angle, '', x, y, 19, 5 + 7 * abs(sin(angle)))
        if self.drops:
            self.water.opacify(.54)
            for x, y, age in self._rain():
                if age < .8:
                    height = (.8 - age) * 550
                    self.water.composite_draw(.19, '', (x + height*.19) % c.viewport_width,
                                              (y + height) % c.viewport_height, 3, 24)
