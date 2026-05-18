from __future__ import annotations

import math
import random

import pygame

from smart_traffic_system import config


def _bezier_arc_length(
    s: tuple[float, float],
    c: tuple[float, float],
    e: tuple[float, float],
    steps: int = 20,
) -> float:
    """Numerically estimate the arc length of a quadratic Bezier curve."""
    length = 0.0
    px, py = s
    for i in range(1, steps + 1):
        t = i / steps
        omt = 1.0 - t
        nx = omt * omt * s[0] + 2.0 * omt * t * c[0] + t * t * e[0]
        ny = omt * omt * s[1] + 2.0 * omt * t * c[1] + t * t * e[1]
        length += math.sqrt((nx - px) ** 2 + (ny - py) ** 2)
        px, py = nx, ny
    return max(1.0, length)


class Car:
    """Vehicle entity with lane-following, turning, signal compliance, and type variety."""

    # Base sizes (w, h) for vertical orientation (direction=down/up)
    _TYPE_SIZE = {
        "car":        (10, 18),
        "truck":      (13, 26),
        "motorcycle": ( 7, 12),
    }

    def __init__(
        self,
        x,
        y,
        direction,
        lane: int,
        is_emergency: bool = False,
        route_intent: str = "straight",
        vehicle_type: str = "car",
    ):
        self.x = float(x)
        self.y = float(y)
        self.direction = direction
        self.lane = lane
        self.is_emergency = is_emergency
        self.route_intent = route_intent
        self.vehicle_type = vehicle_type if not is_emergency else "car"

        # Per-vehicle randomised top speed
        mean, std, lo, hi = {
            "car":        config.SPEED_PARAMS_CAR,
            "truck":      config.SPEED_PARAMS_TRUCK,
            "motorcycle": config.SPEED_PARAMS_MOTORCYCLE,
        }[self.vehicle_type]
        self.max_speed = max(lo, min(hi, random.gauss(mean, std))) * config.SIM_SCALE

        # Per-vehicle following gap (trucks need more room)
        self.follow_gap = config.FOLLOW_GAP * config.SIM_SCALE * (1.5 if self.vehicle_type == "truck" else 1.0)

        # Per-vehicle colour
        if is_emergency:
            self.color = config.COLORS["ambulance"]
        elif self.vehicle_type == "truck":
            self.color = random.choice(config.TRUCK_COLORS)
        elif self.vehicle_type == "motorcycle":
            self.color = random.choice(config.MOTO_COLORS)
        else:
            self.color = random.choice(config.CAR_COLORS)

        # Dimensions — swapped for horizontal travel, scaled by SIM_SCALE
        bw = self._TYPE_SIZE[self.vehicle_type][0] * config.SIM_SCALE
        bh = self._TYPE_SIZE[self.vehicle_type][1] * config.SIM_SCALE
        if direction in ("down", "up"):
            self.w, self.h = bw, bh
            self._base_w, self._base_h = bw, bh
        else:
            self.w, self.h = bh, bw
            self._base_w, self._base_h = bw, bh

        self.speed = self.max_speed
        self._vel = 0.0
        self.position_m = 0.0
        self.speed_mps = 0.0

        self.violation_flash_remaining = 0
        self.has_violated = False

        self._turning = False
        self._turn_complete = False
        self._turn_progress = 0.0
        self._turn_len = 1.0
        self._turn_start = (0.0, 0.0)
        self._turn_control = (0.0, 0.0)
        self._turn_end = (0.0, 0.0)
        self._turn_to_direction = direction

        # Turn-signal blink phase (offset per vehicle so they don't sync)
        self._blink_offset = random.randint(0, 400)

    # ── Signal / lane helpers ──────────────────────────────────────────────

    def _red_signal_for_stop_line(self, signal: str) -> bool:
        if signal == "ALL_RED":
            return True
        return not self._signal_allows(signal)

    def _evaluate_stop_line_violation(
        self,
        prev_x: float,
        prev_y: float,
        signal: str,
        dy_lead: float,
        dx_lead: float,
    ) -> bool:
        if self.has_violated or not self._red_signal_for_stop_line(signal):
            return False
        if self._in_intersection():
            return False

        crossed = False
        if self.direction == "down":
            prev_front = prev_y + self.h
            line = float(config.STOP_LINE_Y)
            tentative_front = prev_front + dy_lead
            crossed = prev_front < line and tentative_front > line
        elif self.direction == "up":
            prev_front = prev_y
            line = float(config.STOP_LINE_SOUTH_Y)
            tentative_front = prev_front - dy_lead
            crossed = prev_front > line and tentative_front < line
        elif self.direction == "right":
            prev_front = prev_x + self.w
            line = float(config.STOP_LINE_X)
            tentative_front = prev_front + dx_lead
            crossed = prev_front < line and tentative_front > line
        else:
            prev_front = prev_x
            line = float(config.STOP_LINE_EAST_X)
            tentative_front = prev_front - dx_lead
            crossed = prev_front > line and tentative_front < line

        if crossed:
            self.has_violated = True
            self.violation_flash_remaining = 120
            return True
        return False

    def _before_stop_line(self) -> bool:
        if self.direction == "down":
            return self.y + self.h < config.STOP_LINE_Y
        if self.direction == "up":
            return self.y > config.STOP_LINE_SOUTH_Y
        if self.direction == "right":
            return self.x + self.w < config.STOP_LINE_X
        return self.x > config.STOP_LINE_EAST_X

    def _signal_allows(
        self, signal: str, blocked_lane: tuple[str, int] | None = None
    ) -> bool:
        if blocked_lane == (self.direction, self.lane):
            return False
        signal_to_dirs = {
            "N_GREEN": {"down"},
            "S_GREEN": {"up"},
            "W_GREEN": {"right"},
            "E_GREEN": {"left"},
            "VERTICAL_GREEN": {"down", "up"},
            "HORIZONTAL_GREEN": {"right", "left"},
        }
        return self.direction in signal_to_dirs.get(signal, set())

    def _in_intersection(self) -> bool:
        return (
            self.x + self.w > config.INTERSECTION_LEFT
            and self.x < config.INTERSECTION_RIGHT
            and self.y + self.h > config.INTERSECTION_TOP
            and self.y < config.INTERSECTION_BOTTOM
        )

    # ── Car-following ──────────────────────────────────────────────────────

    def _ahead_in_lane(self, cars: list[Car]) -> Car | None:
        best: Car | None = None
        best_dist = float("inf")
        for o in cars:
            if o is self or o.direction != self.direction or o.lane != self.lane:
                continue
            if self.direction == "down":
                if o.y <= self.y:
                    continue
                d = o.y - self.y
            elif self.direction == "up":
                if o.y >= self.y:
                    continue
                d = self.y - o.y
            elif self.direction == "right":
                if o.x <= self.x:
                    continue
                d = o.x - self.x
            else:
                if o.x >= self.x:
                    continue
                d = self.x - o.x
            if d < best_dist:
                best_dist = d
                best = o
        return best

    def _bumper_gap(self, ahead: Car | None) -> float:
        if ahead is None:
            return float("inf")
        if self.direction == "down":
            return ahead.y - (self.y + self.h)
        if self.direction == "up":
            return self.y - (ahead.y + ahead.h)
        if self.direction == "right":
            return ahead.x - (self.x + self.w)
        return self.x - (ahead.x + ahead.w)

    def _target_from_lead(self, desired: float, ahead: Car | None) -> float:
        gap = self._bumper_gap(ahead)
        g_min = self.follow_gap
        g_ease = float(config.FOLLOW_EASE_DISTANCE * config.SIM_SCALE)
        if gap <= g_min:
            return 0.0
        if gap >= g_min + g_ease:
            return desired
        return desired * (gap - g_min) / g_ease

    def _target_from_space_to_stop(self, space: float, desired: float) -> float:
        if space <= 0:
            return 0.0
        cap = math.sqrt(max(0.0, 2.0 * config.CAR_DECEL * config.SIM_SCALE * max(0.0, space - 1.0)))
        return min(desired, cap)

    def _step_velocity_toward(self, target: float) -> None:
        if self._vel < target:
            self._vel = min(target, self._vel + config.CAR_ACCEL * config.SIM_SCALE)
        else:
            self._vel = max(target, self._vel - config.CAR_DECEL * config.SIM_SCALE)
        self._vel = max(0.0, self._vel)

    def _stop_pos(self) -> float:
        if self.direction == "down":
            return config.STOP_LINE_Y - self.h
        if self.direction == "up":
            return config.STOP_LINE_SOUTH_Y
        if self.direction == "right":
            return config.STOP_LINE_X - self.w
        return config.STOP_LINE_EAST_X

    def _lead_only_move(self, m: float, ahead: Car | None) -> float:
        m = max(0.0, m)
        if ahead is None:
            return m
        gap = self.follow_gap
        if self.direction == "down":
            max_m = ahead.y - self.h - gap - self.y
        elif self.direction == "up":
            max_m = self.y - (ahead.y + ahead.h + gap)
        elif self.direction == "right":
            max_m = ahead.x - self.w - gap - self.x
        else:
            max_m = self.x - (ahead.x + ahead.w + gap)
        return max(0.0, min(m, max_m))

    def _apply_move(self, m: float) -> None:
        if self.direction == "down":
            self.y += m
        elif self.direction == "up":
            self.y -= m
        elif self.direction == "right":
            self.x += m
        else:
            self.x -= m
        if m > 0:
            self.position_m += m

    def _space_to_stop(self) -> float:
        if self.direction == "down":
            return self._stop_pos() - self.y
        if self.direction == "up":
            return self.y - self._stop_pos()
        if self.direction == "right":
            return self._stop_pos() - self.x
        return self.x - self._stop_pos()

    def _center(self) -> tuple[float, float]:
        return (self.x + self.w / 2.0, self.y + self.h / 2.0)

    def _set_center(self, cx: float, cy: float) -> None:
        self.x = cx - self.w / 2.0
        self.y = cy - self.h / 2.0

    def _lane_center_for_direction(self, direction: str) -> float:
        """Return the pixel center (x for vertical, y for horizontal) of lane 0."""
        bw = self._base_w
        half = bw / 2.0
        if direction == "down":
            return config.LANE_X_DOWN_0 + half
        if direction == "up":
            return config.LANE_X_UP_0 + half
        if direction == "right":
            return config.LANE_Y_RIGHT_0 + half
        return config.LANE_Y_LEFT_0 + half

    # ── Turning ────────────────────────────────────────────────────────────

    def _turn_target_direction(self) -> str:
        if self.route_intent == "straight":
            return self.direction
        order = ["up", "right", "down", "left"]
        idx = order.index(self.direction)
        if self.route_intent == "right":
            return order[(idx + 1) % 4]
        return order[(idx - 1) % 4]

    def _space_to_ix_entry(self) -> float:
        """Pixels from the car's leading edge to the intersection boundary."""
        if self.direction == "down":
            return config.INTERSECTION_TOP - (self.y + self.h)
        if self.direction == "up":
            return self.y - config.INTERSECTION_BOTTOM
        if self.direction == "right":
            return config.INTERSECTION_LEFT - (self.x + self.w)
        return self.x - config.INTERSECTION_RIGHT

    def _begin_turn(self) -> None:
        to_dir = self._turn_target_direction()
        if to_dir == self.direction:
            self._turn_complete = True
            return
        sx, sy = self._center()
        if to_dir == "down":
            ex = self._lane_center_for_direction("down")
            ey = config.INTERSECTION_BOTTOM + 12.0
        elif to_dir == "up":
            ex = self._lane_center_for_direction("up")
            ey = config.INTERSECTION_TOP - 12.0
        elif to_dir == "right":
            ex = config.INTERSECTION_RIGHT + 12.0
            ey = self._lane_center_for_direction("right")
        else:
            ex = config.INTERSECTION_LEFT - 12.0
            ey = self._lane_center_for_direction("left")

        # Tangent-correct control point: for a 90° quadratic Bezier the control
        # point sits at the corner formed by the two tangent lines.
        # Vertical entry (up/down): tangent at start is vertical, at end horizontal
        #   → control = (sx, ey)
        # Horizontal entry (right/left): tangent at start is horizontal, at end vertical
        #   → control = (ex, sy)
        if self.direction in ("down", "up"):
            cx, cy = sx, ey
        else:
            cx, cy = ex, sy

        self._turning = True
        self._turn_progress = 0.0
        self._turn_start = (sx, sy)
        self._turn_control = (cx, cy)
        self._turn_end = (ex, ey)
        self._turn_to_direction = to_dir
        # Use the real arc length so the car advances at ~vel px/frame along the curve.
        self._turn_len = _bezier_arc_length((sx, sy), (cx, cy), (ex, ey))

    def _step_turn(self, move_dist: float) -> None:
        self._turn_progress += max(0.0, move_dist) / max(1.0, self._turn_len)
        t = min(1.0, self._turn_progress)
        omt = 1.0 - t
        sx, sy = self._turn_start
        cx, cy = self._turn_control
        ex, ey = self._turn_end
        px = omt * omt * sx + 2.0 * omt * t * cx + t * t * ex
        py = omt * omt * sy + 2.0 * omt * t * cy + t * t * ey
        self._set_center(px, py)
        if t >= 1.0:
            self.direction = self._turn_to_direction
            self.lane = 0  # always exit into inner lane
            bw, bh = self._base_w, self._base_h
            if self.direction in ("down", "up"):
                self.w, self.h = bw, bh
            else:
                self.w, self.h = bh, bw
            self._set_center(ex, ey)
            self._turning = False
            self._turn_complete = True

    # ── Main update ────────────────────────────────────────────────────────

    def move(
        self,
        signal: str,
        cars: list[Car],
        blocked_lane: tuple[str, int] | None = None,
    ) -> bool:
        """Advance car state by one frame. Returns True on red-light violation."""
        if self.violation_flash_remaining > 0:
            self.violation_flash_remaining -= 1

        prev_x, prev_y = self.x, self.y
        mx = self.max_speed * config.WEATHER_SPEED_FACTOR
        ahead = self._ahead_in_lane(cars)
        violated = False

        if self._turning:
            # Slow down through the corner; right turns are tighter so cap lower.
            turn_cap = mx * (0.55 if self.route_intent == "right" else 0.70)
            if self._vel > turn_cap:
                self._vel = max(turn_cap, self._vel - config.CAR_DECEL * 2)
            self._step_turn(self._vel)
            self.speed_mps = self._vel
            return False

        allow = self._signal_allows(signal, blocked_lane)
        in_ix = self._in_intersection()
        before_line = self._before_stop_line()

        if not allow and not in_ix and before_line:
            v_line = self._target_from_space_to_stop(self._space_to_stop(), mx)
            v_target = min(v_line, self._target_from_lead(mx, ahead))
        else:
            v_target = self._target_from_lead(mx, ahead)

        # Ease off before the intersection if the vehicle will turn.
        if (not self._turn_complete and self.route_intent != "straight"
                and allow and not in_ix and not before_line):
            spe = self._space_to_ix_entry()
            if 0.0 < spe < 55.0:
                v_target = min(v_target, mx * 0.65)

        self._step_velocity_toward(v_target)

        move_lead = self._lead_only_move(self._vel, ahead)
        if self.direction in ("down", "up"):
            violated = self._evaluate_stop_line_violation(
                prev_x, prev_y, signal, move_lead, 0.0
            )
        else:
            violated = self._evaluate_stop_line_violation(
                prev_x, prev_y, signal, 0.0, move_lead
            )

        if not allow and not in_ix and before_line:
            move_lead = min(move_lead, self._space_to_stop())
        move_lead = max(0.0, move_lead)
        if move_lead < self._vel:
            self._vel = move_lead
        self._apply_move(move_lead)

        if (
            not self._turn_complete
            and not self._turning
            and self.route_intent != "straight"
            and allow
            and self._in_intersection()
        ):
            self._begin_turn()
            if self._turning:
                self._step_turn(move_lead)

        self.speed_mps = self._vel
        return violated

    # ── Drawing ────────────────────────────────────────────────────────────

    def _turn_signal_visible(self) -> bool:
        """Return True when the turn-signal blinker should be lit this frame."""
        if self.route_intent == "straight" or self._turn_complete:
            return False
        t = pygame.time.get_ticks() + self._blink_offset
        return (t // 280) % 2 == 0

    def draw(self, screen):
        # Choose base colour
        if self.violation_flash_remaining > 0:
            phase = self.violation_flash_remaining // 22
            color = (
                config.COLORS["violation_flash_a"]
                if phase % 2 == 0
                else config.COLORS["violation_flash_b"]
            )
        elif self.is_emergency:
            color = config.COLORS["ambulance"]
        else:
            color = self.color

        body = pygame.Rect(int(self.x), int(self.y), int(self.w), int(self.h))
        pygame.draw.rect(screen, color, body, border_radius=3)
        pygame.draw.rect(screen, (24, 28, 40), body, 1, border_radius=3)

        # Windshield detail
        if self.direction in ("down", "up"):
            wx = body.x + 2
            ww = max(2, body.w - 4)
            top_seg = pygame.Rect(wx, body.y + 2, ww, max(2, body.h // 4))
            bot_seg = pygame.Rect(wx, body.bottom - max(2, body.h // 4) - 2, ww, max(2, body.h // 4))
            pygame.draw.rect(screen, (150, 196, 230), top_seg, border_radius=2)
            pygame.draw.rect(screen, (120, 160, 190), bot_seg, border_radius=2)
        else:
            hy = body.y + 2
            hh = max(2, body.h - 4)
            left_seg = pygame.Rect(body.x + 2, hy, max(2, body.w // 4), hh)
            right_seg = pygame.Rect(body.right - max(2, body.w // 4) - 2, hy, max(2, body.w // 4), hh)
            pygame.draw.rect(screen, (150, 196, 230), left_seg, border_radius=2)
            pygame.draw.rect(screen, (120, 160, 190), right_seg, border_radius=2)

        # Brake-light hint
        tail = (255, 80, 80) if self._vel < 0.15 else (255, 130, 120)
        if self.direction == "down":
            pygame.draw.rect(screen, tail, (body.x + 1, body.y + 1, body.w - 2, 2))
        elif self.direction == "up":
            pygame.draw.rect(screen, tail, (body.x + 1, body.bottom - 3, body.w - 2, 2))
        elif self.direction == "right":
            pygame.draw.rect(screen, tail, (body.x + 1, body.y + 1, 2, body.h - 2))
        else:
            pygame.draw.rect(screen, tail, (body.right - 3, body.y + 1, 2, body.h - 2))

        # Turn signal indicator (orange blinker)
        if self._turn_signal_visible():
            blinker = (255, 165, 0)
            if self.route_intent == "right":
                if self.direction == "down":
                    pygame.draw.circle(screen, blinker, (body.right - 1, body.centery), 2)
                elif self.direction == "up":
                    pygame.draw.circle(screen, blinker, (body.x + 1, body.centery), 2)
                elif self.direction == "right":
                    pygame.draw.circle(screen, blinker, (body.centerx, body.bottom - 1), 2)
                else:
                    pygame.draw.circle(screen, blinker, (body.centerx, body.y + 1), 2)
            else:  # left
                if self.direction == "down":
                    pygame.draw.circle(screen, blinker, (body.x + 1, body.centery), 2)
                elif self.direction == "up":
                    pygame.draw.circle(screen, blinker, (body.right - 1, body.centery), 2)
                elif self.direction == "right":
                    pygame.draw.circle(screen, blinker, (body.centerx, body.y + 1), 2)
                else:
                    pygame.draw.circle(screen, blinker, (body.centerx, body.bottom - 1), 2)

        # Emergency lights
        if self.is_emergency:
            blink_on = (pygame.time.get_ticks() // 150) % 2 == 0
            if blink_on:
                if self.direction in ("down", "up"):
                    pygame.draw.rect(screen, (90, 170, 255), (body.x + 1, body.centery - 1, body.w // 2, 2))
                    pygame.draw.rect(screen, (255, 80, 80), (body.centerx, body.centery - 1, body.w // 2 - 1, 2))
                else:
                    pygame.draw.rect(screen, (90, 170, 255), (body.centerx - 1, body.y + 1, 2, body.h // 2))
                    pygame.draw.rect(screen, (255, 80, 80), (body.centerx - 1, body.centery, 2, body.h // 2 - 1))
