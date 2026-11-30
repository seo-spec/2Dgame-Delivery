"""모드 전환과 재시작에도 한 곡을 공유한다."""
from pathlib import Path
from pico2d import load_music

music = None
volume = 80


def set_volume(value):
    global volume
    volume = max(0, min(100, value))
    if music is not None:
        music.set_volume(round(volume * 0.4 * 128 / 100))


def start():
    global music
    if music is not None:
        return
    try:
        music = load_music(str(Path(__file__).resolve().parents[2] /
                               'assets/sounds/local_forecast_elevator.mp3'))
        set_volume(volume)
        music.repeat_play()
    except (OSError, RuntimeError) as error:
        music = None
        print(f'[BGM] 재생 실패: {error}')
