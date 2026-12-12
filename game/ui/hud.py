"""상단 진행 정보와 우측 통합 배송 HUD."""

from math import ceil, cos, sin, tau
from collections import deque

from pico2d import get_canvas_height, draw_rectangle
from game.ui.cached_font import CachedFont
from game.ui.progress_hud import ProgressHUD
from game.ui import progress_hud as hud_style
from game.ui.delivery_panel import DeliveryPanel
from game.ui.notice_stack import NoticeStack
from game.core import debug_view
from game.core import game_framework
from game.config import settings
from game.config.fonts import FONT_PATH
from game.systems.stage import settlement, StageState
from game.systems.traffic_penalties import FINE_AMOUNT

FONT_SIZE = 18
LINE_SPACING = 26
NAVY = (25, 40, 57)
WHITE = (245, 248, 249)
MUTED = (112, 132, 146)
GREEN = (137, 226, 179)
RED = (239, 132, 108)
YELLOW = (255, 205, 104)


class CargoDebugText:
    def __init__(self, delivery_count=5):
        self.delivery_count = delivery_count
        self.return_notice_remaining = 2.5
        self.font = CachedFont(FONT_PATH, FONT_SIZE)
        self.menu_font = CachedFont(FONT_PATH, 30)
        self.progress_hud = ProgressHUD()
        self.delivery_panel = DeliveryPanel(self.progress_hud.label_font, self.progress_hud.value_font)
        self.notices = NoticeStack(self.font, self.progress_hud.label_font)
        # 현재 스테이지 배송 수만큼 보관하고 한 건씩 표시한다.
        self.floating = []
        self.combo_break_time = 0
        self.bursts = deque(maxlen=8)
        self.delivery_feedback = deque()
        self.feedback_seen = set()
        self.feedback_remaining = 3.0
        self.feedback_visible = False
        self.failure_summary = None

    def close(self):
        self.failure_summary = None
        self.delivery_feedback.clear()
        self.feedback_seen.clear()
        self.feedback_visible = False
        self.font.close()
        self.menu_font.close()
        self.progress_hud.close()

    def record_delivery_success(self, house, combo=0, bonus=0):
        """정산이 끝난 성공 데이터만 복사한다. UI에서 보상을 다시 계산하지 않는다."""
        if not house.delivered or house.house_id in self.feedback_seen:
            return
        if len(self.feedback_seen) >= self.delivery_count:
            return
        self.feedback_seen.add(house.house_id)
        detail = f'고객 {house.delivered_mood or "보통"}'
        if combo:
            detail = f'PERFECT · {combo}콤보'
            if bonus:
                detail += f' (보너스 {bonus}원 포함)'
        self.delivery_feedback.append(f'{house.label} 배송 완료 · +{house.reward:,}원 · {detail}')

    def burst(self, bike, kind):
        self.bursts.append((kind, bike.x, bike.y, 0.0))

    def draw_bursts(self, camera):
        for kind, x, y, age in self.bursts:
            sx, sy = camera.world_to_screen(x, y)
            for i in range(10):
                angle = tau*i/10
                radius = 15 + age*(90 + i%3*35)
                px = sx + cos(angle)*radius
                py = sy + sin(angle)*radius - 260*age**2
                if kind == 'coin':
                    py += 135*age
                if not (6 < px < camera.viewport_width-6 and 6 < py < camera.viewport_height-72):
                    continue
                if kind == 'coin':
                    w = 1 + 3*abs(cos(age*15 + i))
                    self._box(px-w, py-5, px+w, py+5, (178, 102, 43))
                    self._box(px-w, py-3, px+w, py+4, YELLOW)
                    self._box(px-1, py-2, px+1, py+3, (255, 248, 183))
                else:
                    r = 3 - age*7
                    self._box(px-r, py-r, px+r, py+r, YELLOW if i%2 else (255, 108, 54))

    def pop_feedback(self, text, color, bike):
        self.floating.append((text, color, bike.x, bike.y, 0.0))

    def draw_floating(self, camera):
        self.draw_bursts(camera)
        for text, color, x, y, age in self.floating:
            sx, sy = camera.world_to_screen(x, y)
            if not (0 <= sx <= camera.viewport_width and 0 <= sy <= camera.viewport_height):
                continue
            width = 232 if text.startswith('PERFECT') else 130
            left = max(4, min(camera.viewport_width - width - 4, sx - width//2))
            top = max(16, min(camera.viewport_height - 78, sy + 55 + age * 37))
            self.font.draw(round(left+1), round(top-1), text, NAVY, max_width=width)
            self.font.draw(round(left), round(top), text, color, max_width=width)

    def update_delivery_feedback(self, dt):
        self.combo_break_time = max(0, self.combo_break_time - dt)
        for _ in range(len(self.bursts)):
            kind, x, y, age = self.bursts.popleft()
            if age + dt < (0.55 if kind == 'coin' else 0.30):
                self.bursts.append((kind, x, y, age + dt))
        self.floating = [(t, c, x, y, age + dt) for t, c, x, y, age in self.floating
                         if age + dt < .85]
        # 실제 배치된 시간만 소비해 경고/조작에 밀린 알림이 보이기 전에 사라지지 않는다.
        if not self.delivery_feedback or not self.feedback_visible:
            return
        self.feedback_remaining -= dt
        if self.feedback_remaining <= 0:
            self.delivery_feedback.popleft()
            self.feedback_remaining = 3.0
            self.feedback_visible = False

    def _box(self, left, bottom, right, top, color):
        draw_rectangle(round(left), round(bottom), round(right), round(top), *color, filled=True)

    def _text(self, text, x, y, color=WHITE):
        self.font.draw(round(x), round(y), text, color)

    def _draw_lines(self, lines, left, top, max_width=None):
        for index, text in enumerate(lines):
            self.font.draw(round(left), round(top - index * LINE_SPACING), text, WHITE,
                           max_width=max_width)

    def _bar(self, x, y, width, ratio, color):
        self._box(x, y, x + width, y + 8, (218, 226, 230))
        fill = max(0.0, min(1.0, ratio)) * width
        if fill > 0:
            self._box(x, y, x + fill, y + 8, color)

    def draw(self, cargo_list, total_revenue, delivery_houses, controller, top_reserved_height=0,
             traffic_diagnostics=()):
        width, height = settings.VIEWPORT_WIDTH, get_canvas_height()
        elapsed = controller.elapsed_time
        completed = sum(house.delivered for house in delivery_houses)
        return_timer = controller.state in (StageState.RETURNING, StageState.CLEAR)
        remaining = max(0, ceil(controller.return_elapsed if return_timer else controller.time_limit - elapsed))
        self.progress_hud.draw(width, height, remaining, completed, sum(h.accepted_at is not None for h in delivery_houses),
                               total_revenue, controller)

        cargo_by_id = {cargo.cargo_id: cargo for cargo in cargo_list}
        self.delivery_panel.draw(width, height, delivery_houses, cargo_by_id, controller)
        if self.combo_break_time and controller.state in (StageState.DELIVERING, StageState.RETURNING):
            self._notice('COMBO BREAK · 연속 배송 종료', priority=65)
        if controller.state == StageState.RETURNING and self.return_notice_remaining > 0:
            self._notice('목표 달성! 배달소로 복귀하세요.', priority=85)
        elif controller.state == StageState.FAILED:
            self.draw_failure_hint(delivery_houses, total_revenue, controller)
        if self.delivery_feedback:
            # 경고(90)/실패(100)/조작(70)보다 뒤, 일반 상태(20)보다 먼저 놓는다.
            self._notice(self.delivery_feedback[0], kind='배송', priority=60)

        if debug_view.enabled:
            lines = [f'FPS {game_framework.fps:.1f} | 계산 {game_framework.update_ms:.1f}ms',
                     f'그리기 {game_framework.render_ms:.1f}ms / 화면대기 {game_framework.present_ms:.1f}ms',
                     f'경과시간: {elapsed:.2f}초',
                     f'남은 최대 예상 수익: {controller.remaining_max_revenue:,}원']
            lines.extend(traffic_diagnostics)
            for house in delivery_houses:
                cargo = cargo_by_id.get(house.cargo_id)
                shake = f'{cargo.shake:.1f}' if cargo else '--'
                lines.append(f'{house.label} ({house.x}, {house.y}) {house.cargo_id} 흔들림 {shake}')
                if cargo is not None:
                    name = cargo.cargo_type.name if cargo.cargo_type else '일반 화물'
                    lines.append(f'  {name} | 흔들림 손상 x{cargo.shake_damage_multiplier:.1f}'
                                 f' / 충돌 피해 x{cargo.collision_damage_multiplier:.1f}')
            top = height - 78 - top_reserved_height
            # 운석 안내·하단 디버그 도구와 겹치면 상세 행 수만 줄인다.
            max_lines = max(1, int((top - 280 - 14) // LINE_SPACING))
            if len(lines) > max_lines:
                lines = lines[:max_lines]
                lines[-1] = '... 상세 상태는 개발 로그 참고'
            self._box(12, top - 14 - len(lines) * LINE_SPACING, 680, top, NAVY)
            self._draw_lines(lines, 24, top - 26)

    def begin_notices(self, obstacles):
        self.notices.begin(settings.VIEWPORT_WIDTH, get_canvas_height(), obstacles)

    def draw_notices(self):
        visible = self.notices.draw()
        self.feedback_visible = bool(self.delivery_feedback and
                                     ('배송', self.delivery_feedback[0]) in visible)

    def _notice(self, text, kind='상태', priority=20):
        self.notices.add(text, kind, priority)

    def draw_market_sign(self, house, camera):
        left, bottom, right, _ = house.pickup
        x, y = camera.world_to_screen((left + right) / 2, bottom)
        if not (camera.viewport_left <= x <= camera.viewport_left + camera.viewport_width
                and camera.viewport_bottom + 33 <= y <= get_canvas_height() - 78):
            return
        x = round(max(camera.viewport_left + 66, min(camera.viewport_left + camera.viewport_width - 66, x)))
        y = round(y)
        self._box(x-65, y-28, x+65, y-4, hud_style.PICKUP_BLUE)
        self._box(x-63, y-26, x+63, y-6, hud_style.PANEL)
        self.font.draw(x-57, y-16, f'+ {house.label[0]} 추가 픽업', hud_style.PICKUP_BLUE, max_width=114)
        return x-65, y-28, x+65, y-4

    def draw_offer_hint(self, offer, target=None):
        prompt = f'Space {target.label} 배송 · E' if target else 'Space'
        self._notice(f'{prompt} 추가 픽업 · {offer.label}행 · {offer.base_fee:,}원 · 수락 후 {offer.deadline:.0f}초',
                     kind='조작', priority=70)

    def draw_delivery_hint(self, target):
        if target is not None:
            self._notice(f'Space: {target.label} 배달 · 고객 앞 배송 구역', kind='조작', priority=70)

    def draw_signal_penalty(self, penalties):
        if penalties.notice_remaining > 0:
            self._notice(f'신호 위반! 벌금 {FINE_AMOUNT:,}원', kind='경고', priority=90)

    def draw_delivery_indicator(self, target, motorcycle, camera):
        """실제 배송 입력과 같은 대상 판정으로 차체 위에 작은 느낌표를 표시한다."""
        if target is None:
            return
        x, player_y = camera.world_to_screen(motorcycle.x, motorcycle.y)
        y = player_y + motorcycle.collision_radius + 28
        # 월드와 같은 좌표를 사용하고 화면 가장자리에서 다른 UI 영역으로 넘기지 않는다.
        if (x - 16 < camera.viewport_left
                or x + 16 > camera.viewport_left + camera.viewport_width
                or y - 20 < camera.viewport_bottom
                or y + 20 > camera.viewport_bottom + camera.viewport_height):
            return
        self._box(x - 16, y - 20, x + 16, y + 20, NAVY)
        self._box(x - 13, y - 17, x + 13, y + 17, YELLOW)
        self._box(x - 2, y - 3, x + 2, y + 11, NAVY)
        self._box(x - 2, y - 11, x + 2, y - 7, NAVY)

    def draw_house_label(self, house, x, y):
        text = f'{house.label} 완료' if house.delivered else house.label
        self.font.draw(x + 1, y - 1, text, (0, 0, 0))
        self.font.draw(x, y, text, WHITE)

    def draw_pickup_hint(self, visible):
        if visible:
            self._notice('Space로 화물 수령', kind='조작', priority=70)

    def draw_failure_hint(self, delivery_houses, total_revenue, controller):
        """판정된 원인과 실패 시 결과를 한 배너에 고정한다. 원인을 재판정하지 않는다."""
        if self.failure_summary is None:
            reason = controller.failure_reason
            detail = ''
            if reason == '배송 시간 초과':
                advice = '다음 도전: 미니맵에서 남은 배송지를 확인하고 제한 시간 안에 배송하세요.'
            elif reason == '배송 수익·화물 손상·벌금으로 목표 달성 불가':
                # 판정은 합산 수익의 상한만 기록한다. 손상/벌금의 단독 원인을 추정하지 않는다.
                reason = '목표 수익 달성 불가'
                maximum = total_revenue + controller.remaining_max_revenue
                detail = f'남은 배송을 포함한 최대 수익: {maximum:,}원\n'
                advice = '다음 도전: 화물 손상과 신호 위반을 줄이고 마감 안에 배송하세요.'
            else:
                reason = reason or '실패 원인 정보 없음'
                advice = '실패 원인을 확인하고 다시 도전하세요.'
            completed = sum(house.delivered for house in delivery_houses)
            self.failure_summary = (
                f'{reason}\n'
                f'배송 완료: {completed} / {sum(h.accepted_at is not None for h in delivery_houses)}곳\n'
                f'현재 수익: {total_revenue:,}원 / 목표: {controller.target_revenue:,}원\n'
                f'{detail}{advice}\n'
                'R 같은 주문으로 재도전 · N 새 주문으로 시작')
        self._notice(self.failure_summary, kind='실패', priority=100)

    def clear_continue_bounds(self):
        return 292,210,settings.VIEWPORT_WIDTH-292,250

    def clear_continue_at(self,x,y):
        left,bottom,right,top=self.clear_continue_bounds()
        return left<=x<=right and bottom<=y<=top

    def draw_clear_result(self, delivery_houses, total_revenue, controller, next_stage=None, fines=0):
        if controller.new_achievements:
            bottom = 560 - 32*len(controller.new_achievements)
            self._box(18,bottom,250,620,hud_style.EDGE)
            self._box(20,bottom+2,248,618,hud_style.PANEL)
            self.font.draw(34,592,'새 도전 과제 달성',YELLOW,max_width=200)
            for i, name in enumerate(controller.new_achievements):
                self.font.draw(34,558-32*i,name,GREEN,max_width=200)
        left, right = 270, settings.VIEWPORT_WIDTH - 270
        self._box(left, 264, right, 620, hud_style.EDGE)
        self._box(left+2, 266, right-2, 618, hud_style.PANEL)
        self._box(left+4, 616, right-4, 618, hud_style.HIGHLIGHT)
        grade = controller.grade(total_revenue)
        self.menu_font.draw(left+22, 588, 'STAGE CLEAR', hud_style.CREAM, max_width=260)
        self.menu_font.draw(right-134, 588, f'{grade} 등급',
                            {'S': YELLOW, 'A': GREEN, 'B': hud_style.PICKUP_BLUE, 'C': WHITE}[grade],
                            max_width=112)
        for y in (562, 392):
            self._box(left+22, y, right-22, y+2, hud_style.EDGE)
        for index, (label, amount) in enumerate(settlement(delivery_houses, fines)):
            y = 542 - index*26
            color = RED if amount < 0 else GREEN if amount > 0 and index else hud_style.CREAM
            self.font.draw(left+22, y, label, hud_style.MUTED, max_width=230)
            sign = '+' if index and amount > 0 else ''
            self.font.draw(right-145, y, f'{sign}{amount:,}원', color, max_width=122)
        self.font.draw(left+22, 366, '최종 수익', hud_style.CREAM)
        self.progress_hud.timer_font.draw(right-170, 366, f'{total_revenue:,}원', YELLOW, max_width=148)
        count = sum(h.delivered for h in delivery_houses)
        stats = (f'배송 {count}건 · PERFECT {controller.perfect_count}건 · 최고 {controller.best_combo}콤보',
                 f'충돌 {controller.accidents}회 · 복귀 {controller.return_elapsed:.1f}초',
                 f'목표 {controller.target_revenue:,}원 달성 · {total_revenue * 100 // controller.target_revenue}%')
        for i, line in enumerate(stats):
            self.font.draw(left+22, 335-25*i, line, GREEN if i == 2 else hud_style.CREAM,
                           max_width=right-left-44)
        bl,bb,br,bt=self.clear_continue_bounds()
        self._box(bl,bb,br,bt,hud_style.EDGE)
        self._box(bl+2,bb+2,br-2,bt-2,hud_style.PANEL)
        label = f'Enter: {next_stage.stage_id}스테이지 시작' if next_stage else 'Enter: 스테이지 선택'
        self.font.draw(bl+14,(bb+bt)/2,label,hud_style.MINT,max_width=br-bl-28)

    def draw_restart_hint(self):
        self._notice('R: 다시 시작', kind='조작', priority=80)

    def pause_button_bounds(self, index):
        center_x, center_y = settings.WINDOW_WIDTH / 2, get_canvas_height() / 2
        top = center_y + 75 - index * 76
        return center_x - 160, top - 56, center_x + 160, top

    def pause_button_at(self, x, y):
        for index in range(3):
            left, bottom, right, top = self.pause_button_bounds(index)
            if left <= x <= right and bottom <= y <= top:
                return index
        return None

    def draw_pause_menu(self, selected):
        width, height = settings.WINDOW_WIDTH, get_canvas_height()
        # 현재 화면 위에 얇은 빗금과 중앙 메뉴를 겹쳐 표시한다.
        for y in range(0, height, 3):
            self._box(0, y, width, y + 1, (12, 22, 32))
        cx, cy = width / 2, height / 2
        def panel(left, bottom, right, top, border, fill):
            # 2px 계단 모서리를 기존 패널/버튼 범위 안에 그린다.
            self._box(left + 2, bottom, right - 2, top, border)
            self._box(left, bottom + 2, right, top - 2, border)
            self._box(left + 2, bottom + 2, right - 2, top - 2, fill)
            self._box(left + 4, top - 4, right - 4, top - 2, hud_style.HIGHLIGHT)

        panel(cx - 205, cy - 215, cx + 205, cy + 190, hud_style.EDGE, hud_style.PANEL)
        panel(cx - 268, cy - 310, cx + 268, cy - 227, hud_style.EDGE, hud_style.PANEL)
        for i, line in enumerate((
                '화살표는 마감이 빠른 배송지의 방향과 직선거리를 표시해요.',
                '마감 70% 이내 + 내구 100% · 2~5콤보 보너스 50 / 100 / 150 / 200원',
                'S  120% · 무충돌 · PERFECT 절반 이상     A  110% · 충돌 1회 이하 · PERFECT 1건 이상')):
            self.progress_hud.label_font.draw(round(cx-250), round(cy-246-i*22), line,
                                              hud_style.CREAM, max_width=500)
        self.menu_font.draw(round(cx - 63), round(cy + 135), 'PAUSED', hud_style.CREAM,
                            max_width=220)
        self._box(cx - 165, cy + 103, cx + 165, cy + 105, hud_style.EDGE)
        for index, text in enumerate(('Resume', 'Restart', 'Exit')):
            left, bottom, right, top = self.pause_button_bounds(index)
            active = index == selected
            border = hud_style.MINT if active else hud_style.EDGE
            fill = (43, 64, 70) if active else hud_style.PANEL
            panel(left, bottom, right, top, border, fill)
            middle = (bottom + top) / 2
            if active:
                self._box(left + 2, bottom + 8, left + 4, top - 8, hud_style.MINT)
                # 글자 지원 여부와 무관하게 읽히는 작은 도트 선택 화살표.
                for step in range(5):
                    x = left + 18 + step * 2
                    for y in (middle + 8 - step * 2, middle - 8 + step * 2):
                        self._box(x, y, x + 2, y + 2, hud_style.MINT)
            self.menu_font.draw(round(left + 50), round(middle), text,
                                hud_style.CREAM if active else hud_style.MUTED,
                                max_width=right - left - 66)
        self.font.draw(round(cx - 165), round(cy - 190),
                       '↑↓ 선택 · Enter 확인 · Esc 재개', hud_style.MUTED, max_width=330)
