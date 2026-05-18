import pygame

from smart_traffic_system import config

_THROUGHPUT = 0.0

CONTROL_ACTIONS = (
    ("start", "Start"),
    ("pause", "Pause"),
    ("reset", "Reset"),
    ("rush", "Rush Hour"),
    ("emergency", "Emergency"),
    ("accident", "Accident"),
    ("pedestrian", "Pedestrian"),
    ("normal", "Normal Mode"),
)


def _ui_scale() -> float:
    """Return a stable UI scale factor derived from window size."""
    return max(0.78, min(1.45, min(config.WIDTH / 1280.0, config.HEIGHT / 720.0)))


def _ui_padding() -> int:
    """Return consistent responsive padding for dashboard elements."""
    return max(8, int(config.WIDTH * 0.01))


def _font(px: int) -> pygame.font.Font:
    """Build a responsive pygame font sized from logical pixels."""
    return pygame.font.Font(None, max(14, int(px * _ui_scale())))


def _render_fit(
    text: str,
    color: tuple[int, int, int],
    base_px: int,
    max_width: int,
    min_px: int = 12,
) -> pygame.Surface:
    """Render text that fits inside max_width by shrinking then clipping."""
    size = int(base_px * _ui_scale())
    while size >= min_px:
        surf = pygame.font.Font(None, size).render(text, True, color)
        if surf.get_width() <= max_width:
            return surf
        size -= 1
    clipped = text
    small = pygame.font.Font(None, min_px)
    while len(clipped) > 4:
        clipped = clipped[:-1]
        surf = small.render(clipped + "...", True, color)
        if surf.get_width() <= max_width:
            return surf
    return small.render("...", True, color)


def get_control_button_rects() -> dict[str, pygame.Rect]:
    """Compute responsive control button rectangles for current screen size."""
    pad = _ui_padding()
    compact = config.WIDTH < 980
    bar_h = max(92, int(config.HEIGHT * (0.16 if compact else 0.12)))
    top = config.HEIGHT - bar_h + pad
    gap = max(6, int(pad * 0.7))
    rows = 2 if compact else 1
    per_row = (len(CONTROL_ACTIONS) + rows - 1) // rows
    usable_w = config.WIDTH - (pad * 2) - (gap * (per_row - 1))
    button_w = max(72, usable_w // per_row)
    button_h = max(34, int((bar_h - (pad * (rows + 1))) / rows))
    start_x = (config.WIDTH - (per_row * button_w + (per_row - 1) * gap)) // 2
    mapping = {}
    for idx, (key, _label) in enumerate(CONTROL_ACTIONS):
        row = idx // per_row
        col = idx % per_row
        x = start_x + col * (button_w + gap)
        y = top + row * (button_h + pad)
        r = pygame.Rect(x, y, button_w, button_h)
        mapping[key] = r
    return mapping


def draw_dashboard(
    screen,
    cars,
    signal,
    queue_lengths: dict[str, int] | None = None,
    sim_speed: float = 1.0,
    running: bool = True,
    weather_mode: str = "CLEAR",
    accidents_count: int = 0,
    ai_mode: str = "ALL",
    violation_count: int = 0,
    violation_alert_frames: int = 0,
    pedestrian_crossing_active: bool = False,
    accident_active: bool = False,
    pedestrian_request_waiting: bool = False,
    panel_visible: bool = True,
    ai_stats: dict | None = None,
):
    """Draw the full command-center overlay, stats, alerts, and controls."""
    global _THROUGHPUT
    queue_lengths = queue_lengths or {"N": 0, "S": 0, "E": 0, "W": 0}
    _THROUGHPUT = _THROUGHPUT * 0.94 + len(cars) * 0.06

    if pedestrian_crossing_active:
        ped_display = "WALK"
    elif pedestrian_request_waiting:
        ped_display = "REQUESTED"
    else:
        ped_display = "WAIT"

    _draw_top_header(screen, sim_speed, running, weather_mode)
    if panel_visible:
        _draw_right_panel(
            screen,
            cars,
            signal,
            queue_lengths,
            violation_count,
            emerg=sum(1 for c in cars if c.is_emergency),
            ped_display=ped_display,
            accidents_count=accidents_count,
            ai_mode=ai_mode,
            throughput=_THROUGHPUT,
        )
        _draw_ai_panel(screen, ai_stats or {})
    _draw_bottom_controls(screen)
    _draw_hud_corners(screen)

    if violation_alert_frames > 0:
        msg = _render_fit(
            "Violation Detected!",
            config.COLORS["violation_alert"],
            34,
            int(config.WIDTH * 0.4),
            18,
        )
        rect = msg.get_rect(center=(config.WIDTH // 2, 82))
        pad_x, pad_y = _ui_padding(), max(6, _ui_padding() // 2)
        banner = pygame.Rect(
            rect.x - pad_x,
            rect.y - pad_y,
            rect.width + pad_x * 2,
            rect.height + pad_y * 2,
        )
        pygame.draw.rect(screen, config.COLORS["violation_banner_bg"], banner, border_radius=8)
        pygame.draw.rect(
            screen,
            config.COLORS["violation_banner_border"],
            banner,
            width=3,
            border_radius=8,
        )
        screen.blit(msg, rect)

    if accident_active:
        acc_msg = _render_fit("Accident Detected", config.COLORS["accident_warning"], 24, int(config.WIDTH * 0.3), 16)
        acc_rect = acc_msg.get_rect(center=(config.WIDTH // 2, 112))
        screen.blit(acc_msg, acc_rect)


def _draw_top_header(screen, sim_speed: float, running: bool, weather_mode: str) -> None:
    """Render the top status header with left/center/right aligned sections."""
    now = pygame.time.get_ticks() // 1000
    hh = (now // 3600) % 24
    mm = (now // 60) % 60
    ss = now % 60
    pad = _ui_padding()
    header_h = max(58, int(config.HEIGHT * 0.085))
    header = pygame.Rect(0, 0, config.WIDTH, header_h)
    pygame.draw.rect(screen, (12, 18, 34, 220), header)
    pygame.draw.line(screen, (60, 117, 255), (0, header.bottom - 1), (config.WIDTH, header.bottom - 1), 2)

    left_zone = pygame.Rect(pad, 0, int(config.WIDTH * 0.42), header_h)
    center_zone = pygame.Rect(left_zone.right, 0, int(config.WIDTH * 0.22), header_h)
    right_zone = pygame.Rect(center_zone.right, 0, config.WIDTH - center_zone.right - pad, header_h)

    title = _render_fit("AI SMART TRAFFIC CONTROL SYSTEM", (166, 218, 255), 24, left_zone.w - 6, 14)
    screen.blit(title, title.get_rect(midleft=(left_zone.x, header_h // 2)))

    center_text = f"{hh:02d}:{mm:02d}:{ss:02d} | {sim_speed:.1f}x"
    center_surf = _render_fit(center_text, (210, 226, 255), 20, center_zone.w - 6, 14)
    screen.blit(center_surf, center_surf.get_rect(center=center_zone.center))

    right_text = f"{'RUNNING' if running else 'PAUSED'} | {weather_mode} | TAB: Panel"
    right_surf = _render_fit(right_text, (210, 226, 255), 18, right_zone.w - 6, 12)
    screen.blit(right_surf, right_surf.get_rect(midright=(right_zone.right, header_h // 2)))


def _draw_right_panel(
    screen,
    cars,
    signal: str,
    queue_lengths: dict[str, int],
    violation_count: int,
    emerg: int,
    ped_display: str,
    accidents_count: int,
    ai_mode: str,
    throughput: float,
) -> None:
    """Draw compact analytics cards and optional detail tooltip panel."""
    pad = _ui_padding()
    compact = config.WIDTH < 980
    panel_w = max(150, int(config.WIDTH * (0.18 if compact else 0.20)))
    px = config.WIDTH - panel_w - pad
    py = max(66, int(config.HEIGHT * 0.09))
    bottom_bar_h = max(92, int(config.HEIGHT * (0.16 if compact else 0.12)))
    ph = config.HEIGHT - py - bottom_bar_h - pad
    panel = pygame.Surface((panel_w, ph), pygame.SRCALPHA)
    panel.fill((16, 23, 40, 205))
    screen.blit(panel, (px, py))
    pygame.draw.rect(screen, (68, 118, 223), (px, py, panel_w, ph), 2, border_radius=10)
    inner_pad = max(8, int(pad * 0.8))
    y = py + inner_pad
    wait_total = queue_lengths["N"] + queue_lengths["S"] + queue_lengths["E"] + queue_lengths["W"]
    essentials = [
        ("Cars Active", str(len(cars))),
        ("Green Direction", signal.replace("_GREEN", "").replace("YELLOW_", "Y-")),
        ("Wait Count", str(wait_total)),
        ("Violations", str(violation_count)),
        ("Emergencies", str(emerg)),
    ]
    card_h = max(40, int(ph * 0.11))
    for label, value in essentials:
        card = pygame.Rect(px + inner_pad, y, panel_w - (inner_pad * 2), card_h)
        pygame.draw.rect(screen, (20, 32, 54), card, border_radius=8)
        pygame.draw.rect(screen, (74, 100, 152), card, 1, border_radius=8)
        title = _render_fit(label, (160, 194, 255), 16, card.w - 12, 12)
        val = _render_fit(value, (236, 246, 255), 22, card.w - 12, 14)
        screen.blit(title, title.get_rect(midleft=(card.x + 6, card.y + int(card_h * 0.30))))
        screen.blit(val, val.get_rect(midleft=(card.x + 6, card.y + int(card_h * 0.72))))
        y += card_h + max(6, int(inner_pad * 0.5))

    space_left = (py + ph) - y
    if space_left > 90:
        chart = pygame.Rect(px + inner_pad, py + ph - max(76, int(ph * 0.16)), panel_w - (inner_pad * 2), max(62, int(ph * 0.14)))
        pygame.draw.rect(screen, (14, 28, 48), chart, border_radius=8)
        pygame.draw.rect(screen, (78, 106, 160), chart, 1, border_radius=8)
        throughput_title = _render_fit("Throughput", (164, 201, 255), 16, chart.w - 16, 12)
        screen.blit(throughput_title, (chart.x + 8, chart.y + 6))
        bar = pygame.Rect(chart.x + 8, chart.y + int(chart.h * 0.40), chart.w - 16, max(8, int(chart.h * 0.16)))
        pygame.draw.rect(screen, (30, 40, 58), bar, border_radius=5)
        fill = max(4, int((bar.w - 2) * min(1.0, throughput / 18.0)))
        pygame.draw.rect(screen, (55, 231, 164), (bar.x + 1, bar.y + 1, fill, bar.h - 2), border_radius=4)
        t_val = _render_fit(f"{throughput:.1f} est", (212, 233, 255), 14, chart.w - 16, 11)
        screen.blit(t_val, (chart.x + 8, chart.bottom - t_val.get_height() - 6))

    # Compact details tooltip (less critical data).
    info_dot = pygame.Rect(px + panel_w - inner_pad - 10, py + inner_pad, 10, 10)
    pygame.draw.circle(screen, (120, 178, 255), info_dot.center, 5)
    if info_dot.collidepoint(pygame.mouse.get_pos()):
        tip_w = max(150, int(panel_w * 0.9))
        tip = pygame.Rect(px - tip_w - 8, py + 6, tip_w, max(88, int(ph * 0.18)))
        pygame.draw.rect(screen, (14, 24, 42), tip, border_radius=6)
        pygame.draw.rect(screen, (88, 138, 235), tip, 1, border_radius=6)
        lines = [
            f"N/S/E/W: {queue_lengths['N']}/{queue_lengths['S']}/{queue_lengths['E']}/{queue_lengths['W']}",
            f"Pedestrian: {ped_display}",
            f"Accidents: {accidents_count}",
            f"AI: {ai_mode}",
        ]
        tip_font = _font(14)
        for i, line in enumerate(lines):
            line_surf = _render_fit(line, (220, 236, 255), 14, tip.w - 14, 10)
            screen.blit(line_surf, (tip.x + 7, tip.y + 7 + i * max(16, tip_font.get_height() + 1)))



def _draw_ai_panel(screen, ai_stats: dict) -> None:
    """Draw the left-side AI algorithm panel with live algorithm metrics."""
    pad = _ui_padding()
    compact = config.WIDTH < 980
    panel_w = max(148, int(config.WIDTH * (0.17 if compact else 0.19)))
    px = pad
    py = max(66, int(config.HEIGHT * 0.09))
    bottom_bar_h = max(92, int(config.HEIGHT * (0.16 if compact else 0.12)))
    ph = config.HEIGHT - py - bottom_bar_h - pad

    surf = pygame.Surface((panel_w, ph), pygame.SRCALPHA)
    surf.fill((16, 23, 40, 205))
    screen.blit(surf, (px, py))
    pygame.draw.rect(screen, (255, 160, 40), (px, py, panel_w, ph), 2, border_radius=10)

    ip = max(7, int(pad * 0.75))
    y = py + ip
    avail_w = panel_w - ip * 2

    # ── Section header ───────────────────────────────────────────────────
    hdr = _render_fit("AI ALGORITHMS", (255, 200, 80), 17, avail_w, 11)
    screen.blit(hdr, (px + ip, y))
    y += hdr.get_height() + 4
    pygame.draw.line(screen, (255, 160, 40, 180), (px + ip, y), (px + ip + avail_w, y), 1)
    y += 6

    fuzzy  = ai_stats.get("fuzzy",  {})
    ga     = ai_stats.get("ga",     {})
    ql     = ai_stats.get("ql",     {})

    bar_h = max(7, int(ph * 0.022))

    def _section(title: str, color: tuple) -> None:
        nonlocal y
        t = _render_fit(title, color, 14, avail_w, 10)
        screen.blit(t, (px + ip, y))
        y += t.get_height() + 3

    def _bar(label: str, value: float, color: tuple, max_w: int | None = None) -> None:
        """Draw a labelled progress bar."""
        nonlocal y
        lbl = _render_fit(label, (190, 210, 255), 12, avail_w, 9)
        screen.blit(lbl, (px + ip, y))
        y += lbl.get_height() + 1
        bw = max_w or avail_w
        bg = pygame.Rect(px + ip, y, bw, bar_h)
        pygame.draw.rect(screen, (28, 38, 58), bg, border_radius=3)
        fill_w = max(2, int(bw * min(1.0, max(0.0, value))))
        pygame.draw.rect(screen, color, (px + ip, y, fill_w, bar_h), border_radius=3)
        y += bar_h + 4

    def _kv(label: str, value: str) -> None:
        nonlocal y
        lbl = _render_fit(f"{label}: ", (160, 190, 240), 12, avail_w // 2, 9)
        val = _render_fit(value, (240, 250, 255), 13, avail_w - lbl.get_width() - 2, 9)
        screen.blit(lbl, (px + ip, y))
        screen.blit(val, (px + ip + lbl.get_width(), y))
        y += max(lbl.get_height(), val.get_height()) + 3

    remaining = (py + ph) - y
    section_h = remaining // 3

    # ══ 1. FUZZY LOGIC ════════════════════════════════════════════════════
    _section("Fuzzy Logic", (255, 200, 80))
    if fuzzy:
        _bar("Density",  fuzzy.get("density", 0),  (255, 200,  60))
        _bar("Urgency",  fuzzy.get("urgency", 0),  (255, 140,  40))
        # Membership bars for density
        _bar("D:low",   fuzzy.get("d_low",  0),   (140, 220, 140), avail_w // 3)
        y -= bar_h + 4  # back up to draw next two on same row
        x2 = px + ip + avail_w // 3 + 2
        bw2 = avail_w // 3
        pygame.draw.rect(screen, (28, 38, 58), (x2, y, bw2, bar_h), border_radius=3)
        fw = max(2, int(bw2 * min(1.0, fuzzy.get("d_med", 0))))
        pygame.draw.rect(screen, (255, 220, 80), (x2, y, fw, bar_h), border_radius=3)
        x3 = x2 + bw2 + 2
        bw3 = avail_w - (avail_w // 3) * 2 - 4
        pygame.draw.rect(screen, (28, 38, 58), (x3, y, bw3, bar_h), border_radius=3)
        fw3 = max(2, int(bw3 * min(1.0, fuzzy.get("d_high", 0))))
        pygame.draw.rect(screen, (255, 100, 60), (x3, y, fw3, bar_h), border_radius=3)
        y += bar_h + 4
        ext = fuzzy.get("extension", 0)
        _kv("Ext", f"+{ext}f")
        # Output strengths
        out_lbl = _render_fit("Out: S/M/L", (160, 190, 240), 12, avail_w, 9)
        screen.blit(out_lbl, (px + ip, y))
        y += out_lbl.get_height() + 1
        for val_f, col in [
            (fuzzy.get("out_short",  0), (100, 200, 100)),
            (fuzzy.get("out_medium", 0), (255, 200,  60)),
            (fuzzy.get("out_long",   0), (255,  80,  60)),
        ]:
            bw_s = (avail_w - 4) // 3
            pygame.draw.rect(screen, (28, 38, 58), (px + ip, y, bw_s, bar_h), border_radius=3)
            fw_s = max(2, int(bw_s * min(1.0, val_f)))
            pygame.draw.rect(screen, col, (px + ip, y, fw_s, bar_h), border_radius=3)
            px += bw_s + 2  # reuse px temporarily
        px = pad  # restore
        y += bar_h + 5
    else:
        _kv("Status", "Initialising")
        y += 8

    y = max(y, py + section_h)
    pygame.draw.line(screen, (60, 80, 120), (px + ip, y), (px + ip + avail_w, y), 1)
    y += 5

    # ══ 2. GENETIC ALGORITHM ══════════════════════════════════════════════
    _section("Genetic Algo", (80, 220, 255))
    if ga and ga.get("ran"):
        plan = ga.get("plan", {})
        for approach, label_col in [("N", (100,255,140)), ("S", (255,200,60)),
                                     ("E", (60,180,255)),  ("W", (255,100,80))]:
            t_val = plan.get(approach, 120)
            norm  = (t_val - 60) / max(1, 360 - 60)
            _bar(f"{approach}:{t_val//60}s", norm, label_col)
        fit = ga.get("best_fitness", 0.0)
        _kv("Fitness", f"{fit:.0f}")
        gen = ga.get("generation", 0)
        _kv("Gen", str(gen))
        # Mini fitness convergence strip
        hist = ga.get("fit_history", [])
        if len(hist) >= 2:
            strip_w = avail_w
            strip_h = max(10, bar_h + 2)
            max_f = max(hist) or 1
            min_f = min(hist)
            pts = []
            for i, fv in enumerate(hist):
                sx = px + ip + int(i / max(1, len(hist) - 1) * (strip_w - 1))
                sy = y + strip_h - int((fv - min_f) / max(1, max_f - min_f) * (strip_h - 2)) - 1
                pts.append((sx, sy))
            if len(pts) >= 2:
                pygame.draw.lines(screen, (80, 220, 255), False, pts, 1)
            y += strip_h + 4
    else:
        _kv("Status", "Pending")
        y += 8

    y = max(y, py + section_h * 2)
    pygame.draw.line(screen, (60, 80, 120), (px + ip, y), (px + ip + avail_w, y), 1)
    y += 5

    # ══ 3. Q-LEARNING ════════════════════════════════════════════════════
    _section("Q-Learning", (160, 120, 255))
    if ql:
        eps = ql.get("epsilon", 1.0)
        _bar(f"Explore ε={eps:.2f}", eps, (200, 140, 255))
        cum_r = ql.get("cumulative_reward", 0.0)
        steps = max(1, ql.get("steps", 1))
        avg_r = cum_r / steps
        _bar(f"Avg R={avg_r:.2f}", min(1.0, max(0.0, (avg_r + 5) / 10)), (80, 255, 180))
        _kv("Steps", str(ql.get("steps", 0)))
        # Q-value strip for current state (4 action bars)
        q_vals = ql.get("last_q_vals", [0.0] * 4)
        if q_vals:
            q_max = max(abs(v) for v in q_vals) or 1.0
            labels = ["N", "S", "E", "W"]
            bw4 = (avail_w - 6) // 4
            lbl4 = _render_fit("Q-vals:", (160, 190, 240), 12, avail_w, 9)
            screen.blit(lbl4, (px + ip, y))
            y += lbl4.get_height() + 1
            act = ql.get("last_action")
            for i, (qv, lbl) in enumerate(zip(q_vals, labels)):
                bx = px + ip + i * (bw4 + 2)
                pygame.draw.rect(screen, (28, 38, 58), (bx, y, bw4, bar_h + 4), border_radius=3)
                norm_q = (qv + q_max) / (2 * q_max)
                fw_q = max(2, int(bw4 * norm_q))
                col_q = (100, 255, 160) if i == act else (120, 120, 200)
                pygame.draw.rect(screen, col_q, (bx, y, fw_q, bar_h + 4), border_radius=3)
                lbl_s = _render_fit(lbl, (220, 230, 255), 11, bw4, 8)
                screen.blit(lbl_s, (bx + 2, y + 1))
            y += bar_h + 8
        lr = ql.get("last_reward", 0.0)
        _kv("Last R", f"{lr:+.1f}")
    else:
        _kv("Status", "Initialising")


def _draw_bottom_controls(screen) -> None:
    """Render bottom interactive control buttons with hover states."""
    compact = config.WIDTH < 980
    bar_h = max(92, int(config.HEIGHT * (0.16 if compact else 0.12)))
    bar = pygame.Rect(0, config.HEIGHT - bar_h, config.WIDTH, bar_h)
    pygame.draw.rect(screen, (11, 17, 32), bar)
    pygame.draw.line(screen, (60, 117, 255), (0, bar.y), (config.WIDTH, bar.y), 2)
    mouse = pygame.mouse.get_pos()
    rects = get_control_button_rects()
    button_font_size = 17 if compact else 18
    for key, label in CONTROL_ACTIONS:
        rect = rects[key]
        hovered = rect.collidepoint(mouse)
        base = (24, 40, 72) if not hovered else (36, 68, 112)
        pygame.draw.rect(screen, base, rect, border_radius=8)
        pygame.draw.rect(screen, (89, 185, 255), rect, 2, border_radius=8)
        txt = _render_fit(label, (230, 244, 255), button_font_size, rect.w - 10, 11)
        screen.blit(txt, txt.get_rect(center=rect.center))


def _draw_hud_corners(screen) -> None:
    """Draw subtle sci-fi corner markers around the viewport."""
    c = (92, 142, 246)
    corners = [
        (8, 8),
        (config.WIDTH - 40, 8),
        (8, config.HEIGHT - 40),
        (config.WIDTH - 40, config.HEIGHT - 40),
    ]
    for x, y in corners:
        pygame.draw.line(screen, c, (x, y), (x + 24, y), 2)
        pygame.draw.line(screen, c, (x, y), (x, y + 24), 2)
