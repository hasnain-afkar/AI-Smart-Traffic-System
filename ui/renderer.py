from __future__ import annotations

import math

import pygame

from smart_traffic_system import config

_PHASE_FONT = None
_GRID_SURFACE = None


def _get_phase_font():
    global _PHASE_FONT
    if _PHASE_FONT is None:
        _PHASE_FONT = pygame.font.Font(None, 24)
    return _PHASE_FONT


def _signal_states(
    current_signal: str, pedestrian_crossing_active: bool
) -> dict[str, tuple[bool, bool, bool]]:
    ped_mode = pedestrian_crossing_active or current_signal == "PEDESTRIAN"
    if ped_mode:
        return {k: (True, True, False) for k in ("N", "S", "E", "W")}
    if current_signal in ("ALL_RED", "YELLOW_N", "YELLOW_S", "YELLOW_E", "YELLOW_W"):
        return {k: (True, False, False) for k in ("N", "S", "E", "W")}
    approach_green = {
        "N_GREEN": "N",
        "S_GREEN": "S",
        "E_GREEN": "E",
        "W_GREEN": "W",
    }.get(current_signal)
    states = {}
    for approach in ("N", "S", "E", "W"):
        states[approach] = (approach != approach_green, False, approach == approach_green)
    return states


def draw_environment(
    screen,
    current_signal: str,
    phase_timer: int,
    accident_point: tuple[int, int] | None = None,
    pedestrian_crossing_active: bool = False,
    pedestrian_agents: list | None = None,
) -> None:
    """Draw the road environment, markings, signals, pedestrian agents, and hazards."""
    _draw_background(screen)
    _draw_city_blocks(screen)
    _draw_road_base(screen)

    sl = config.COLORS["stop_line"]
    thick = 3
    pygame.draw.line(
        screen, sl,
        (config.INTERSECTION_LEFT, config.STOP_LINE_Y),
        (config.INTERSECTION_RIGHT, config.STOP_LINE_Y), thick,
    )
    pygame.draw.line(
        screen, sl,
        (config.STOP_LINE_X, config.INTERSECTION_TOP),
        (config.STOP_LINE_X, config.INTERSECTION_BOTTOM), thick,
    )
    pygame.draw.line(
        screen, sl,
        (config.INTERSECTION_LEFT, config.STOP_LINE_SOUTH_Y),
        (config.INTERSECTION_RIGHT, config.STOP_LINE_SOUTH_Y), thick,
    )
    pygame.draw.line(
        screen, sl,
        (config.STOP_LINE_EAST_X, config.INTERSECTION_TOP),
        (config.STOP_LINE_EAST_X, config.INTERSECTION_BOTTOM), thick,
    )

    approach_states = _signal_states(current_signal, pedestrian_crossing_active)

    # Real-world far-side, right-hand-traffic corner placement:
    #   N approach (driving south) → SW corner  (far-side south, driver's right = west)
    #   S approach (driving north) → NE corner  (far-side north, driver's right = east)
    #   W approach (driving east)  → SE corner  (far-side east,  driver's right = south)
    #   E approach (driving west)  → NW corner  (far-side west,  driver's right = north)
    off_x = int(24 * config.SIM_SCALE)
    off_y = int(68 * config.SIM_SCALE)
    _CX_LEFT  = config.INTERSECTION_LEFT  - off_x
    _CX_RIGHT = config.INTERSECTION_RIGHT + off_x
    _CY_TOP   = config.INTERSECTION_TOP - off_y
    _CY_BOT   = config.INTERSECTION_BOTTOM + off_y
    _draw_signal_head(screen, _CX_LEFT,  _CY_TOP, *approach_states["E"], pole_up=False)  # NW
    _draw_signal_head(screen, _CX_RIGHT, _CY_TOP, *approach_states["S"], pole_up=False)  # NE
    _draw_signal_head(screen, _CX_LEFT,  _CY_BOT, *approach_states["N"], pole_up=True)   # SW
    _draw_signal_head(screen, _CX_RIGHT, _CY_BOT, *approach_states["W"], pole_up=True)   # SE

    _draw_lane_dashes(screen)
    _draw_crosswalks(screen)
    _draw_turn_arrows(screen)

    if pedestrian_agents:
        for agent in pedestrian_agents:
            agent.draw(screen)

    _draw_accident_marker(screen, accident_point)

    font = _get_phase_font()
    phase_txt = font.render(f"Signal phase: {phase_timer:03d}", True, (180, 210, 255))
    screen.blit(phase_txt, (14, 10))


def _draw_background(screen) -> None:
    global _GRID_SURFACE
    screen.fill((10, 15, 24))
    if _GRID_SURFACE is None or _GRID_SURFACE.get_size() != (config.WIDTH, config.HEIGHT):
        _GRID_SURFACE = pygame.Surface((config.WIDTH, config.HEIGHT), pygame.SRCALPHA)
        grid_space = int(40 * config.SIM_SCALE)
        for x in range(0, config.WIDTH, grid_space):
            pygame.draw.line(_GRID_SURFACE, (40, 70, 110, 28), (x, 0), (x, config.HEIGHT), 1)
        for y in range(0, config.HEIGHT, grid_space):
            pygame.draw.line(_GRID_SURFACE, (40, 70, 110, 28), (0, y), (config.WIDTH, y), 1)
    screen.blit(_GRID_SURFACE, (0, 0))


def _draw_city_blocks(screen) -> None:
    blocks = (
        pygame.Rect(0, 0, config.INTERSECTION_LEFT - 16, config.INTERSECTION_TOP - 16),
        pygame.Rect(config.INTERSECTION_RIGHT + 16, 0, config.WIDTH - config.INTERSECTION_RIGHT - 16, config.INTERSECTION_TOP - 16),
        pygame.Rect(0, config.INTERSECTION_BOTTOM + 16, config.INTERSECTION_LEFT - 16, config.HEIGHT - config.INTERSECTION_BOTTOM - 16),
        pygame.Rect(config.INTERSECTION_RIGHT + 16, config.INTERSECTION_BOTTOM + 16, config.WIDTH - config.INTERSECTION_RIGHT - 16, config.HEIGHT - config.INTERSECTION_BOTTOM - 16),
    )
    for rect in blocks:
        pygame.draw.rect(screen, (22, 42, 28), rect, border_radius=14)
        pygame.draw.rect(screen, (38, 76, 52), rect, 2, border_radius=14)


def _draw_road_base(screen) -> None:
    v_road = (config.INTERSECTION_LEFT, 0, config.INTERSECTION_RIGHT - config.INTERSECTION_LEFT, config.HEIGHT)
    h_road = (0, config.INTERSECTION_TOP, config.WIDTH, config.INTERSECTION_BOTTOM - config.INTERSECTION_TOP)
    pygame.draw.rect(screen, (36, 40, 49), v_road)
    pygame.draw.rect(screen, (36, 40, 49), h_road)
    pygame.draw.rect(
        screen, (52, 56, 66),
        (config.INTERSECTION_LEFT, config.INTERSECTION_TOP,
         config.INTERSECTION_RIGHT - config.INTERSECTION_LEFT,
         config.INTERSECTION_BOTTOM - config.INTERSECTION_TOP),
        3,
    )


def _draw_lane_dashes(screen) -> None:
    """Render road markings for two-lane bidirectional roads."""
    divider_color = (240, 200, 92)   # yellow solid — centre divide
    inner_color   = (210, 215, 220)  # white dashed — within-direction lane split

    cx = (config.INTERSECTION_LEFT + config.INTERSECTION_RIGHT) // 2  # 400
    cy = (config.INTERSECTION_TOP  + config.INTERSECTION_BOTTOM) // 2  # 400

    # ── Vertical road centre divider (yellow solid) ────────────────────────
    pygame.draw.line(screen, divider_color, (cx, 0), (cx, config.INTERSECTION_TOP - 6), 2)
    pygame.draw.line(screen, divider_color, (cx, config.INTERSECTION_BOTTOM + 6), (cx, config.HEIGHT), 2)

    # ── Horizontal road centre divider (yellow solid) ─────────────────────
    pygame.draw.line(screen, divider_color, (0, cy), (config.INTERSECTION_LEFT - 6, cy), 2)
    pygame.draw.line(screen, divider_color, (config.INTERSECTION_RIGHT + 6, cy), (config.WIDTH, cy), 2)

    # ── Inner-lane dashed white lines (within each direction half) ────────
    # Vertical road: down-direction divider and up-direction divider
    for div_x in (config.LANE_DIV_DOWN, config.LANE_DIV_UP):
        for y in range(0, config.HEIGHT, 22):
            if config.INTERSECTION_TOP - 4 < y < config.INTERSECTION_BOTTOM + 4:
                continue
            pygame.draw.rect(screen, inner_color, (div_x - 1, y, 2, 12))

    # Horizontal road: right-direction divider and left-direction divider
    for div_y in (config.LANE_DIV_RIGHT, config.LANE_DIV_LEFT):
        for x in range(0, config.WIDTH, 22):
            if config.INTERSECTION_LEFT - 4 < x < config.INTERSECTION_RIGHT + 4:
                continue
            pygame.draw.rect(screen, inner_color, (x, div_y - 1, 12, 2))


def _draw_crosswalks(screen) -> None:
    stripe_color = (245, 247, 250)
    stripe = 8
    gap = 8

    y_start = config.CROSSWALK_NORTH_Y0
    y_end   = config.CROSSWALK_NORTH_Y1
    for x in range(config.INTERSECTION_LEFT + 8, config.INTERSECTION_RIGHT - 8, stripe + gap):
        pygame.draw.rect(screen, stripe_color, (x, y_start, stripe, y_end - y_start))

    x_start = config.CROSSWALK_WEST_X0
    x_end   = config.CROSSWALK_WEST_X1
    for y in range(config.INTERSECTION_TOP + 8, config.INTERSECTION_BOTTOM - 8, stripe + gap):
        pygame.draw.rect(screen, stripe_color, (x_start, y, x_end - x_start, stripe))

    y_start = config.CROSSWALK_SOUTH_Y0
    y_end   = config.CROSSWALK_SOUTH_Y1
    for x in range(config.INTERSECTION_LEFT + 8, config.INTERSECTION_RIGHT - 8, stripe + gap):
        pygame.draw.rect(screen, stripe_color, (x, y_start, stripe, y_end - y_start))

    x_start = config.CROSSWALK_EAST_X0
    x_end   = config.CROSSWALK_EAST_X1
    for y in range(config.INTERSECTION_TOP + 8, config.INTERSECTION_BOTTOM - 8, stripe + gap):
        pygame.draw.rect(screen, stripe_color, (x_start, y, x_end - x_start, stripe))


def _draw_signal_head(
    screen,
    cx: int,
    cy: int,
    red_on: bool,
    white_on: bool,
    green_on: bool,
    pole_up: bool = False,
) -> None:
    """Render one signal housing with pole connecting toward the intersection.

    Args:
        pole_up: True for bottom-of-intersection corners (SW, SE); the pole
                 extends upward from the housing top toward the road edge.
                 False for top corners (NW, NE); pole extends downward.
    """
    housing_color = (24, 28, 36)
    pole_color    = (105, 112, 126)
    base_color    = (30,  34,  40)

    r_on  = (255,  76,  94);  r_dim = (88, 34, 44)
    w_on  = (210, 220, 232);  w_dim = (86, 90, 98)
    g_on  = ( 68, 255, 148);  g_dim = (26, 88, 58)

    housing_top = cy - 44
    housing_bot = cy + 46

    if pole_up:
        # Bottom corners: housing hangs below the intersection; pole rises from
        # the housing top to the road edge (INTERSECTION_BOTTOM).
        road_y = config.INTERSECTION_BOTTOM
        pole_h = housing_top - road_y          # positive because housing_top > road_y
        pygame.draw.rect(screen, pole_color, (cx - 3, road_y, 6, pole_h), border_radius=3)
        pygame.draw.circle(screen, base_color, (cx, road_y), 7)
    else:
        # Top corners: housing floats above the intersection; pole drops from the
        # housing bottom to the road edge (INTERSECTION_TOP).
        road_y = config.INTERSECTION_TOP
        pole_h = road_y - housing_bot          # positive because road_y > housing_bot
        pygame.draw.rect(screen, pole_color, (cx - 3, housing_bot, 6, pole_h), border_radius=3)
        pygame.draw.circle(screen, base_color, (cx, road_y), 7)

    # Backplate gives the housing a subtle 3-D shadow rim
    pygame.draw.rect(screen, (70, 78, 92), (cx - 18, cy - 46, 36, 94), border_radius=10)
    pygame.draw.rect(screen, housing_color, (cx - 16, cy - 44, 32, 90), border_radius=8)
    _draw_glow_light(screen, (cx, cy - 24), r_on if red_on else r_dim, red_on)
    _draw_glow_light(screen, (cx, cy),      w_on if white_on else w_dim, white_on)
    _draw_glow_light(screen, (cx, cy + 24), g_on if green_on else g_dim, green_on)


def _draw_glow_light(screen, center: tuple[int, int], color: tuple, is_on: bool) -> None:
    cx, cy = center
    if is_on:
        for radius, alpha in ((18, 30), (13, 60), (9, 110)):
            s = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
            pygame.draw.circle(s, (*color, alpha), (radius, radius), radius)
            screen.blit(s, (cx - radius, cy - radius))
    pygame.draw.circle(screen, color, center, 8)
    pygame.draw.circle(screen, (20, 22, 30), center, 3)


def _draw_accident_marker(screen, accident_point: tuple[int, int] | None) -> None:
    if accident_point is None:
        return
    cx, cy = accident_point
    color = config.COLORS["accident_marker"]
    pygame.draw.circle(screen, color, (cx, cy), 12, width=3)
    pygame.draw.line(screen, color, (cx - 8, cy - 8), (cx + 8, cy + 8), width=3)
    pygame.draw.line(screen, color, (cx + 8, cy - 8), (cx - 8, cy + 8), width=3)


def _draw_turn_arrows(screen) -> None:
    c = (160, 188, 228)
    off_lane = int(5 * config.SIM_SCALE)
    off_dist = int(54 * config.SIM_SCALE)
    # Arrows placed in the inner lane (lane 0) of each approach
    arrows = [
        ((config.LANE_X_DOWN_0 + off_lane, config.INTERSECTION_TOP - off_dist), 90),
        ((config.LANE_X_UP_0   + off_lane, config.INTERSECTION_BOTTOM + off_dist), -90),
        ((config.INTERSECTION_LEFT - off_dist, config.LANE_Y_RIGHT_0 + off_lane), 0),
        ((config.INTERSECTION_RIGHT + off_dist, config.LANE_Y_LEFT_0 + off_lane), 180),
    ]
    for (ax, ay), angle in arrows:
        _draw_arrow(screen, ax, ay, angle, c)


def _draw_arrow(screen, cx: int, cy: int, angle_deg: float, color: tuple) -> None:
    points = [(-12, 0), (2, 0), (2, -6), (12, 0), (2, 6), (2, 0), (-12, 0)]
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)
    transformed = [
        (int(cx + px * ca - py * sa), int(cy + px * sa + py * ca))
        for px, py in points
    ]
    pygame.draw.lines(screen, color, False, transformed, 3)


