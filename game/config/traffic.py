"""인게임 교통 외형. 원본은 보존하고 초기화 시 축소 텍스처를 공유한다."""
from pathlib import Path
from game.config.title_animation import SPRITES

TRAFFIC_ASSET_DIR = Path(__file__).resolve().parents[2] / 'assets/images/stage2_traffic'
TRAFFIC_SPRITES = {
    'orange_car': {**SPRITES['car'], 'width':26.0, 'length':50.0},
    'motorcycle': {**SPRITES['motorcycle'], 'width':18.0, 'length':36.0},
    'teal_sedan': {'path':TRAFFIC_ASSET_DIR / 'teal_sedan_v1.png', 'compact':True,
                   'clip':(0,0,32,64), 'width':24.0, 'length':44.0},
    'cream_van': {'path':TRAFFIC_ASSET_DIR / 'cream_van_v1.png', 'compact':True,
                  'clip':(0,0,32,64), 'width':26.0, 'length':50.0},
}
