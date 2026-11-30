"""인게임 교통 외형. 원본은 보존하고 초기화 시 축소 텍스처를 공유한다."""
from pathlib import Path
from game.config.title_animation import SPRITES

TRAFFIC_ASSET_DIR = Path(__file__).resolve().parents[2] / 'assets/images/stage2_traffic'
TRAFFIC_SPRITES = {
    'yellow_taxi': {'path':TRAFFIC_ASSET_DIR / 'yellow_taxi_v1.png', 'compact':True,
                    'clip':(0,0,32,64), 'width':38.0, 'length':72.0},
    'light_truck': {'path':TRAFFIC_ASSET_DIR / 'light_truck_v1.png', 'compact':True,
                    'clip':(0,0,32,64), 'width':40.0, 'length':80.0},
    'orange_car': {**SPRITES['car'], 'width':38.0, 'length':72.0},
    'motorcycle': {**SPRITES['motorcycle'], 'width':34.0, 'length':64.0},
    'teal_sedan': {'path':TRAFFIC_ASSET_DIR / 'teal_sedan_v1.png', 'compact':True,
                   'clip':(0,0,32,64), 'width':36.0, 'length':66.0},
    'cream_van': {'path':TRAFFIC_ASSET_DIR / 'cream_van_v1.png', 'compact':True,
                  'clip':(0,0,32,64), 'width':40.0, 'length':78.0},
    'city_bus': {'path':TRAFFIC_ASSET_DIR.parent / 'stage2_city/city_bus_v1.png',
                 'compact':True, 'texture_size':(64,160), 'clip':(0,0,64,160),
                 'width':44.0,'length':116.0},
}
