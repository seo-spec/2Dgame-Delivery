"""자동 운석 묶음·착지·차단과 F1 수동 편집을 함께 관리한다."""

from math import hypot

from pico2d import draw_rectangle

from game.systems.static_collision import CircleObstacle, RectObstacle
from game.systems.meteor_placement import interaction_bounds, placement_rejection
from game.systems.meteor_impact import find_push_out
from game.systems.meteor_waves import MeteorWaves
from game.systems.stage import StageState
from game.config import meteor as config
from game.config.meteor import MIN_RADIUS, MAX_RADIUS, sample_radius
from game.objects.meteor import Meteor
from game.world.effect_shapes import EffectLabels, EffectShapes


class MeteorSystem:
    def __init__(self, road_map):
        self.road_map = road_map
        self.obstacles = []
        self.meteors = []
        self.tool = 'crater'
        self.clock = 0.0
        self.stage_state = StageState.WAITING
        self.paused = False
        self.closed = False
        self.expires_at = {}
        self.grace_until = 0.0
        self.landed_on_player = False
        self.landing_contacts = set()
        self.protected_bounds = interaction_bounds(road_map.config)
        self.waves = MeteorWaves(road_map, self.protected_bounds)
        self.alert_serial = 0
        self.alert_started_at = None
        self.alert_count = 0
        self.building_footprints = []
        for index, building in enumerate(road_map.config['buildings']):
            x, y = building['position']
            width, height = building['size']
            self.building_footprints.append(RectObstacle(
                (x - width / 2, y - height / 2, x + width / 2, y + height / 2),
                -(index + 10)))
        self.message = f'반경 {MIN_RADIUS}~{MAX_RADIUS} 무작위 / F3으로 운석 도구 선택'

    def toggle_tool(self):
        self.tool = 'meteor' if self.tool == 'crater' else 'crater'
        self.message = ('운석 도구: 2초 예고 → 착지 피해·크레이터 → 3초 후 해제'
                        if self.tool == 'meteor' else '크레이터 도구: 즉시 생성 (수동 삭제까지 유지)')

    def create(self, x, y, motorcycle, buildings):
        if self.paused or self.closed or self.stage_state in (StageState.FAILED, StageState.CLEAR):
            return
        if self.tool == 'meteor' and any(item.wave_id is None for item in self.meteors):
            self.message = '수동 운석 확인 중입니다. 착지까지 기다리거나 우클릭으로 취소하세요.'
            return
        radius = sample_radius()
        existing = (*self.obstacles, *self.meteors)
        reason = placement_rejection(x, y, radius, self.road_map, motorcycle,
                                     self.protected_bounds, buildings, existing)
        if reason:
            self.message = f'생성 불가: {reason}'
        elif self.tool == 'meteor':
            meteor = Meteor(x, y, radius, started_at=self.clock)
            self.meteors.append(meteor)
            self.message = f'수동 운석 #{meteor.creation_id} / 반경 {radius} / 낙하 {meteor.fall_duration:.2f}초'
        else:
            obstacle = CircleObstacle(x, y, radius)
            self.obstacles.append(obstacle)
            self.message = f'크레이터 #{obstacle.obstacle_id} 생성 / 반경 {radius:g} / 총 {len(self.obstacles)}개'

    def remove_at(self, x, y):
        meteor = next((item for item in reversed(self.meteors)
                       if hypot(x - item.x, y - item.y) <= item.radius), None)
        if meteor is not None:
            self.meteors.remove(meteor)
            self.message = f'운석 #{meteor.creation_id} 취소'
            return set()
        obstacle = next((item for item in reversed(self.obstacles)
                         if hypot(x - item.x, y - item.y) <= item.radius), None)
        if obstacle is None:
            self.message = '삭제할 크레이터 안을 우클릭하세요.'
            return set()
        self.obstacles.remove(obstacle)
        self.expires_at.pop(obstacle.obstacle_id, None)
        self.message = f'크레이터 #{obstacle.obstacle_id} 삭제'
        return {obstacle.obstacle_id}

    def clear(self):
        removed = {item.obstacle_id for item in self.obstacles}
        self.obstacles.clear()
        self.meteors.clear()
        self.expires_at.clear()
        self.landing_contacts.clear()
        self.grace_until = 0.0
        self.message = '크레이터·운석 전체 삭제 (자동 발생 주기는 유지)'
        self.alert_started_at = None
        return removed

    def start_waves(self):
        if not self.paused and not self.closed and self.stage_state == StageState.DELIVERING:
            self.waves.start(self.clock)

    def stop_waves(self):
        self.waves.stop()

    def sync_stage(self, state):
        """상태를 한 곳에서 반영한다. 배송 진입 외에는 자동 주기를 시작하지 않는다."""
        if self.closed:
            return
        previous = self.stage_state
        self.stage_state = state
        if state == StageState.DELIVERING and previous == StageState.WAITING:
            self.start_waves()
        elif state != StageState.DELIVERING:
            self.stop_waves()

    def set_paused(self, value):
        self.paused = value

    def close(self):
        """재시작·모드 종료 시 모든 실제 객체와 예약·첫 안내 상태를 제거한다."""
        self.clear()
        self.waves.reset()
        self.building_footprints.clear()
        self.clock = 0.0
        self.alert_serial = 0
        self.alert_count = 0
        self.landed_on_player = False
        self.stage_state = StageState.WAITING
        self.paused = False
        self.closed = True

    def crater_remaining(self, obstacle_id):
        """자동 차단은 잔여 초, 수동 영구 차단은 None. 월드·미니맵이 공유한다."""
        end = self.expires_at.get(obstacle_id)
        return None if end is None else max(0.0, end - self.clock)

    def suppress_crater_contacts(self, new_contacts):
        if self.clock < self.grace_until:
            return new_contacts - {item.obstacle_id for item in self.obstacles}
        return new_contacts

    def update(self, dt, motorcycle, buildings, *, apply_damage):
        self.damaged_cargo = False
        if self.paused or self.closed or self.stage_state in (StageState.FAILED, StageState.CLEAR):
            return set()
        apply_damage = apply_damage and self.stage_state == StageState.DELIVERING
        dt = max(0.0, dt)
        target_clock = self.clock + dt
        self.landed_on_player = False
        self.landing_contacts.clear()
        expired = set()
        # 같은 프레임 안에서도 시각·ID 순서대로 확정/취소한다. 아직 처리하지 않은
        # 착지 예정 운석도 목록에 남겨 다른 운석의 밀어내기 위험 영역으로 사용한다.
        due = sorted((item for item in self.meteors if item.landing_time <= target_clock),
                     key=lambda item: (item.landing_time, item.creation_id))
        for meteor in due:
            self.clock = meteor.landing_time
            expired.update(self._expire_craters())
            self.meteors.remove(meteor)
            self._land(meteor, motorcycle, buildings, apply_damage, meteor.landing_time)
        self.clock = target_clock
        expired.update(self._expire_craters())
        active_ids = {item.obstacle_id for item in self.obstacles}
        self.landing_contacts.intersection_update(active_ids)
        for meteor in self.meteors:
            meteor.update_to(self.clock)
        return expired

    def spawn_due_wave(self, motorcycle, buildings, *, delivery_available):
        """프레임의 배송·성공/실패 판정 뒤 한 번만 호출한다. 시계는 진행하지 않는다."""
        if (self.paused or self.closed or self.stage_state != StageState.DELIVERING
                or not delivery_available):
            return
        new_meteors = self.waves.update(
            self.clock, motorcycle, buildings, (*self.obstacles, *self.meteors))
        self.meteors.extend(new_meteors)
        if new_meteors:
            # 생략된 0개 묶음은 첫 경보를 소비하지 않는다.
            self.alert_serial += 1
            self.alert_started_at = self.clock
            self.alert_count = len(new_meteors)
            self.message = f'자동 묶음 #{self.waves.wave_number}: {len(new_meteors)}개 동시 예고'

    def _expire_craters(self):
        expired = {key for key, end in self.expires_at.items() if end <= self.clock}
        if expired:
            self.obstacles[:] = [item for item in self.obstacles if item.obstacle_id not in expired]
            for key in expired:
                del self.expires_at[key]
            self.message = '운석 크레이터 해제: 다시 통행할 수 있습니다.'
        return expired

    def _land(self, meteor, motorcycle, buildings, apply_damage, landing_time):
        reason = placement_rejection(
            meteor.x, meteor.y, meteor.radius, self.road_map, motorcycle,
            self.protected_bounds, buildings, (*self.obstacles, *self.meteors), reject_player=False)
        impacted = hypot(motorcycle.x - meteor.x, motorcycle.y - meteor.y) <= meteor.radius + motorcycle.collision_radius
        target = None
        if reason is None and impacted:
            # 아직 착지하지 않은 다른 운석의 고정 지상 위험 원도 피한다.
            hazards = tuple(CircleObstacle(item.x, item.y, item.radius, -item.creation_id)
                            for item in self.meteors)
            target = find_push_out(
                meteor, motorcycle, (*buildings, *self.building_footprints, *self.obstacles), hazards,
                (self.road_map.width, self.road_map.height))
            if target is None:
                reason = '벽을 넘지 않는 안전한 밀어내기 위치가 없습니다.'
        if reason is not None:
            self.message = f'착지 취소 (피해 없음): {reason}'
            print(f'[운석 착지 취소] 운석={meteor.creation_id}, 묶음={meteor.wave_id}, '
                  f'착지 시각={landing_time:.3f}, 위치=({meteor.x:.1f}, {meteor.y:.1f}), 사유={reason}')
            return

        # 모든 안전 검사가 끝난 뒤에만 충돌체·속도·위치·화물을 변경한다.
        crater = CircleObstacle(meteor.x, meteor.y, meteor.radius)
        expires = landing_time + config.BLOCK_DURATION
        if expires > self.clock:
            self.obstacles.append(crater)
            self.expires_at[crater.obstacle_id] = expires
        if impacted:
            motorcycle.x, motorcycle.y = target
            motorcycle.speed = 0.0
            self.landed_on_player = True
            self.landing_contacts.add(crater.obstacle_id)
            self.grace_until = landing_time + config.CONTACT_GRACE_DURATION
            if apply_damage:
                for cargo in motorcycle.cargo_list:
                    before = cargo.current_durability
                    cargo.apply_meteor_damage()
                    if cargo.current_durability < before:
                        self.damaged_cargo = True
        self.message = ('운석 피격: 안전 위치 보정·정지 / 크레이터 3초 차단'
                        if impacted else '운석 착지: 크레이터 3초 차단')
        if expires <= self.clock:
            self.message += ' (프레임 경과로 이미 해제됨)'
        print(f'[운석 착지] 운석={meteor.creation_id}, 묶음={meteor.wave_id}, '
              f'착지 시각={landing_time:.3f}, 크레이터 ID={crater.obstacle_id}, 반경={meteor.radius}, '
              f'피격={impacted}, 화물피해={impacted and apply_damage}, 해제={expires:.3f}초')

    def draw(self, camera, font, debug_enabled, reserved=()):
        shapes = EffectShapes(camera)
        labels = EffectLabels(camera, font, reserved)
        for item in self.obstacles:
            sx, sy = camera.world_to_screen(item.x, item.y)
            if (sx+item.radius < camera.viewport_left
                    or sx-item.radius > camera.viewport_left+camera.viewport_width
                    or sy+item.radius+50 < camera.viewport_bottom
                    or sy-item.radius > camera.viewport_bottom+camera.viewport_height):
                continue
            shapes.disk(item.x, item.y, item.radius, (79, 57, 48))
            shapes.disk(item.x, item.y, item.radius * 0.73, (55, 43, 39))
            color = (255, 85, 60) if debug_enabled else (150, 106, 75)
            shapes.ring(item.x, item.y, item.radius, color)
            remaining = self.crater_remaining(item.obstacle_id)
            sign_y = item.y + item.radius + 20
            shapes.disk(item.x, sign_y, 12, (230, 65, 55))
            shapes.ring(item.x, sign_y, 12, (255, 205, 190))
            shapes.world_line(item.x - 7, sign_y, item.x + 7, sign_y, (255, 245, 235))
            shapes.world_line(item.x, sign_y - 12, item.x, item.y + item.radius, (220, 220, 215))
            if remaining is None:
                labels.add(item.x, sign_y + 18, '수동 차단', (225, 205, 180), (3, 0))
            else:
                labels.add(item.x, sign_y + 18, f'통행 불가 {remaining:.1f}초',
                           (255, 220, 170), (1, remaining))
            if debug_enabled:
                labels.add(item.x, item.y, f'#{item.obstacle_id} R{item.radius}', (255, 225, 180), (9, 0))
        for meteor in self.meteors:
            meteor.draw(camera, font, debug_enabled, labels)
        labels.draw()

    def draw_help(self, camera, font):
        left, bottom = camera.viewport_left, camera.viewport_bottom
        draw_rectangle(left + 12, bottom + 158, left + camera.viewport_width - 12,
                       bottom + 267, 25, 40, 57, filled=True)
        font.draw(left + 24, bottom + 246, self.waves.diagnostics(), (180, 230, 255))
        font.draw(left + 24, bottom + 220,
                  f'{self.waves.status(self.clock)} / 진행 {len(self.meteors)}개', (180, 230, 255))
        font.draw(left + 24, bottom + 192,
                  f'F3 도구: {"운석" if self.tool == "meteor" else "크레이터"} / 좌클릭 생성 / 우클릭 삭제 / F2 전체 삭제',
                  (255, 220, 140))
        font.draw(left + 24, bottom + 168,
                  self.message, (255, 220, 140))
