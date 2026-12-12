"""배송지와 지정 화물 연결 데이터 및 배송 완료 처리."""

from math import floor
from random import sample
from game.config.stages import STAGE_1


INITIAL_A_BASE_FEE, INITIAL_A_DEADLINE = STAGE_1.deliveries[0][2:]
INITIAL_B_BASE_FEE, INITIAL_B_DEADLINE = STAGE_1.deliveries[1][2:]
# (표시 이름, 지정 화물 ID, 기본비, 출발 기준 마감). 건물은 시작 시 별도 추첨한다.
INITIAL_DELIVERY_SETTINGS = STAGE_1.deliveries
SATISFIED_DEADLINE_RATIO = 0.7
SATISFIED_REWARD_MULTIPLIER = 1.2
NORMAL_REWARD_MULTIPLIER = 1.0
DISSATISFIED_REWARD_MULTIPLIER = 0.7


def sample_delivery_settings(stage_config=STAGE_1):
    """기존 다섯 마감시간을 섞어 A~E의 고정 마감 순서를 없앤다."""
    deliveries = stage_config.deliveries
    if not stage_config.shuffle_deadlines:
        return deliveries
    deadlines = sample([deadline for _, _, _, deadline in deliveries], len(deliveries))
    return tuple((label, cargo_id, base_fee, deadline)
                 for (label, cargo_id, base_fee, _), deadline
                 in zip(deliveries, deadlines))


def select_delivery_buildings(buildings, count):
    candidates = [building for building in buildings
                  if building.get('id') != 'delivery_depot'
                  and building.get('id') and building.get('delivery_zone')]
    if len(candidates) < count:
        raise ValueError(f'배송 후보 건물이 부족합니다: 필요 {count}, 후보 {len(candidates)}')
    required = [b for b in candidates if b.get('required_delivery')]
    if len(required) > count:
        raise ValueError('필수 배송 후보가 전체 배송 수보다 많습니다.')
    if required:
        return required + sample([b for b in candidates if not b.get('required_delivery')], count-len(required))
    return sample(candidates, count)


def select_delivery_target(delivery_houses, cargo_list, player_x, player_y):
    """구역 안의 미배송 집 중 거리·건물 ID 순으로 한 곳만 선택한다."""
    available_cargo_ids = {cargo.cargo_id for cargo in cargo_list if not cargo.delivered}
    candidates = (
        house for house in delivery_houses
        if house.can_deliver(player_x, player_y) and house.cargo_id in available_cargo_ids
    )
    return min(candidates, key=lambda house: (
        (house.x - player_x) ** 2 + (house.y - player_y) ** 2, house.house_id,
    ), default=None)


class DeliveryHouse:
    def __init__(self, house_id, x, y, cargo_id, zone_offset, zone_size,
                 base_fee, deadline, label=None):
        self.house_id = house_id
        self.label = label if label is not None else house_id
        self.x = x
        self.y = y
        self.cargo_id = cargo_id
        self.delivered = False
        self.base_fee = base_fee
        self.deadline = deadline
        self.accepted_at = 0.0
        self.pickup = None
        self.reward = None  # 미정산과 0원 배송을 구분한다.
        self.delivered_mood = None
        # 건물 중심 기준 월드 단위 오프셋과 크기. 충돌 영역과는 별도다.
        self.zone_offset = tuple(zone_offset) if zone_offset is not None else None
        self.zone_size = tuple(zone_size) if zone_size is not None else None

    def offer_at(self, x, y):
        if self.pickup is None or self.accepted_at is not None:
            return False
        left, bottom, right, top = self.pickup
        return left <= x <= right and bottom <= y <= top

    def accept(self, elapsed):
        if self.accepted_at is not None:
            return False
        self.accepted_at = elapsed
        return True

    def priority(self, elapsed):
        if self.delivered:
            return (3, 0)
        if self.accepted_at is None:
            return (2, 0)
        due = self.accepted_at + self.deadline
        return (int(due < elapsed), due)

    def perfect_possible(self, cargo, elapsed):
        return cargo.current_durability >= cargo.max_durability and self.get_customer_mood(elapsed) == '만족'

    def mood_fee(self, mood):
        multiplier = {'만족': SATISFIED_REWARD_MULTIPLIER, '보통': NORMAL_REWARD_MULTIPLIER,
                      '불만': DISSATISFIED_REWARD_MULTIPLIER}[mood]
        return self.base_fee * multiplier

    def expected_reward(self, cargo, elapsed):
        return floor(self.mood_fee(self.get_customer_mood(elapsed)) * cargo.current_durability / cargo.max_durability)

    def get_customer_mood(self, elapsed_time):
        elapsed_time -= self.accepted_at
        if elapsed_time <= self.deadline * SATISFIED_DEADLINE_RATIO:
            return '만족'
        if elapsed_time <= self.deadline:
            return '보통'
        return '불만'

    def get_zone_bounds(self):
        if self.zone_offset is None or self.zone_size is None:
            return None
        offset_x, offset_y = self.zone_offset
        width, height = self.zone_size
        center_x, center_y = self.x + offset_x, self.y + offset_y
        return (center_x - width / 2, center_y - height / 2,
                center_x + width / 2, center_y + height / 2)

    def contains_position(self, player_x, player_y):
        bounds = self.get_zone_bounds()
        if bounds is None:
            return False
        left, bottom, right, top = bounds
        return left <= player_x <= right and bottom <= player_y <= top

    def can_deliver(self, player_x, player_y):
        return (not self.delivered
                and self.contains_position(player_x, player_y))

    def try_deliver(self, player_x, player_y, cargo_list, elapsed_time):
        if not self.can_deliver(player_x, player_y):
            return False
        cargo = next((cargo for cargo in cargo_list
                      if cargo.cargo_id == self.cargo_id and not cargo.delivered), None)
        if cargo is None:
            return False
        mood = self.get_customer_mood(elapsed_time)
        reward = self.expected_reward(cargo, elapsed_time)
        self.reward = reward
        self.combo_bonus = 0
        self.undamaged_fee = floor(self.mood_fee(mood))
        self.delivered_mood = mood
        # 파손 여부와 무관하게 지정 화물과 배송지를 함께 완료한다. 화물은 보관한다.
        cargo.delivered = True
        self.delivered = True
        return True
