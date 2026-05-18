"""Entry point for the AI Smart Traffic Control System."""

import random
import sys
from collections import deque
from pathlib import Path

import pygame

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:
    from smart_traffic_system import config
    from smart_traffic_system.controllers.ai_engine import AIEngine
    from smart_traffic_system.controllers.traffic_controller import TrafficController
    from smart_traffic_system.detection.detection_simulator import (
        detect_accident_event,
        detect_pedestrian,
    )
    from smart_traffic_system.models.pedestrian import PedestrianAgent
    from smart_traffic_system.simulation.spawner import spawn_car
    from smart_traffic_system.ui.dashboard import (
        draw_dashboard,
        get_control_button_rects,
    )
    from smart_traffic_system.ui.renderer import draw_environment
except ModuleNotFoundError:
    import config
    from controllers.ai_engine import AIEngine
    from controllers.traffic_controller import TrafficController
    from detection.detection_simulator import detect_accident_event, detect_pedestrian
    from models.pedestrian import PedestrianAgent
    from simulation.spawner import spawn_car
    from ui.dashboard import draw_dashboard, get_control_button_rects
    from ui.renderer import draw_environment

pygame.init()
# Start maximized (use current display info to get resolution if possible, or just default to 1920x1080)
info = pygame.display.Info()
start_w = info.current_w if info.current_w > 800 else config.WIDTH
start_h = info.current_h if info.current_h > 800 else config.HEIGHT
screen = pygame.display.set_mode((start_w, start_h), pygame.RESIZABLE)
pygame.display.set_caption("Smart Traffic System")
config.update_layout(start_w, start_h)
clock = pygame.time.Clock()

# ── Core simulation state ──────────────────────────────────────────────────
cars: list = []
controller = TrafficController()
ai_engine  = AIEngine()

violation_count = 0
violation_alert_frames = 0
accident_active = False
accident_timer = 0
accident_all_red_timer = 0
accident_point = None
blocked_lane = None
accident_pair_cooldowns: dict = {}
pedestrian_cooldown_timer = 0
pedestrian_request_pending = False
pedestrian_agents: list[PedestrianAgent] = []
running = True
sim_speed = 1.0
weather_mode = "CLEAR"
accidents_count = 0
toast_notifications: list = []
right_panel_visible = True
BASE_SPAWN_RATE = config.SPAWN_RATE
BASE_PED_RATE   = config.PEDESTRIAN_TRIGGER_RATE

# ── AI bookkeeping ─────────────────────────────────────────────────────────
# Rolling average queues for GA optimizer (updated each tick)
_queue_history: dict[str, deque] = {a: deque(maxlen=300) for a in ("N", "S", "E", "W")}
# Per-direction accumulated waiting frames (used by Fuzzy & QL)
_waiting_frames: dict[str, int] = {"N": 0, "S": 0, "E": 0, "W": 0}
# Cars-on-screen count last tick (for reward: delta = throughput proxy)
_cars_last_tick: int = 0
_violations_this_tick: int = 0
# Whether the GA has been run at least once (run on first scenario change)
_ga_due: bool = True
# AI stats cache for dashboard
_ai_stats: dict = ai_engine.get_stats()


# ══════════════════════════════════════════════════════════════════════════════
#  HELPER FUNCTIONS
# ══════════════════════════════════════════════════════════════════════════════

def add_toast(message: str, level: str = "info", duration_frames: int = 210) -> None:
    toast_notifications.append({"msg": message, "level": level, "ttl": duration_frames})


def draw_toasts(surface) -> None:
    font = pygame.font.Font(None, 28)
    x    = config.WIDTH - 300
    y0   = 78
    for idx, toast in enumerate(toast_notifications[-4:]):
        y    = y0 + idx * 48
        card = pygame.Surface((280, 38), pygame.SRCALPHA)
        card.fill((16, 24, 44, 220))
        surface.blit(card, (x, y))
        edge = {
            "warn":    (255, 124, 110),
            "success": (70,  236, 160),
        }.get(toast["level"], (118, 178, 255))
        pygame.draw.rect(surface, edge, (x, y, 280, 38), 2, border_radius=7)
        txt = font.render(toast["msg"], True, (234, 244, 255))
        surface.blit(txt, (x + 10, y + 9))


def prune_cars(cars_list: list) -> list:
    kept = []
    for c in cars_list:
        if c.direction == "down"  and c.y > config.HEIGHT + 30:  continue
        if c.direction == "up"    and c.y + c.h < -30:           continue
        if c.direction == "right" and c.x > config.WIDTH + 30:   continue
        if c.direction == "left"  and c.x + c.w < -30:           continue
        kept.append(c)
    return kept


def intersection_is_clear(cars_list: list) -> bool:
    for c in cars_list:
        if (
            c.x + c.w > config.INTERSECTION_LEFT
            and c.x < config.INTERSECTION_RIGHT
            and c.y + c.h > config.INTERSECTION_TOP
            and c.y < config.INTERSECTION_BOTTOM
        ):
            return False
    return True


def queued_cars_before_stop_line(cars_list: list) -> int:
    return sum(queue_lengths(cars_list).values())


def emergency_active(cars_list: list) -> bool:
    return any(c.is_emergency for c in cars_list)


def approach_for_direction(direction: str) -> str:
    return {"down": "N", "up": "S", "right": "W", "left": "E"}[direction]


def queue_lengths(cars_list: list) -> dict[str, int]:
    out = {"N": 0, "S": 0, "E": 0, "W": 0}
    for c in cars_list:
        if   c.direction == "down"  and c.y + c.h < config.STOP_LINE_Y:       out["N"] += 1
        elif c.direction == "up"    and c.y > config.STOP_LINE_SOUTH_Y:        out["S"] += 1
        elif c.direction == "right" and c.x + c.w < config.STOP_LINE_X:       out["W"] += 1
        elif c.direction == "left"  and c.x > config.STOP_LINE_EAST_X:        out["E"] += 1
    return out


def _avg_queues() -> dict[str, float]:
    """Return per-approach rolling-average queue lengths for the GA."""
    return {
        a: (sum(_queue_history[a]) / len(_queue_history[a]) if _queue_history[a] else 0.0)
        for a in ("N", "S", "E", "W")
    }


def _spawn_pedestrian_agents() -> list[PedestrianAgent]:
    """Create a group of pedestrian agents on 2-4 crosswalks."""
    agents: list[PedestrianAgent] = []
    crosswalks = random.sample(["N", "S", "E", "W"], k=random.randint(2, 4))
    for cw in crosswalks:
        count = random.randint(1, 3)
        for i in range(count):
            agents.append(PedestrianAgent(cw, delay=i * 12))
    return agents


def _do_scenario_reset(mode: str) -> None:
    """Trigger a GA re-optimise and flush episode counters on scenario change."""
    global _ga_due
    _ga_due = True
    ai_engine.reset_episode()
    add_toast(f"GA optimizer queued for {mode}", "info")


# ══════════════════════════════════════════════════════════════════════════════
#  MAIN LOOP
# ══════════════════════════════════════════════════════════════════════════════

while True:
    # ── Cooldown maintenance ───────────────────────────────────────────────
    for toast in toast_notifications:
        toast["ttl"] -= 1
    toast_notifications = [t for t in toast_notifications if t["ttl"] > 0]

    if violation_alert_frames > 0:
        violation_alert_frames -= 1
    if pedestrian_cooldown_timer > 0:
        pedestrian_cooldown_timer -= 1

    for k in list(accident_pair_cooldowns):
        accident_pair_cooldowns[k] -= 1
    expired_pairs = [k for k, v in accident_pair_cooldowns.items() if v <= 0]
    for k in expired_pairs:
        del accident_pair_cooldowns[k]

    # ── Event handling ─────────────────────────────────────────────────────
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            pygame.quit()
            sys.exit()
        if event.type == pygame.VIDEORESIZE:
            config.update_layout(event.w, event.h)
            screen = pygame.display.set_mode((event.w, event.h), pygame.RESIZABLE)
            cars.clear()  # Clear cars to prevent layout glitching/teleportation
            pedestrian_agents.clear()
            add_toast("Layout updated", "info")
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_p:
                pedestrian_request_pending = True
                add_toast("Pedestrian crossing requested", "info")
            elif event.key == pygame.K_SPACE:
                running = not running
                add_toast("Simulation resumed" if running else "Simulation paused", "info")
            elif event.key == pygame.K_TAB:
                right_panel_visible = not right_panel_visible
                add_toast(
                    "Analytics panel shown" if right_panel_visible else "Analytics panel hidden",
                    "info",
                )

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for action, rect in get_control_button_rects().items():
                if not rect.collidepoint(event.pos):
                    continue
                if action == "start":
                    running = True
                    add_toast("Simulation running", "success")
                elif action == "pause":
                    running = False
                    add_toast("Simulation paused", "warn")
                elif action == "reset":
                    cars = []
                    pedestrian_agents = []
                    controller = TrafficController()
                    violation_count = 0
                    violation_alert_frames = 0
                    accident_active = False
                    accident_timer = accident_all_red_timer = 0
                    accident_point = blocked_lane = None
                    pedestrian_request_pending = False
                    accidents_count = 0
                    config.SPAWN_RATE = BASE_SPAWN_RATE
                    config.PEDESTRIAN_TRIGGER_RATE = BASE_PED_RATE
                    config.WEATHER_SPEED_FACTOR = 1.0
                    sim_speed = 1.0
                    weather_mode = "CLEAR"
                    for q in _queue_history.values():
                        q.clear()
                    _waiting_frames.update({"N": 0, "S": 0, "E": 0, "W": 0})
                    _do_scenario_reset("CLEAR")
                    add_toast("Scenario reset complete", "success")
                elif action == "rush":
                    config.SPAWN_RATE = min(0.08, BASE_SPAWN_RATE * 2.8)
                    config.WEATHER_SPEED_FACTOR = 1.0
                    sim_speed = 1.3
                    weather_mode = "RUSH"
                    _do_scenario_reset("RUSH HOUR")
                    add_toast("Rush hour mode enabled", "warn")
                elif action == "emergency":
                    config.SPAWN_RATE = min(0.09, BASE_SPAWN_RATE * 2.0)
                    config.WEATHER_SPEED_FACTOR = 0.85
                    sim_speed = 1.15
                    weather_mode = "EMERGENCY"
                    _do_scenario_reset("EMERGENCY")
                    add_toast("Emergency mode active", "warn")
                elif action == "accident":
                    accident_active = True
                    accident_timer = config.ACCIDENT_ACTIVE_TIME
                    accident_all_red_timer = config.ACCIDENT_ALL_RED_TIME
                    accident_point = (
                        (config.INTERSECTION_LEFT + config.INTERSECTION_RIGHT) // 2,
                        (config.INTERSECTION_TOP + config.INTERSECTION_BOTTOM) // 2,
                    )
                    blocked_lane = None
                    accidents_count += 1
                    add_toast("Accident test triggered", "warn")
                elif action == "pedestrian":
                    config.PEDESTRIAN_TRIGGER_RATE = min(0.02, BASE_PED_RATE * 4.0)
                    weather_mode = "PEDESTRIAN HEAVY"
                    add_toast("Pedestrian-heavy scenario active", "info")
                elif action == "normal":
                    config.SPAWN_RATE = BASE_SPAWN_RATE
                    config.PEDESTRIAN_TRIGGER_RATE = BASE_PED_RATE
                    config.WEATHER_SPEED_FACTOR = 1.0
                    sim_speed = 1.0
                    weather_mode = "CLEAR"
                    _do_scenario_reset("NORMAL")
                    add_toast("Normal mode restored", "success")

    # ── Simulation step(s) ─────────────────────────────────────────────────
    logic_steps = 1 if not running else max(1, int(round(sim_speed)))
    for _ in range(logic_steps):
        if not running:
            break

        _violations_this_tick = 0

        new_car = spawn_car()
        if new_car:
            cars.append(new_car)
            if new_car.is_emergency:
                add_toast("Emergency vehicle detected", "warn")

        pedestrian_requested = detect_pedestrian()
        if pedestrian_requested:
            pedestrian_request_pending = True

        if not accident_active:
            accident_event = detect_accident_event(cars)
            if accident_event and accident_event["pair_key"] not in accident_pair_cooldowns:
                accident_active = True
                accident_timer = config.ACCIDENT_ACTIVE_TIME
                accident_all_red_timer = config.ACCIDENT_ALL_RED_TIME
                accident_point = accident_event["point"]
                blocked_lane = accident_event["affected_lane"]
                accident_pair_cooldowns[accident_event["pair_key"]] = (
                    config.ACCIDENT_RETRIGGER_COOLDOWN
                )
                accidents_count += 1
                add_toast("Accident reported", "warn")

        if accident_active:
            accident_timer -= 1
            if accident_all_red_timer > 0:
                accident_all_red_timer -= 1
            if accident_timer <= 0:
                accident_active = False
                accident_point = blocked_lane = None

        if pedestrian_request_pending and pedestrian_cooldown_timer <= 0:
            high_queue = (
                queued_cars_before_stop_line(cars) >= config.PEDESTRIAN_QUEUE_DELAY_THRESHOLD
            )
            busy_phase = controller.phase_timer > config.PEDESTRIAN_BUSY_PHASE_BUFFER
            if (
                not emergency_active(cars)
                and intersection_is_clear(cars)
                and not (high_queue and busy_phase)
            ):
                controller.request_pedestrian_crossing()
                pedestrian_request_pending = False
                add_toast("Pedestrian crossing active", "info")

        was_ped_active = controller.pedestrian_crossing_active

        queues = queue_lengths(cars)

        # ── Update queue history for GA ────────────────────────────────────
        for a in ("N", "S", "E", "W"):
            _queue_history[a].append(queues.get(a, 0))

        # ── Run GA if due (scenario just changed) ─────────────────────────
        if _ga_due and len(_queue_history["N"]) >= 10:
            ai_engine.run_ga(_avg_queues())
            _ga_due = False

        # ── Update waiting-frames per approach ────────────────────────────
        for approach in ("N", "S", "E", "W"):
            if approach == controller._active_approach and controller.current_signal.endswith("_GREEN"):
                _waiting_frames[approach] = 0
            elif queues.get(approach, 0) > 0:
                _waiting_frames[approach] += 1

        # ── Emergency vehicle detection ────────────────────────────────────
        emergency_approach = None
        for c in cars:
            if c.is_emergency:
                emergency_approach = approach_for_direction(c.direction)
                break

        # ── AI Engine: decide next approach and fuzzy extension ───────────
        # (Only used when no hard override is active)
        is_hard_override = (
            accident_active and accident_all_red_timer > 0
        ) or emergency_approach is not None

        if not is_hard_override and not controller.pedestrian_crossing_active:
            ai_approach, fuzzy_ext = ai_engine.decide(
                queues,
                _waiting_frames,
                controller._active_approach,
            )
            # Inject AI decision into the traffic controller when it's about
            # to choose the next phase (at or near phase_timer == 0).
            # The controller uses emergency_approach for hard overrides;
            # we pass the AI recommendation as emergency_approach substitute
            # only when the controller is ready to transition.
            if controller.phase_timer <= 0 or controller.current_signal == "ALL_RED":
                _ai_emergency = ai_approach   # QL recommendation
            else:
                _ai_emergency = None
        else:
            ai_approach  = controller._active_approach
            fuzzy_ext    = 0
            _ai_emergency = emergency_approach  # real emergency vehicle

        # ── Fuzzy extension: extend phase timer if AI says so ─────────────
        # Applied only when we're in a stable green phase with time left.
        if (
            not is_hard_override
            and controller.current_signal.endswith("_GREEN")
            and controller.phase_timer == 1          # about to expire
            and fuzzy_ext > 0
            and controller._green_elapsed < config.MAX_GREEN_TIME
        ):
            controller.phase_timer += fuzzy_ext

        # ── Tick the controller ───────────────────────────────────────────
        controller.tick(
            queues,
            emergency_approach=_ai_emergency,
            force_all_red=accident_active and accident_all_red_timer > 0,
        )
        is_ped_active = controller.pedestrian_crossing_active

        # Spawn animated pedestrian agents when the crossing phase begins
        if not was_ped_active and is_ped_active:
            pedestrian_agents = _spawn_pedestrian_agents()

        # Update pedestrian agent positions; keep agents alive briefly after phase ends
        if pedestrian_agents:
            for agent in pedestrian_agents:
                agent.update()
            pedestrian_agents = [a for a in pedestrian_agents if not a.done]

        cars_before = len(cars)
        for car in cars:
            if car.move(
                controller.current_signal,
                cars,
                blocked_lane=blocked_lane if accident_active else None,
            ):
                violation_count += 1
                _violations_this_tick += 1
                violation_alert_frames = 120
                add_toast("Red light violation", "warn")

        cars = prune_cars(cars)
        cars_after = len(cars)

        # ── Q-Learning reward & update ────────────────────────────────────
        queues_next    = queue_lengths(cars)
        cars_cleared   = max(0, cars_before - cars_after)   # proxy for throughput
        ai_engine.learn(
            queues_next,
            cars_cleared=cars_cleared,
            violations=_violations_this_tick,
            accident=accident_active,
        )

        _cars_last_tick = len(cars)

        if was_ped_active and not is_ped_active:
            pedestrian_cooldown_timer = config.PEDESTRIAN_REQUEST_COOLDOWN

        # ── Cache AI stats every tick ─────────────────────────────────────
        _ai_stats = ai_engine.get_stats()

    # ── Rendering ──────────────────────────────────────────────────────────
    draw_environment(
        screen,
        controller.current_signal,
        controller.phase_timer,
        accident_point=accident_point if accident_active else None,
        pedestrian_crossing_active=controller.pedestrian_crossing_active,
        pedestrian_agents=pedestrian_agents,
    )

    for car in cars:
        car.draw(screen)

    draw_dashboard(
        screen,
        cars,
        controller.current_signal,
        queue_lengths=queue_lengths(cars),
        sim_speed=sim_speed,
        running=running,
        weather_mode=weather_mode,
        accidents_count=accidents_count,
        ai_mode=_ai_stats.get("mode", "ALL"),
        violation_count=violation_count,
        violation_alert_frames=violation_alert_frames,
        pedestrian_crossing_active=controller.pedestrian_crossing_active,
        accident_active=accident_active,
        pedestrian_request_waiting=pedestrian_request_pending,
        panel_visible=right_panel_visible,
        ai_stats=_ai_stats,
    )
    draw_toasts(screen)

    pygame.display.update()
    clock.tick(60)
