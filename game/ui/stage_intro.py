"""스테이지 시작 띠를 한 장으로 합성해 표시한다."""

from importlib import import_module

import sdl2
from pico2d import get_canvas_width, get_canvas_height

_pico = import_module('pico2d.pico2d')


class StageIntro:
    duration = 1.8

    def __init__(self, stage, font):
        self.elapsed = 0.0
        self.image = None
        width, height = get_canvas_width(), 68
        canvas = sdl2.SDL_CreateRGBSurfaceWithFormat(
            0, width, height, 32, sdl2.SDL_PIXELFORMAT_RGBA32)
        if not canvas:
            return
        labels = []
        try:
            fmt = canvas.contents.format
            sdl2.SDL_FillRect(canvas, None, sdl2.SDL_MapRGBA(fmt, 25, 41, 55, 218))
            for y in (0, height - 2):
                sdl2.SDL_FillRect(canvas, sdl2.SDL_Rect(0, y, width, 2),
                                  sdl2.SDL_MapRGBA(fmt, 219, 209, 180, 220))
            for text, color in ((f'STAGE {stage.stage_id}', (255, 188, 71)),
                                (f' - {stage.name}', (255, 246, 218))):
                label = _pico.TTF_RenderUTF8_Blended(
                    font.font, text.encode('utf-8'), _pico.SDL_Color(*color))
                if not label:
                    return
                labels.append(label)
            x = (width - sum(label.contents.w for label in labels)) // 2
            for label in labels:
                y = (height - label.contents.h) // 2
                sdl2.SDL_BlitSurface(label, None, canvas, sdl2.SDL_Rect(x, y, 0, 0))
                x += label.contents.w
            texture = sdl2.SDL_CreateTextureFromSurface(_pico.renderer, canvas)
            if texture:
                sdl2.SDL_SetTextureBlendMode(texture, sdl2.SDL_BLENDMODE_BLEND)
                self.image = _pico.Image(texture)
        finally:
            for label in labels:
                sdl2.SDL_FreeSurface(label)
            sdl2.SDL_FreeSurface(canvas)

    def update(self, dt):
        self.elapsed += dt
        if self.elapsed >= self.duration:
            self.image = None

    def draw(self):
        if self.image:
            opacity = min(1.0, (self.duration - self.elapsed) / 0.45)
            self.image.opacify(opacity)
            self.image.draw(get_canvas_width() // 2, get_canvas_height() // 2)
