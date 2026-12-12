"""우측 280px 안에 배송지별 상태를 보여 주는 도트풍 카드 패널."""

from math import ceil, floor

from pico2d import draw_rectangle

from game.config import settings
from game.systems.stage import StageState, combo_bonus
from game.ui.progress_hud import PANEL, EDGE, HIGHLIGHT, CREAM, MUTED, MINT, AMBER, RED


class DeliveryPanel:
    def __init__(self, label_font, value_font):
        self.label_font = label_font
        self.value_font = value_font

    @staticmethod
    def _box(left, bottom, right, top, color):
        draw_rectangle(round(left), round(bottom), round(right), round(top), *color, filled=True)

    def _card(self, left, bottom, right, top, color):
        self._box(left + 2, bottom, right - 2, top, color)
        self._box(left, bottom + 2, right, top - 2, color)
        self._box(left + 2, bottom + 2, right - 2, top - 2, PANEL)
        self._box(left + 4, top - 4, right - 4, top - 2, HIGHLIGHT)

    def draw(self, width, height, houses, cargo_by_id, controller):
        panel_x = settings.VIEWPORT_LEFT + width
        right_edge = panel_x + settings.DELIVERY_PANEL_WIDTH
        self._box(panel_x, 0, right_edge, height, (25, 39, 48))
        self._box(panel_x, 0, panel_x + 2, height, EDGE)
        left, right = panel_x + 10, right_edge - 10
        # The docked map and its meteor warning occupy the first 270 pixels.
        self.value_font.draw(left + 4, height - 282, '배송 현황', CREAM)
        if controller.can_deliver() and controller.combo:
            bonus = combo_bonus(controller.combo + 1)
            self.label_font.draw(right-144, height-282, f'{controller.combo}연속 · 다음 +{bonus}원',
                                 AMBER, max_width=140)
        first_top = height - 302
        stride = min(58, (first_top - 6) // max(1, len(houses)))
        rows = list(enumerate(houses))
        if controller.state != StageState.WAITING:
            rows.sort(key=lambda row: row[1].priority(controller.elapsed_time))
        for slot, (index, house) in enumerate(rows):
            top = first_top - slot * stride
            cargo = cargo_by_id.get(house.cargo_id)
            color = MUTED
            if controller.state == StageState.WAITING:
                timing = '수령 전'
            elif house.accepted_at is None:
                timing = '픽업 가능' if controller.can_deliver() else '미수락 · 종료'
            elif house.delivered:
                timing, color = '배송 완료', MINT
            else:
                delta = house.accepted_at + house.deadline - controller.elapsed_time
                seconds = ceil(abs(delta))
                timing = f'{"남은" if delta >= 0 else "초과"} {seconds // 60:02}:{seconds % 60:02}'
                color = RED if delta <= 10 else CREAM
            self._card(left, top - stride + 3, right, top, EDGE)
            name = house.label.split(' · ', 1)[-1]
            self.label_font.draw(left + 10, top - 13, f'[{chr(65 + index)}] {name}', CREAM, max_width=133)
            self.label_font.draw(right - 98, top - 13, timing, color, max_width=90)
            kind = '기본 배송' if house.pickup is None else ('선택 주문' if house.accepted_at is None else '추가 배송')
            amount = house.reward if house.delivered else (
                house.expected_reward(cargo, controller.elapsed_time) if cargo else house.base_fee)
            tint = MUTED
            if cargo:
                durability = floor(cargo.current_durability * 1000 / cargo.max_durability) / 10
                if controller.can_deliver() and not house.delivered:
                    if house.perfect_possible(cargo, controller.elapsed_time):
                        kind, tint = 'PERFECT 가능', MINT
                        amount += combo_bonus(controller.combo + 1)
                    elif house.get_customer_mood(controller.elapsed_time) == '불만':
                        kind, tint = '지연 배송', RED
                    else:
                        kind, tint = '일반 배송', AMBER
                kind += f' · {durability:g}%'
            self.label_font.draw(left + 10, top - 32, kind, tint, max_width=145)
            self.label_font.draw(right - 98, top - 32, f'{amount:,}원', MINT, max_width=90)
