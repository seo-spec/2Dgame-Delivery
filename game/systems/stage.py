"""배송 단계의 진행 상태와 시간·목표 판정."""

from enum import Enum
from math import floor, hypot

from game.systems.delivery import SATISFIED_REWARD_MULTIPLIER
from game.config.settings import STAGE_1_TARGET_REVENUE, STAGE_1_TIME_LIMIT


class StageState(Enum):
    WAITING = '수령 대기'
    DELIVERING = '배송 중'
    RETURNING = '복귀 중'
    CLEAR = '클리어'
    FAILED = '실패'


def combo_bonus(count):
    return min(200, max(0, count - 1) * 50)


def settlement(houses, fines):
    base = satisfaction = delay = damage = bonuses = 0
    for house in houses:
        if not house.delivered:
            continue
        base += house.base_fee
        difference = house.undamaged_fee - house.base_fee
        satisfaction += max(0, difference)
        delay += min(0, difference)
        damage += house.reward - house.combo_bonus - house.undamaged_fee
        bonuses += house.combo_bonus
    return [('기본 배송비', base), ('고객 만족 보너스', satisfaction),
            ('콤보 보너스', bonuses), ('배송 지연', delay),
            ('화물 손상', damage), ('신호 위반', -fines)]


def navigation_target(houses, x, y, depot=None, elapsed=0):
    """마감이 빠른 주문을 우선하고, 같은 마감이면 가까운 구역을 선택한다."""
    def waypoint(label, bounds):
        left, bottom, right, top = bounds
        dx, dy = (left + right) / 2 - x, (bottom + top) / 2 - y
        return label, dx, dy, hypot(dx, dy)

    if depot is not None:
        return waypoint('배달소', depot)
    choices = []
    for house in houses:
        if house.delivered:
            continue
        pending = house.accepted_at is None
        bounds = house.pickup if pending else house.get_zone_bounds()
        if bounds:
            point = waypoint('+' + house.label[0] if pending else house.label, bounds)
            choices.append((house.priority(elapsed), point))
    if choices:
        return min(choices, key=lambda item: (item[0], item[1][3]))[1]


class GameController:
    def __init__(self, time_limit=STAGE_1_TIME_LIMIT, target_revenue=STAGE_1_TARGET_REVENUE,
                 stage_config=None):
        self.stage_config = stage_config
        self.time_limit = stage_config.time_limit if stage_config is not None else time_limit
        self.target_revenue = stage_config.target_revenue if stage_config is not None else target_revenue
        self.state = StageState.WAITING
        self.elapsed_time = 0.0
        self.return_elapsed = 0.0
        self.failure_reason = ''
        self.remaining_max_revenue = 0
        self.combo = self.best_combo = self.perfect_count = self.accidents = 0
        self.navigation = None
        self.scored_count = 0
        self.meteor_damage = False
        self.new_achievements = []

    def register_impact(self):
        if self.state in (StageState.DELIVERING, StageState.RETURNING):
            self.accidents += 1
            self.combo = 0

    def score_delivery(self, house, cargo):
        perfect = house.delivered_mood == '만족' and cargo.current_durability >= cargo.max_durability
        self.combo = self.combo + 1 if perfect else 0
        self.best_combo = max(self.best_combo, self.combo)
        self.perfect_count += int(perfect)
        self.scored_count += 1
        bonus = house.combo_bonus = combo_bonus(self.combo)
        house.reward += bonus
        return bonus

    def grade(self, revenue):
        if self.state != StageState.CLEAR:
            return None
        if (revenue * 10 >= self.target_revenue * 12 and not self.accidents
                and self.perfect_count * 2 >= max(1, self.scored_count)):
            return 'S'
        if revenue * 10 >= self.target_revenue * 11 and self.accidents <= 1 and self.perfect_count:
            return 'A'
        return 'B' if not self.accidents else 'C'

    def start_delivery(self):
        if self.state != StageState.WAITING:
            return False
        self.elapsed_time = 0.0
        self.state = StageState.DELIVERING
        return True

    def advance_time(self, dt):
        if self.state == StageState.DELIVERING:
            self.elapsed_time += dt
        elif self.state == StageState.RETURNING:
            self.return_elapsed += dt

    def can_deliver(self):
        return (self.state == StageState.DELIVERING
                and self.elapsed_time <= self.time_limit)

    def evaluate(self, delivery_houses, total_revenue, cargo_list):
        if self.state != StageState.DELIVERING:
            return
        all_delivered = bool(delivery_houses) and all(house.delivered for house in delivery_houses if house.accepted_at is not None)
        # 마지막 배송의 정산까지 반영한 후 성공을 먼저 판단한다. 경계 시각도 포함한다.
        if all_delivered and total_revenue >= self.target_revenue and self.can_deliver():
            self.state = StageState.RETURNING
            return
        cargo_by_id = {cargo.cargo_id: cargo for cargo in cargo_list}
        self.remaining_max_revenue = 0
        possible_perfects = 0
        for house in delivery_houses:
            if house.accepted_at is None:
                self.remaining_max_revenue += floor(house.base_fee * SATISFIED_REWARD_MULTIPLIER)
                possible_perfects += 1
                continue
            cargo = cargo_by_id.get(house.cargo_id)
            if house.delivered or cargo is None or cargo.delivered or cargo.current_durability <= 0.0:
                continue
            self.remaining_max_revenue += house.expected_reward(cargo, self.elapsed_time)
            if house.perfect_possible(cargo, self.elapsed_time):
                possible_perfects += 1
        # 콤보로 목표에 도달할 수 있는 판을 미리 실패 처리하지 않는다.
        self.remaining_max_revenue += sum(
            combo_bonus(self.combo + i + 1) for i in range(possible_perfects))
        if total_revenue + self.remaining_max_revenue < self.target_revenue:
            self.failure_reason = '배송 수익·화물 손상·벌금으로 목표 달성 불가'
            self.state = StageState.FAILED
        elif self.elapsed_time > self.time_limit:
            self.failure_reason = '배송 시간 초과'
            self.state = StageState.FAILED

    def check_return(self, player_x, player_y, return_bounds):
        if self.state != StageState.RETURNING:
            return False
        left, bottom, right, top = return_bounds
        if left <= player_x <= right and bottom <= player_y <= top:
            self.state = StageState.CLEAR
            return True
        return False
