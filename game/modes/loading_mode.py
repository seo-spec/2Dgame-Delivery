"""타이틀에서 플레이 준비를 표시하며 모든 SDL 작업을 메인 스레드에서 수행한다."""
from time import perf_counter

from pico2d import (SDL_QUIT, clear_canvas, draw_rectangle, get_canvas_width,
                    get_canvas_height, get_events, update_canvas)
from game.config.fonts import FONT_PATH
from game.core import game_framework, loading_feedback
from game.ui.cached_font import CachedFont
from game.ui.progress_hud import PANEL, EDGE, HIGHLIGHT, CREAM, MUTED, AMBER

title_font = None
detail_font = None
phase = ''
started_at = 0.0
last_refresh = 0.0
preparing = False
handoff = False


def init():
    global title_font, detail_font, phase, started_at, last_refresh, preparing, handoff
    preparing = handoff = False
    phase = '출발 준비'
    started_at = perf_counter()
    last_refresh = 0.0
    title_font = CachedFont(FONT_PATH, 30)
    detail_font = CachedFont(FONT_PATH, 18)
    # 플레이 초기화보다 먼저 실제 화면 제출을 완료한다.
    draw()


def handle_events():
    # 로딩 중 클릭/키 입력은 버린다. 중복 시작 예약과 플레이 입력 전달을 막는다.
    for event in get_events():
        if event.type == SDL_QUIT:
            game_framework.quit()


def _refresh(message=None):
    global phase, last_refresh
    now = perf_counter()
    if message is None and now - last_refresh < 1 / 30:
        return
    if message is not None:
        phase = message
    handle_events()
    if not game_framework.running:
        raise loading_feedback.LoadingCancelled()
    draw()
    last_refresh = now


def update():
    global preparing, handoff
    if preparing or not game_framework.running:
        return
    preparing = True
    from game.modes import play_mode
    try:
        with loading_feedback.report_to(_refresh):
            play_mode.prepare_for_entry()
            _refresh('준비 완료')
    except loading_feedback.LoadingCancelled:
        game_framework.quit()
        return
    handoff = True
    game_framework.change_mode(play_mode)


def draw():
    if title_font is None or not game_framework.running:
        return
    width, height = get_canvas_width(), get_canvas_height()
    clear_canvas()
    draw_rectangle(0, 0, width, height, 22, 35, 43, filled=True)
    left, right = width / 2 - 250, width / 2 + 250
    bottom, top = height / 2 - 105, height / 2 + 105
    draw_rectangle(left + 2, bottom, right - 2, top, *EDGE, filled=True)
    draw_rectangle(left, bottom + 2, right, top - 2, *EDGE, filled=True)
    draw_rectangle(left + 2, bottom + 2, right - 2, top - 2, *PANEL, filled=True)
    draw_rectangle(left + 4, top - 4, right - 4, top - 2, *HIGHLIGHT, filled=True)
    title_font.draw(left + 38, top - 46, '배송 준비 중…', CREAM, max_width=420)
    detail_font.draw(left + 38, top - 86, phase, MUTED, max_width=420)
    active = int((perf_counter() - started_at) / 0.22) % 4
    for index in range(4):
        x = left + 38 + index * 22
        draw_rectangle(x, bottom + 30, x + 10, bottom + 40,
                       *(AMBER if index == active else EDGE), filled=True)
    update_canvas()


def finish():
    global title_font, detail_font
    try:
        if preparing and (not handoff or not game_framework.running):
            from game.modes import play_mode
            play_mode.finish()
    finally:
        if title_font is not None:
            title_font.close()
            title_font = None
        if detail_font is not None:
            detail_font.close()
            detail_font = None
