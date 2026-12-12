"""타이틀과 플레이 사이의 스테이지 선택. 미완성 단계는 진입하지 않는다."""
from pathlib import Path
from pico2d import (SDL_KEYDOWN,SDL_MOUSEBUTTONDOWN,SDL_MOUSEMOTION,SDL_QUIT,
                    SDLK_ESCAPE,SDLK_RETURN,SDLK_LEFT,SDLK_RIGHT,SDLK_1,SDLK_F8,
                    get_events,get_canvas_width,get_canvas_height,clear_canvas,
                    update_canvas,draw_rectangle)
from game.core import game_framework, debug_view
from game.config.progress import records
from game.config.stages import reset_progress
from game.config.achievements import TASKS, book
from game.config.fonts import FONT_PATH
from game.config.stages import STAGES,get_selected_stage,select_stage,is_stage_unlocked,toggle_stage_two_lock
from game.ui.cached_font import CachedFont
from game.ui.progress_hud import PANEL,EDGE,HIGHLIGHT,CREAM,MINT,AMBER,MUTED
from game.world.start_scene_art import load_compact_image

ASSET_DIR=Path(__file__).resolve().parents[2]/'assets/images/stage_select'
STAGE_IDS=(1,2,3)
background=None
previews={}
font=title_font=None
selection=0
transition_pending=False
show_tasks=False
reset_pending=False
error=''


def init():
    global show_tasks,reset_pending
    reset_pending=False
    show_tasks=False
    global background,font,title_font,selection,transition_pending,error
    transition_pending=False
    error=''
    selection=STAGE_IDS.index(get_selected_stage().stage_id)
    font=CachedFont(FONT_PATH,20)
    title_font=CachedFont(FONT_PATH,32)
    previews.clear()
    try:
        background=load_compact_image('city_background_v1.png',(1280,720),ASSET_DIR)
    except OSError:
        background=None
    for stage_id,name in ((1,'stage1_neighborhood_v1.png'),(2,'stage2_market_v1.png'),
                          (3,'stage3_downtown.png')):
        try:
            previews[stage_id]=load_compact_image(name,(320,240),ASSET_DIR)
        except OSError:
            pass  # 그림 누락 시에도 이름·수치와 선택 기능은 유지한다.


def finish():
    global background,font,title_font
    for value in (font,title_font):
        if value is not None:
            value.close()
    background=font=title_font=None
    previews.clear()


def card_bounds(index):
    width,height=get_canvas_width(),get_canvas_height()
    card_width=min(320,(width-120-48)/3)
    left=(width-card_width*3-48)/2+index*(card_width+24)
    bottom=height*.23
    return left,bottom,left+card_width,bottom+360


def back_bounds():
    height=get_canvas_height()
    return 32,height-86,230,height-38


def contains(bounds,x,y):
    left,bottom,right,top=bounds
    return left<=x<=right and bottom<=y<=top


def available(stage_id):
    stage=STAGES.get(stage_id)
    return stage is not None and stage.ready and is_stage_unlocked(stage_id)


def activate_selection():
    global transition_pending,error
    if transition_pending:
        return False
    stage_id=STAGE_IDS[selection]
    if not available(stage_id):
        stage=STAGES.get(stage_id)
        error=(f'{stage_id-1}스테이지를 클리어하면 열립니다.' if stage is not None and stage.ready
               else '아직 준비 중인 스테이지입니다.')
        return False
    try:
        select_stage(stage_id)
    except (ValueError,OSError) as problem:
        print(f'[스테이지 선택] 준비 실패: {problem}')
        error='스테이지를 불러올 수 없습니다.'
        return False
    from game.modes import loading_mode
    transition_pending=True
    game_framework.change_mode(loading_mode)
    return True


def back():
    global transition_pending
    if transition_pending:
        return
    from game.modes import title_mode
    transition_pending=True
    game_framework.change_mode(title_mode)


def handle_events():
    global selection,error,show_tasks,reset_pending
    for event in get_events():
        if event.type==SDL_QUIT:
            game_framework.quit()
            return
        if transition_pending:
            continue
        keydown = event.type == SDL_KEYDOWN and not getattr(event, 'repeat', 0)
        if reset_pending:
            if keydown and event.key == SDLK_ESCAPE:
                reset_pending = False
            elif keydown and event.key == SDLK_F8:
                reset_pending = False
                try:
                    reset_progress()
                except OSError as exc:
                    print(f'[초기화 실패] {exc}')
                    error = '초기화 실패 · 저장 폴더의 파일 권한을 확인하세요.'
                else:
                    selection = 0
                    error = '초기화 완료 · 2·3스테이지가 다시 잠겼습니다.'
            continue
        if keydown and event.key == SDLK_F8 and not show_tasks and not debug_view.developer_mode:
            reset_pending = True
            continue
        if keydown and (event.key == ord('a') or (show_tasks and event.key == SDLK_ESCAPE)):
            show_tasks = not show_tasks
            continue
        if event.type == SDL_MOUSEBUTTONDOWN and event.button == 1:
            if contains(task_bounds(), event.x, get_canvas_height()-1-event.y):
                show_tasks = not show_tasks
                continue
        if show_tasks:
            continue
        if event.type==SDL_KEYDOWN and not getattr(event,'repeat',0):
            if debug_view.developer_mode and event.key==SDLK_1:
                opened=toggle_stage_two_lock()
                error='치트: 2·3스테이지 '+('잠금 해제' if opened else '잠금')
                continue
            if event.key==SDLK_ESCAPE:
                back();return
            if event.key in (SDLK_LEFT,SDLK_RIGHT):
                selection=(selection+(-1 if event.key==SDLK_LEFT else 1))%len(STAGE_IDS)
                error=''
            elif event.key==SDLK_RETURN and activate_selection():
                return
        elif event.type in (SDL_MOUSEMOTION,SDL_MOUSEBUTTONDOWN):
            x,y=event.x,get_canvas_height()-1-event.y
            clicked=event.type==SDL_MOUSEBUTTONDOWN and event.button==1
            if contains(back_bounds(),x,y):
                if clicked:
                    back();return
                continue
            for index in range(len(STAGE_IDS)):
                if contains(card_bounds(index),x,y):
                    selection=index
                    error=''
                    if clicked and activate_selection():
                        return
                    break


def update():
    pass


def box(bounds,color):
    draw_rectangle(*(round(v) for v in bounds),*color,filled=True)


def task_bounds():
    w, h = get_canvas_width(), get_canvas_height()
    return w-288, h-86, w-32, h-38


def draw_tasks():
    left, bottom, right, top = task_bounds()
    box((left,bottom,right,top), AMBER)
    box((left+2,bottom+2,right-2,top-2), PANEL)
    caption = '닫기 · A / Esc' if show_tasks else f'[A] 도전 과제   {len(book.earned)} / {len(TASKS)}'
    font.draw(left+20, bottom+24, caption, AMBER, max_width=216)
    if not show_tasks:
        return
    cx = get_canvas_width()//2
    box((cx-472,44,cx+472,614), EDGE)
    box((cx-469,47,cx+469,611), PANEL)
    title_font.draw(cx-432,568,'도전 과제',CREAM)
    title_font.draw(cx+286,568,f'{len(book.earned)} / {len(TASKS)}',AMBER)
    for index, (key, (name, detail)) in enumerate(TASKS.items()):
        y = 508-index*55
        done = key in book.earned
        color = MINT if done else MUTED
        box((cx-432,y+26,cx+432,y+28), EDGE)
        font.draw(cx-428,y,'달성' if done else '미달성',color)
        font.draw(cx-312,y,name,CREAM if done else MUTED,max_width=225)
        font.draw(cx-62,y,detail,color,max_width=490)
    ranks = '  '.join(f'{i}단계 {"S" if i in book.s_stages else "-"}' for i in STAGE_IDS)
    font.draw(cx-428,78,'골목길의 전설   ·   '+ranks,AMBER)
    if debug_view.developer_mode:
        font.draw(cx+160,78,'개발 모드 · 저장 안 됨',MUTED)


def draw():
    width,height=get_canvas_width(),get_canvas_height()
    clear_canvas()
    if background is not None:
        background.draw(width/2,height/2,width,height)
    else:
        box((0,0,width,height),PANEL)
    bl,bb,br,bt=back_bounds()
    box((bl,bb,br,bt),EDGE)
    box((bl+2,bb+2,br-2,bt-2),PANEL)
    font.draw(bl+16,(bb+bt)/2,'< 뒤로가기 · Esc',CREAM,max_width=br-bl-28)
    title_font.draw(width/2-120,height-92,'스테이지 선택',CREAM,max_width=300)
    for index,stage_id in enumerate(STAGE_IDS):
        left,bottom,right,top=card_bounds(index)
        stage=STAGES.get(stage_id)
        ready=stage is not None and stage.ready
        unlocked=available(stage_id)
        color=MINT if selection==index and unlocked else AMBER if selection==index else EDGE
        box((left,bottom,right,top),color)
        box((left+3,bottom+3,right-3,top-3),PANEL)
        box((left+5,top-6,right-5,top-4),HIGHLIGHT)
        font.draw(left+16,top-24,f'STAGE {stage_id}',color if selection==index else CREAM,max_width=right-left-32)
        image=previews.get(stage_id)
        image_width=right-left-24
        image_height=image_width*.75
        if image is not None:
            image.opacify(1.0 if unlocked else .25)
            try:
                image.draw((left+right)/2,top-50-image_height/2,image_width,image_height)
            finally:
                image.opacify(1.0)
        else:
            box((left+12,top-50-image_height,right-12,top-50),EDGE)
            title_font.draw((left+right)/2-12,top-50-image_height/2,'?',MUTED,max_width=40)
        if ready and not unlocked:
            cx,cy=(left+right)/2,top-50-image_height/2
            box((cx-14,cy+12,cx-8,cy+32),AMBER)
            box((cx+8,cy+12,cx+14,cy+32),AMBER)
            box((cx-8,cy+26,cx+8,cy+32),AMBER)
            box((cx-22,cy-16,cx+22,cy+16),AMBER)
            box((cx-3,cy-7,cx+3,cy+4),PANEL)
        font.draw(left+16,bottom+62,stage.name if ready else '준비 중',CREAM if ready else MUTED,
                  max_width=right-left-32)
        detail=(f'{("기본 4 · 선택 3" if stage_id == 2 else f"배송 {len(stage.deliveries)}곳")} · 목표 {stage.target_revenue:,}원' if unlocked
                else f'{stage_id-1}스테이지 클리어 후 해제' if ready else '다음 배달 구역을 준비하고 있어요')
        record = records.get(str(stage_id))
        if record:
            bikes = ' · '.join(name for key, name in [('standard','기본'), ('blue','블루'), ('red','레드')]
                               if key in record['bikes'])
            font.draw(left+16,bottom+45,f'클리어 기종  {bikes}',MINT,max_width=right-left-32)
            detail = f"최고 {record['revenue']:,}원 · 배송 잔여 {record['remaining']:.1f}초"
        font.draw(left+16,bottom+22,detail,MUTED,max_width=right-left-32)
    font.draw(136,92,error or '← → 선택 · Enter 시작 · 카드 클릭으로 시작',AMBER if error else CREAM,max_width=width-272)
    if debug_view.developer_mode:
        font.draw(136,60,'개발 모드 · 기록 저장 안 됨    1키로 2·3스테이지 잠금 / 해제',MUTED,max_width=width-272)
    else:
        font.draw(136,60,'F8  플레이 기록 및 도전 과제 초기화',MUTED)
    draw_tasks()
    if reset_pending:
        cx, cy = width//2, height//2
        box((cx-358,cy-119,cx+358,cy+119),AMBER)
        box((cx-355,cy-116,cx+355,cy+116),PANEL)
        title_font.draw(cx-312,cy+68,'게임 기록을 초기화할까요?',AMBER)
        font.draw(cx-312,cy+14,'모든 클리어 기록과 도전 과제가 삭제되고 2·3스테이지가 잠깁니다.',CREAM,max_width=624)
        font.draw(cx-312,cy-20,'삭제한 기록은 되돌릴 수 없습니다.',CREAM)
        font.draw(cx-312,cy-74,'F8  초기화 확정                Esc  취소',AMBER)
    update_canvas()
