"""골목길 퀵배송 실행 진입점."""
import argparse

from pico2d import close_canvas, open_canvas

from game.core import game_framework
from game.modes import title_mode
from game.config import settings
from game.config.user_settings import load_screen_mode
from game.core.display import set_fullscreen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage', type=int, choices=(1, 2, 3), default=1,
                        help='개발용 스테이지 선택 화면의 초기 선택 단계')
    parser.add_argument("--dev", action="store_true", help="개발 도구 활성화")
    args = parser.parse_args()
    from game.config.stages import select_stage
    from game.core import debug_view
    debug_view.developer_mode = args.dev
    select_stage(args.stage if args.dev else 1)
    if args.dev and args.stage == 3:
        from game.config.stages import _unlocked_stage_ids
        _unlocked_stage_ids.add(3)
    open_canvas(settings.WINDOW_WIDTH, settings.WINDOW_HEIGHT, sync=True)
    try:
        if load_screen_mode() and not set_fullscreen(True):
            print('저장된 전체화면 설정을 적용하지 못했습니다. 창 모드로 시작합니다.')
        game_framework.run(title_mode)
    finally:
        close_canvas()


if __name__ == "__main__":
    main()
