"""역할별로 다른 NPC 시트를 초기화 때 준비한다. 원본/v1/v2는 폴백으로 보존한다."""
from pathlib import Path
from pico2d import load_image
from game.world.start_scene_art import load_compact_image

ROOT = Path(__file__).resolve().parents[2]
NPC_DIR = ROOT/'assets/images/npc/pixel_v3'
CUSTOMERS = ('customer_male_moods_v3.png','customer_female_moods_v3.png')
COMMUTERS = ('commuter_male_walk_v3.png','commuter_female_walk_v3.png')


def load_npc_sheet(role,variant):
    names,size = (CUSTOMERS,(192,64)) if role=='customer' else (COMMUTERS,(256,256))
    try:
        return load_compact_image(names[variant%2],size,NPC_DIR)
    except OSError as error:
        print(f'[NPC 이미지] {role} v3 로드 실패, 기존 외형 사용: {error}')
        if role=='customer':
            name = ('customer_moods_v1.png','customer_female_moods_v1.png')[variant%2]
            return load_image(str(ROOT/'assets/images/markers'/name))
        name = ('pedestrian_male_4dir_v2.png','pedestrian_female_4dir_v2.png')[variant%2]
        return load_compact_image(name,(256,256),ROOT/'assets/images/stage2_city')
