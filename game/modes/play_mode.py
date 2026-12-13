"""플레이 객체 구성, 게임 월드 호출, 종료 입력 처리."""

from random import sample
from math import ceil, hypot, isfinite
from time import perf_counter

from pico2d import (
    SDL_KEYDOWN,
    SDL_KEYUP,
    SDL_MOUSEBUTTONDOWN,
    SDL_MOUSEMOTION,
    SDL_QUIT,
    SDLK_ESCAPE,
    SDLK_F1,
    SDLK_F2,
    SDLK_F3,
    SDLK_F4,
    SDLK_SPACE,
    SDLK_r,
    SDLK_UP,
    SDLK_DOWN,
    SDLK_RETURN,
    clear_canvas,
    get_events,
    get_canvas_height,
    update_canvas,
)

from game.core import game_framework
from game.core import debug_view
from game.core import game_world
from game.core import loading_feedback
from game.world.camera import Camera
from game.world.weather import Weather
from game.objects.cargo import Cargo
from game.config.cargo_types import CARGO_TYPES
from game.systems.static_collision import RectObstacle, move_circle
from game.systems.meteor_system import MeteorSystem
from game.systems.delivery import (
    DeliveryHouse, sample_delivery_settings, select_delivery_buildings, select_delivery_target,
)
from game.objects.motorcycle import Motorcycle
from game.ui.minimap import MiniMap
from game.world.road_map import RoadMap, create_decorations
from game.world.traffic_signal import TrafficSignal
from game.systems.traffic_penalties import TrafficPenalties
from game.systems.traffic_ai import TrafficAI
from game.config.progress import record_clear
from game.config.achievements import book
from game.config.stages import get_selected_stage, get_next_stage, select_stage, unlock_next_stage
from game.config.simulation import MAX_FRAME_TIME, MAX_STEP_TIME
from game.systems.stage import GameController, StageState, navigation_target
from game.ui.hud import CargoDebugText
from game.ui.meteor_notices import MeteorNotices
from game.ui.delivery_markers import ZoneMarkers
from game.ui.stage_intro import StageIntro


motorcycle = None
camera = None
weather = None
cargo_debug_text = None
minimap = None
solid_obstacles = []
static_colliders = []
meteor_system = None
meteor_notices = None
traffic_penalties = None
traffic_ai = None
contact_obstacles = set()
delivery_houses = []
space_pressed = False
delivery_requested = False
controller = None
total_revenue = 0

pickup_bounds = None
held_keys = set()
blocked_keys = set()
restart_frame = False
paused = False
pause_selection = 0
_prepared_for_entry = False
current_stage = None
stage_intro = None
_stage_transition_pending = False


def prepare_for_entry():
    """로딩 화면에서 준비한 월드는 다음 init에서 재생성하지 않는다."""
    global _prepared_for_entry
    init(get_selected_stage())
    _prepared_for_entry = True


def build_order_plan(stage, buildings):
    settings = sample_delivery_settings(stage)
    destinations = select_delivery_buildings(buildings, len(settings))
    shops = []
    if stage.stage_id == 2:
        shops = ['s2_market_w', 's2_market_c', 's2_market_e']
        # Each pickup must involve a trip to a different building.
        for i, shop in enumerate(shops):
            if destinations[4+i]['id'] == shop:
                destinations[0], destinations[4+i] = destinations[4+i], destinations[0]
    types = sample(CARGO_TYPES, len(settings))
    return [(building['id'], order, kind, shops[i-4] if shops and i >= 4 else None)
            for i, (building, order, kind) in enumerate(zip(destinations, settings, types))]


def restore_orders(order_plan, buildings_by_id):
    for building_id, (label, cargo_id, base_fee, deadline), cargo_type, shop_id in order_plan:
        building = buildings_by_id[building_id]
        house = DeliveryHouse(
            building['id'], *building['position'], cargo_id,
            zone_offset=building['delivery_zone']['offset'],
            zone_size=building['delivery_zone']['size'],
            base_fee=base_fee, deadline=deadline,
            label=(f'{label[0]} · {building.get("delivery_label", label)}'
                   if cargo_id.startswith(('stage2_', 'stage3_')) else building.get('delivery_label', label)),
        )
        house.order_spec = (building_id, (label, cargo_id, base_fee, deadline), cargo_type, shop_id)
        house.cargo_type = cargo_type
        if shop_id:
            shop = buildings_by_id[shop_id]
            dx, dy = shop['delivery_zone']['offset']
            w, h = shop['delivery_zone']['size']
            x, y = shop['position'][0] + dx, shop['position'][1] + dy
            house.pickup = (x-w/2, y-h/2, x+w/2, y+h/2)
            house.accepted_at = None
        yield house


def nearby_offer():
    if not controller.can_deliver():
        return None
    return next((h for h in delivery_houses if h.offer_at(motorcycle.x, motorcycle.y)), None)


def init(stage_config=None, order_plan=None):
    global stage_intro
    global _stage_transition_pending
    _stage_transition_pending = False
    global current_stage
    global _prepared_for_entry
    if _prepared_for_entry:
        _prepared_for_entry = False
        return
    current_stage = (stage_config or current_stage or get_selected_stage()).require_ready()
    global traffic_penalties, traffic_ai
    global meteor_system, meteor_notices
    global minimap
    global motorcycle, camera, weather, cargo_debug_text, space_pressed, delivery_requested
    global controller, total_revenue
    global pickup_bounds
    global restart_frame, paused, pause_selection
    paused = False
    pause_selection = 0
    held_keys.clear()
    blocked_keys.clear()
    restart_frame = False
    controller = GameController(stage_config=current_stage)
    debug_view.enabled = False
    total_revenue = 0
    space_pressed = False
    delivery_requested = False
    game_world.clear()
    solid_obstacles.clear()
    static_colliders.clear()
    contact_obstacles.clear()
    delivery_houses.clear()
    loading_feedback.checkpoint('도로와 지면 준비')
    camera = Camera(world_size=current_stage.world_size)
    road_map = RoadMap(camera, current_stage)
    loading_feedback.checkpoint('도시 환경 준비')
    meteor_system = MeteorSystem(road_map)
    game_world.add_object(road_map, game_world.BACKGROUND)
    weather = Weather(road_map)
    game_world.add_object(weather, game_world.BACKGROUND)
    signals = []
    for decoration in create_decorations(camera, road_map.config, road_map.roads):
        loading_feedback.checkpoint()
        if isinstance(decoration, TrafficSignal):
            signals.append(decoration)
        layer = game_world.FOREGROUND if isinstance(decoration, TrafficSignal) else game_world.BACKGROUND
        game_world.add_object(decoration, layer)
        # 충돌 영역을 명시한 건물·소품만 장애물로 등록한다.
        if decoration.get_collision_bounds() is not None:
            solid_obstacles.append(decoration)
            static_colliders.append(RectObstacle(decoration.get_collision_bounds()))
    traffic_ai = None
    if current_stage.stage_id in (2, 3):
        loading_feedback.checkpoint('도시 교통 준비')
        traffic_ai = TrafficAI(road_map, signals, static_colliders)
        game_world.add_object(traffic_ai, game_world.ACTORS)
        for signal in traffic_ai.signals:
            signals.append(signal)
            game_world.add_object(signal, game_world.FOREGROUND)
    traffic_penalties = TrafficPenalties(signals)
    loading_feedback.checkpoint('오토바이와 주행 경로 준비')
    motorcycle = Motorcycle(*road_map.spawn, camera)
    meteor_system.waves.prepare_navigation(motorcycle, static_colliders)
    loading_feedback.checkpoint('배송지와 화물 준비')
    # 기존 건물 위치·구역은 맵에서, 화물·요금·마감은 배송 설정에서 읽는다.
    buildings_by_id = {
        building['id']: building for building in road_map.config['buildings']
        if 'id' in building
    }
    depot = buildings_by_id['delivery_depot']
    offset_x, offset_y = depot['pickup_zone']['offset']
    width, height = depot['pickup_zone']['size']
    center_x, center_y = depot['position'][0] + offset_x, depot['position'][1] + offset_y
    pickup_bounds = (center_x - width / 2, center_y - height / 2,
                     center_x + width / 2, center_y + height / 2)
    if order_plan is None:
        order_plan = build_order_plan(current_stage, road_map.config['buildings'])
    for house in restore_orders(order_plan, buildings_by_id):
        delivery_houses.append(house)
        loading_feedback.checkpoint()
    # 건물·바닥 다음, 오토바이보다 먼저 그려 실제 바닥 표시처럼 보이게 한다.
    loading_feedback.checkpoint('안내 표시와 화면 준비')
    game_world.add_object(ZoneMarkers(camera, motorcycle, controller, delivery_houses, pickup_bounds),
                          game_world.BACKGROUND)
    game_world.add_object(motorcycle, game_world.ACTORS)
    camera.follow(motorcycle.x, motorcycle.y)
    cargo_debug_text = CargoDebugText(delivery_count=len(delivery_houses))
    stage_intro = StageIntro(current_stage, cargo_debug_text.menu_font)
    minimap = MiniMap(road_map, cargo_debug_text.font)
    meteor_notices = MeteorNotices(cargo_debug_text.font)


def finish():
    global stage_intro
    stage_intro = None
    global _prepared_for_entry
    _prepared_for_entry = False
    global traffic_penalties, traffic_ai
    if traffic_ai is not None:
        traffic_ai.close()
    traffic_ai = None
    traffic_penalties = None
    global meteor_system, meteor_notices
    if meteor_notices is not None:
        meteor_notices.close()
    meteor_notices = None
    if meteor_system is not None:
        meteor_system.close()
    meteor_system = None
    static_colliders.clear()
    global minimap
    minimap = None
    global motorcycle, camera, weather, cargo_debug_text, space_pressed, delivery_requested
    global controller, total_revenue
    global pickup_bounds
    global paused, pause_selection, restart_frame
    paused = False
    pause_selection = 0
    restart_frame = False
    held_keys.clear()
    blocked_keys.clear()
    pickup_bounds = None
    controller = None
    total_revenue = 0
    space_pressed = False
    delivery_requested = False
    game_world.clear()
    if motorcycle is not None:
        motorcycle.pressed_keys.clear()
    motorcycle = None
    camera = None
    weather = None
    if cargo_debug_text is not None:
        cargo_debug_text.close()
    cargo_debug_text = None
    solid_obstacles.clear()
    contact_obstacles.clear()
    delivery_houses.clear()


def continue_after_clear():
    global _stage_transition_pending
    if controller.state != StageState.CLEAR or _stage_transition_pending:
        return False
    following = get_next_stage(current_stage)
    unlock_next_stage(current_stage)
    _stage_transition_pending = True
    if following is not None:
        from game.modes import loading_mode
        select_stage(following.stage_id)
        game_framework.change_mode(loading_mode)
    else:
        from game.modes import stage_select_mode
        select_stage(current_stage.stage_id)
        game_framework.change_mode(stage_select_mode)
    return True


def handle_events():
    global space_pressed, delivery_requested, restart_frame, paused, pause_selection
    restart_requested = False
    replay_plan = None
    for event in get_events():
        if event.type == SDL_QUIT:
            game_framework.quit()
            return
        if (event.type == SDL_MOUSEBUTTONDOWN and event.button==1 and not paused
                and controller.state==StageState.CLEAR):
            if cargo_debug_text.clear_continue_at(event.x,get_canvas_height()-1-event.y):
                continue_after_clear()
                return
        if paused and not restart_requested and event.type in (SDL_MOUSEMOTION, SDL_MOUSEBUTTONDOWN):
            selected = cargo_debug_text.pause_button_at(event.x, get_canvas_height() - 1 - event.y)
            if selected is not None:
                pause_selection = selected
                if event.type == SDL_MOUSEBUTTONDOWN and event.button == 1:
                    restart_requested = activate_pause_selection()
                    if pause_selection == 2:
                        return
            continue
        if (event.type == SDL_MOUSEBUTTONDOWN and debug_view.enabled and not restart_requested
                and not paused and controller.state not in (StageState.FAILED, StageState.CLEAR)):
            screen_y = get_canvas_height() - 1 - event.y
            if (camera.viewport_left <= event.x < camera.viewport_left + camera.viewport_width
                    and camera.viewport_bottom <= screen_y < camera.viewport_bottom + camera.viewport_height):
                x = event.x - camera.viewport_left + camera.x
                y = screen_y - camera.viewport_bottom + camera.y
                if event.button == 1:
                    meteor_system.create(x, y, motorcycle, meteor_buildings())
                elif event.button == 3:
                    contact_obstacles.difference_update(meteor_system.remove_at(x, y))
            continue
        # 결과 상태에서도 눌림을 추적해, 이전부터 유지한 키의 반복 입력을 배제한다.
        if event.type == SDL_KEYDOWN:
            fresh_press = event.key not in held_keys
            held_keys.add(event.key)
        elif event.type == SDL_KEYUP:
            held_keys.discard(event.key)
        else:
            continue
        if restart_requested:
            continue
        if event.key in blocked_keys:
            if event.type == SDL_KEYUP:
                blocked_keys.discard(event.key)
            continue
        if event.key == SDLK_ESCAPE:
            if event.type == SDL_KEYDOWN and fresh_press:
                set_paused(not paused)
            continue
        if paused:
            if event.type == SDL_KEYDOWN and fresh_press:
                if event.key == SDLK_UP:
                    pause_selection = (pause_selection - 1) % 3
                elif event.key == SDLK_DOWN:
                    pause_selection = (pause_selection + 1) % 3
                elif event.key == SDLK_RETURN:
                    restart_requested = activate_pause_selection()
                    if pause_selection == 2:
                        return
            continue
        if debug_view.developer_mode and event.key == SDLK_F1:
            if event.type == SDL_KEYDOWN and fresh_press:
                debug_view.enabled = not debug_view.enabled
            continue
        if event.key in (SDLK_r, ord('n')):
            if (event.type == SDL_KEYDOWN and fresh_press
                    and controller.state in (StageState.FAILED, StageState.CLEAR)):
                restart_requested = True
                if event.key == SDLK_r:
                    replay_plan = [house.order_spec for house in delivery_houses]
            continue
        if (event.key==SDLK_RETURN and event.type==SDL_KEYDOWN and fresh_press
                and controller.state==StageState.CLEAR):
            continue_after_clear()
            return
        if controller.state in (StageState.FAILED, StageState.CLEAR):
            continue
        if debug_view.developer_mode and event.key == SDLK_F4:
            if event.type == SDL_KEYDOWN and fresh_press:
                complete_all_deliveries()
            continue
        if event.key == SDLK_F2:
            if debug_view.enabled and event.type == SDL_KEYDOWN and fresh_press:
                contact_obstacles.difference_update(meteor_system.clear())
            continue
        if event.key == SDLK_F3:
            if debug_view.enabled and event.type == SDL_KEYDOWN and fresh_press:
                meteor_system.toggle_tool()
            continue
        if event.type == SDL_KEYDOWN and event.key == ord('e') and fresh_press:
            if current_delivery_target() is not None and nearby_offer() is not None:
                delivery_requested = delivery_requested or event.key
            continue
        if event.type == SDL_KEYDOWN and event.key == SDLK_SPACE:
            # 구역 밖에서도 눌림을 기록해, 유지한 채 진입하는 입력을 배제한다.
            if not space_pressed:
                space_pressed = True
                delivery_requested = delivery_requested or SDLK_SPACE
        elif event.type == SDL_KEYUP and event.key == SDLK_SPACE:
            space_pressed = False
        if event.type in (SDL_KEYDOWN, SDL_KEYUP):
            motorcycle.handle_event(event)
    if restart_requested:
        # 남은 이벤트까지 소비한 뒤 재구성한다. 유지 중인 키는 해제 후 다시 눌러야 한다.
        previous_held_keys = held_keys.copy()
        finish()
        init(order_plan=replay_plan)
        held_keys.update(previous_held_keys)
        blocked_keys.update(previous_held_keys)
        restart_frame = True
        print('[다시 시작] 화물 수령 대기')


def complete_all_deliveries():
    """F4 치트: 현재 단계의 모든 수령 화물을 현재 시간·내구도로 한 번씩 정산한다."""
    global total_revenue
    if not controller.can_deliver():
        if controller.state == StageState.WAITING:
            print('[전체 배송 치트] 배달소에서 Space로 화물을 수령한 뒤 F4를 누르세요.')
        return
    completed = 0
    for house in delivery_houses:
        bounds = house.get_zone_bounds()
        if bounds is None:
            continue
        left, bottom, right, top = bounds
        if house.try_deliver((left + right) / 2, (bottom + top) / 2,
                             motorcycle.cargo_list, controller.elapsed_time):
            total_revenue += house.reward
            cargo_debug_text.record_delivery_success(house)
            completed += 1
    controller.evaluate(delivery_houses, total_revenue, motorcycle.cargo_list)
    meteor_system.sync_stage(controller.state)
    print(f'[전체 배송 치트] 신규={completed}개, '
          f'전체={sum(h.delivered for h in delivery_houses)}/{len(delivery_houses)}개, '
          f'누적 수익={total_revenue}원')


def update():
    global delivery_requested, restart_frame
    if restart_frame:
        # 리소스 재초기화에 걸린 시간을 새 플레이의 이동에 적용하지 않는다.
        restart_frame = False
        delivery_requested = False
        return
    if paused:
        delivery_requested = False
        return
    feedback_dt = game_framework.frame_time
    if controller.state == StageState.RETURNING and isfinite(feedback_dt):
        cargo_debug_text.return_notice_remaining -= max(0.0, feedback_dt)
    cargo_debug_text.update_delivery_feedback(
        max(0.0, feedback_dt) if isfinite(feedback_dt) else 0.0)
    if controller.state in (StageState.FAILED, StageState.CLEAR):
        delivery_requested = False
        meteor_system.sync_stage(controller.state)
        meteor_notices.sync(meteor_system, controller.state)
        return

    frame_request = delivery_requested
    delivery_requested = False
    raw_dt = game_framework.frame_time
    frame_dt = min(MAX_FRAME_TIME, max(0.0, raw_dt)) if isfinite(raw_dt) else 0.0
    if stage_intro is not None and stage_intro.image is not None:
        stage_intro.update(frame_dt)
    if raw_dt > MAX_FRAME_TIME and debug_view.enabled:
        print(f'[시간 보정] 실제 프레임={raw_dt:.3f}초, 적용={frame_dt:.3f}초, 초과 구간은 정지 취급')
    steps = max(1, ceil(frame_dt / MAX_STEP_TIME))
    step_dt = frame_dt / steps
    delivery_at_frame_start = controller.state == StageState.DELIVERING
    elapsed_at_frame_start = controller.elapsed_time
    collision_applied = False
    try:
        for index in range(steps):
            game_framework.frame_time = step_dt
            # 분할 누적으로 제한시간 경계가 달라지지 않게 같은 프레임 시작점에서 계산.
            elapsed_in_frame = frame_dt if index == steps - 1 else frame_dt * (index + 1) / steps
            delivery_time = (elapsed_at_frame_start + elapsed_in_frame
                             if delivery_at_frame_start else None)
            collision_applied = _simulate_step(
                step_dt, frame_request if index == steps - 1 else False, delivery_time, collision_applied)
            if controller.state in (StageState.FAILED, StageState.CLEAR):
                break
    finally:
        game_framework.frame_time = raw_dt

    # 마지막 배송·성공·실패·복귀까지 판정한 뒤에만 새 묶음을 만든다.
    # 이번에 생성된 예고에는 이미 소비한 프레임 시간을 다시 적용하지 않는다.
    camera.follow(motorcycle.x, motorcycle.y)
    meteor_system.spawn_due_wave(
        motorcycle, meteor_buildings(), delivery_available=controller.can_deliver())
    meteor_notices.sync(meteor_system, controller.state)


def meteor_buildings():
    """운석 배치/착지에는 교통의 현재 외접 영역도 포함한다. 정적 경로 캐시는 유지한다."""
    return (*static_colliders, *(traffic_ai.meteor_obstacles if traffic_ai is not None else ()))


def _simulate_step(step_dt, delivery_input, delivery_time, collision_applied):
    """기존 사건 → 주행·손상 → 프레임 말 입력·정산 → 진행 판정을 수행한다."""
    global total_revenue
    camera.shake_remaining = max(0.0, camera.shake_remaining - step_dt)
    if delivery_time is None:
        controller.advance_time(step_dt)
    elif controller.state == StageState.DELIVERING:
        controller.elapsed_time = delivery_time
    meteor_system.sync_stage(controller.state)
    # 자동·수동 운석 모두 시뮬레이션 시간을 따르며 정지·결과에서는 갱신하지 않는다.
    expired_craters = meteor_system.update(
        game_framework.frame_time, motorcycle, meteor_buildings(),
        apply_damage=controller.state == StageState.DELIVERING)
    contact_obstacles.difference_update(expired_craters)
    if meteor_system.damaged_cargo:
        controller.meteor_damage = True
    # 착지 접촉을 미리 소비하여 일반 충돌 피해와 중복되지 않게 한다.
    contact_obstacles.update(meteor_system.landing_contacts)
    previous_x, previous_y = motorcycle.x, motorcycle.y
    previous_speed = motorcycle.speed
    game_world.update()
    # 충돌 감속을 제외한 조작·자연 감속에 의한 빠르기 감소만 판단한다.
    is_decelerating = abs(motorcycle.speed) < abs(previous_speed)
    dynamic_hits, dynamic_impact = set(), 0.0
    if traffic_ai is not None:
        traffic_ai.advance(step_dt, static_colliders, (*meteor_system.obstacles, *meteor_system.meteors),
                           (previous_x, previous_y), (motorcycle.x, motorcycle.y),
                           motorcycle.collision_radius)
        motorcycle.x, motorcycle.y, dynamic_hits, dynamic_impact = traffic_ai.clip_player_motion(
            (previous_x, previous_y), (motorcycle.x, motorcycle.y), motorcycle.collision_radius)
    clipped_target = (motorcycle.x, motorcycle.y)
    motorcycle.x, motorcycle.y, hits, contacts = move_circle(
        previous_x, previous_y, motorcycle.x, motorcycle.y,
        motorcycle.collision_radius,
        (*static_colliders, *meteor_system.obstacles,
         *(traffic_ai.obstacles if traffic_ai is not None else ())),
        world_size=current_stage.world_size,
    )
    # 정적 벽이 먼저 가로막은 경우 먼 NPC와의 예상 접촉을 피해로 세지 않는다.
    if abs(motorcycle.x-clipped_target[0]) + abs(motorcycle.y-clipped_target[1]) < 0.01:
        hits.update(dynamic_hits)
    motorcycle.tire_trail.advance(motorcycle, step_dt, previous_speed,
                                  hypot(motorcycle.x - previous_x, motorcycle.y - previous_y))
    collided = bool(hits) or meteor_system.landed_on_player
    fresh_contacts = meteor_system.suppress_crater_contacts(hits - contact_obstacles)
    if (fresh_contacts and not collision_applied) or meteor_system.landed_on_player:
        if controller.combo >= 2:
            cargo_debug_text.combo_break_time = 1.2
        controller.register_impact()
        cargo_debug_text.burst(motorcycle, 'impact')
    if fresh_contacts and not collision_applied:
        # 직접 피해는 충돌 감속 전 속도로 화물마다 한 번만 계산한다.
        impact_speed = motorcycle.speed
        if traffic_ai is not None and fresh_contacts.intersection(v.obstacle_id for v in traffic_ai.actors):
            impact_speed = max(abs(impact_speed), dynamic_impact)
        if controller.state == StageState.DELIVERING:
            before = sum(c.current_durability for c in motorcycle.cargo_list)
            for cargo in motorcycle.cargo_list:
                cargo.apply_collision_damage(impact_speed)
            lost = before - sum(c.current_durability for c in motorcycle.cargo_list)
            if lost > 0:
                if any(o.obstacle_id in fresh_contacts for o in meteor_system.obstacles):
                    controller.meteor_damage = True
                cargo_debug_text.pop_feedback(f'총 내구 -{lost:.1f}', (255, 155, 119), motorcycle)
        camera.shake(4.0)
        # 같은 프레임에 여러 장애물을 처음 접촉해도 감속은 한 번만 적용한다.
        motorcycle.apply_collision_slowdown()
        collision_applied = True
        if debug_view.enabled:
            print(f'[새 충돌] 장애물 ID={sorted(fresh_contacts)}, '
                  f'충돌 속도={impact_speed:.2f}, 감속 후={motorcycle.speed:.2f}')
    # 이미 충돌한 장애물은 실제로 떨어질 때까지 접촉 상태를 유지한다.
    contact_obstacles.update(hits)
    contact_obstacles.intersection_update(contacts)
    # 이동·충돌 후 속도를 사용해 화물을 프레임당 한 번만 갱신한다.
    if controller.state == StageState.DELIVERING:
        for cargo in motorcycle.cargo_list:
            cargo.update_shake(
                motorcycle.speed, motorcycle.turn_input, game_framework.frame_time,
                is_decelerating=is_decelerating, collided=collided,
                shake_increase_multiplier=motorcycle.cargo_shake_multiplier,
            )
            cargo.apply_shake_damage(game_framework.frame_time)
    # 운석 밀어내기 이후 실제 주행 경로만 판정하고 벌금까지 반영해 배송·목표를 정산한다.
    total_revenue -= traffic_penalties.update(
        step_dt, (previous_x, previous_y), motorcycle, controller.can_deliver())
    # 입력은 이번 프레임의 이동·충돌·손상 결과로 판정하고, 실패해도 소비한다.
    if delivery_input:
        was_delivering = controller.state == StageState.DELIVERING
        if delivery_input == SDLK_SPACE and controller.state == StageState.WAITING and in_pickup_zone():
            motorcycle.cargo_list.extend(
                Cargo(h.cargo_id, cargo_type=h.cargo_type)
                for h in delivery_houses if h.accepted_at is not None)
            if controller.start_delivery():
                meteor_system.sync_stage(controller.state)
            print(f'[화물 수령 완료] 적재={len(motorcycle.cargo_list)}개, 배송 시작')
        house = current_delivery_target() if was_delivering else None
        offer = nearby_offer() if was_delivering else None
        if delivery_input == ord('e'):
            offer = offer if house is not None else None
            house = None
        elif house is not None:
            offer = None
        if offer and offer.accept(controller.elapsed_time):
            motorcycle.cargo_list.append(Cargo(offer.cargo_id, cargo_type=offer.cargo_type))
        if house is not None and house.try_deliver(
                motorcycle.x, motorcycle.y, motorcycle.cargo_list, controller.elapsed_time):
            # 선택한 한 집만 완료·정산한다. 완료된 집은 다음 선택에서 제외한다.
            cargo = next(c for c in motorcycle.cargo_list if c.cargo_id == house.cargo_id)
            previous_combo = controller.combo
            bonus = controller.score_delivery(house, cargo)
            if previous_combo >= 2 and not controller.combo:
                cargo_debug_text.combo_break_time = 1.2
            total_revenue += house.reward
            cargo_debug_text.record_delivery_success(house, controller.combo, bonus)
            awards = book.check(current_stage.stage_id, controller, delivery_houses)
            controller.new_achievements.extend(awards)
            if awards:
                cargo_debug_text.delivery_feedback.appendleft('도전 과제 달성 · ' + ' / '.join(awards))
                cargo_debug_text.feedback_remaining = 3.0
            cargo_debug_text.burst(motorcycle, 'coin')
            text = f'+{house.reward:,}원'
            if controller.combo:
                text = f'PERFECT ×{controller.combo}  {text}'
            cargo_debug_text.pop_feedback(text, (255, 215, 100) if controller.combo else (161, 247, 179), motorcycle)
            camera.shake(2.0)
            print(
                f'[배송 완료] 배송지={house.house_id}, 화물={house.cargo_id}, '
                f'경과시간={controller.elapsed_time:.3f}초, '
                f'고객 기분={house.delivered_mood}, 보상={house.reward}원, '
                f'누적 수익={total_revenue}원'
            )
    previous_state = controller.state
    controller.evaluate(delivery_houses, total_revenue, motorcycle.cargo_list)
    if controller.state != previous_state:
        print(f'[진행 상태] {controller.state.value}'
              + (f': {controller.failure_reason}' if controller.failure_reason else ''))
    # 이동·충돌과 배송 상태 판정 후, 복귀 중일 때만 중심 좌표로 도착을 판정한다.
    if controller.check_return(motorcycle.x, motorcycle.y, pickup_bounds):
        controller.new_achievements.extend(book.check(
            current_stage.stage_id, controller, delivery_houses,
            grade=controller.grade(total_revenue), violations=traffic_penalties.violation_count))
        record_clear(current_stage.stage_id, motorcycle.motorcycle_id, total_revenue,
                     max(0, controller.time_limit - controller.elapsed_time))
        unlock_next_stage(current_stage)
        completed = sum(house.delivered for house in delivery_houses)
        print(f'[STAGE CLEAR] 배송={completed}/{len(delivery_houses)}, '
              f'최종 수익={total_revenue}원, 목표={controller.target_revenue}원')
    meteor_system.sync_stage(controller.state)
    return collision_applied


def draw():
    draw_started = perf_counter()
    clear_canvas()
    game_world.render()
    if traffic_ai is not None:
        traffic_ai.road_map.evening.draw_lights(motorcycle, traffic_ai, weather.elapsed)
    weather.draw_air()
    label_reserved = [
        (camera.viewport_left, get_canvas_height() - 78,
         camera.viewport_left + camera.viewport_width, get_canvas_height()),
        minimap.overlay_bounds(),
    ]
    player_sx, player_sy = camera.world_to_screen(motorcycle.x, motorcycle.y)
    player_margin = motorcycle.collision_radius + 12
    label_reserved.append((player_sx - player_margin, player_sy - player_margin,
                           player_sx + player_margin, player_sy + player_margin))
    if debug_view.enabled:
        label_reserved.extend(((12, 158, camera.viewport_width - 12, 267),
                               (12, 280, 680, get_canvas_height() - 78)))
    if controller.state in (StageState.FAILED, StageState.CLEAR):
        label_reserved.append((0, 0, camera.viewport_width, get_canvas_height()))
    meteor_system.draw(camera, cargo_debug_text.font, debug_view.enabled, label_reserved)
    target = current_delivery_target()
    visible_delivery_houses = delivery_houses if controller.state != StageState.WAITING else ()
    for house in visible_delivery_houses:
        if house.accepted_at is None:
            continue
        bounds = house.get_zone_bounds()
        if bounds is None:
            continue
        left, bottom, right, top = bounds
        screen_left, screen_top = camera.world_to_screen(left, top)
        cargo_debug_text.draw_house_label(house, round(screen_left), round(screen_top) + 8)
    # 조작 안내는 공통 배너로 모아 고객 느낌표와 중복되는 차체 위 표시를 피한다.
    notice_obstacles = [minimap.overlay_bounds(),
                        (player_sx - player_margin, player_sy - player_margin,
                         player_sx + player_margin, player_sy + player_margin)]
    for decoration in game_world.world[game_world.BACKGROUND]:
        if isinstance(decoration, ZoneMarkers):
            notice_obstacles.extend(decoration.notice_bounds())
    for house in visible_delivery_houses:
        if house.accepted_at is None:
            if controller.can_deliver():
                sign = cargo_debug_text.draw_market_sign(house, camera)
                if sign is not None:
                    notice_obstacles.append(sign)
            continue
        bounds = house.get_zone_bounds()
        if bounds is not None:
            lx, ly = camera.world_to_screen(bounds[0], bounds[3])
            text = f'{house.label} 완료' if house.delivered else house.label
            notice_obstacles.append((lx - 2, ly - 6, lx + len(text) * 18 + 4, ly + 22))
    if debug_view.enabled:
        notice_obstacles.extend(((12, 158, camera.viewport_width - 12, 267),
                                 (12, 280, 680, get_canvas_height() - 78)))
    if controller.state == StageState.CLEAR:
        notice_obstacles.append((270, 206, camera.viewport_width - 270, 620))
        if controller.new_achievements:
            notice_obstacles.append((18, 560 - 32*len(controller.new_achievements), 250, 620))
    cargo_debug_text.begin_notices(notice_obstacles)
    diagnostics = traffic_penalties.diagnostics(motorcycle) if debug_view.enabled else ()
    controller.navigation = None
    if controller.state in (StageState.DELIVERING, StageState.RETURNING):
        controller.navigation = navigation_target(
            delivery_houses, motorcycle.x, motorcycle.y,
            pickup_bounds if controller.state == StageState.RETURNING else None, controller.elapsed_time)
    cargo_debug_text.draw(motorcycle.cargo_list, total_revenue, delivery_houses, controller,
                          traffic_diagnostics=diagnostics)
    cargo_debug_text.draw_floating(camera)
    offer = nearby_offer()
    if offer:
        cargo_debug_text.draw_offer_hint(offer, target)
    else:
        cargo_debug_text.draw_delivery_hint(target)
    cargo_debug_text.draw_pickup_hint(controller.state == StageState.WAITING and in_pickup_zone())
    if controller.state == StageState.CLEAR:
        cargo_debug_text.draw_clear_result(delivery_houses, total_revenue, controller,
                                           next_stage=get_next_stage(current_stage), fines=traffic_penalties.total_fines)
    if controller.state == StageState.CLEAR:
        cargo_debug_text.draw_restart_hint()
    minimap.draw(motorcycle, visible_delivery_houses, meteor_system,
                 returning=controller.state == StageState.RETURNING, offers_open=controller.can_deliver())
    meteor_notices.draw(controller, meteor_system, minimap)
    if debug_view.enabled:
        meteor_system.draw_help(camera, cargo_debug_text.font)
    cargo_debug_text.draw_signal_penalty(traffic_penalties)
    if not paused:
        cargo_debug_text.draw_notices()
        if stage_intro is not None and controller.state == StageState.WAITING:
            stage_intro.draw()
    if paused:
        cargo_debug_text.draw_pause_menu(pause_selection)
    present_started = perf_counter()
    update_canvas()
    game_framework.record_render_times(present_started - draw_started, perf_counter() - present_started)


def in_pickup_zone():
    left, bottom, right, top = pickup_bounds
    return left <= motorcycle.x <= right and bottom <= motorcycle.y <= top


def is_delivery_time_available():
    # 표시용 반올림·0 하한 대신 갱신된 실제 경과시간으로 경계를 비교한다.
    return controller.can_deliver()


def current_delivery_target():
    if not is_delivery_time_available():
        return None
    return select_delivery_target(
        delivery_houses, motorcycle.cargo_list, motorcycle.x, motorcycle.y,
    )


def set_paused(value):
    global paused, pause_selection, delivery_requested, space_pressed, restart_frame
    paused = value
    delivery_requested = False
    space_pressed = False
    motorcycle.pressed_keys.clear()
    meteor_system.set_paused(value)
    meteor_notices.set_paused(value)
    if value:
        pause_selection = 0
    else:
        # 메뉴에서 유지한 주행·배달 키는 해제 후 다시 눌러야 적용한다.
        blocked_keys.update(held_keys)
        restart_frame = True


def activate_pause_selection():
    if pause_selection == 0:
        set_paused(False)
    elif pause_selection == 1:
        return True
    else:
        from game.modes import stage_select_mode

        select_stage(current_stage.stage_id)
        game_framework.change_mode(stage_select_mode)
    return False
