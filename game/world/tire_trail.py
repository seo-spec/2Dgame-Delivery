"""Short-lived rear tire marks and smoke in world coordinates."""

from collections import deque
from math import atan2, cos, hypot, sin


class TireTrail:
    def __init__(self, bike):
        from game.world.depot_ambience import soft_image

        self.mark = soft_image((34, 31, 33))
        self.smoke = soft_image((213, 211, 203), lobed=True)
        self.camera = bike.camera
        self.lifetime = {'red': 2.0, 'standard': 2.5, 'blue': 3.0}[bike.motorcycle_id]
        self.marks = deque()
        self.puffs = deque()
        self.anchor = None
        self.time = 0.0
        self.next_puff = 0.0

    def advance(self, bike, dt, previous_speed, distance):
        self.time += dt
        while self.marks and self.time - self.marks[0][0] >= self.lifetime:
            self.marks.popleft()
        while self.puffs and self.time - self.puffs[0][0] >= 0.48:
            self.puffs.popleft()

        fx, fy = cos(bike.angle), sin(bike.angle)
        x, y = bike.x - 28 * fx, bike.y - 28 * fy
        braking = previous_speed - bike.speed > 150 * dt
        sliding = distance > 0.01 and bike.speed > 95 and (bike.turn_input or braking)
        if sliding:
            if self.anchor is None:
                self.anchor = (x, y)
            dx, dy = x - self.anchor[0], y - self.anchor[1]
            length = hypot(dx, dy)
            if length >= 5:
                self.marks.append((self.time, x - dx / 2, y - dy / 2, atan2(dy, dx), length))
                self.anchor = (x, y)
        else:
            self.anchor = None

        starting = previous_speed < 12 <= bike.speed and distance > 0.01
        if (sliding or starting) and self.time >= self.next_puff:
            self.next_puff = self.time + 0.15
            for spread in (-9, 9):
                sideways = spread - 24 * bike.turn_input
                self.puffs.append((self.time, x, y, -30 * fx - sideways * fy,
                                   -30 * fy + sideways * fx))

    def draw(self):
        for born, x, y, angle, length in self.marks:
            self.mark.opacify(0.65 * (1 - (self.time - born) / self.lifetime))
            sx, sy = self.camera.world_to_screen(x, y)
            self.mark.composite_draw(angle, '', sx, sy, length + 5, 6)
        for born, x, y, vx, vy in self.puffs:
            age = self.time - born
            self.smoke.opacify(0.6 * (1 - age / 0.48))
            size = 8 + 24 * age
            sx, sy = self.camera.world_to_screen(x + vx * age, y + vy * age)
            self.smoke.draw(sx, sy, size, size)
