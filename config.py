WIDTH = 1920
HEIGHT = 1080
SIM_SCALE = 1.0

lane_count = 2

# Global layout variables
INTERSECTION_LEFT = 0
INTERSECTION_RIGHT = 0
INTERSECTION_TOP = 0
INTERSECTION_BOTTOM = 0
CROSSWALK_OFFSET = 0
CROSSWALK_WIDTH = 0
CROSSWALK_NORTH_Y0 = 0
CROSSWALK_NORTH_Y1 = 0
CROSSWALK_SOUTH_Y0 = 0
CROSSWALK_SOUTH_Y1 = 0
CROSSWALK_WEST_X0 = 0
CROSSWALK_WEST_X1 = 0
CROSSWALK_EAST_X0 = 0
CROSSWALK_EAST_X1 = 0
STOP_LINE_GAP = 0
STOP_LINE_Y = 0
STOP_LINE_X = 0
STOP_LINE_SOUTH_Y = 0
STOP_LINE_EAST_X = 0
LANE_X_DOWN_0 = 0
LANE_X_DOWN_1 = 0
LANE_X_UP_0 = 0
LANE_X_UP_1 = 0
LANE_Y_RIGHT_0 = 0
LANE_Y_RIGHT_1 = 0
LANE_Y_LEFT_0 = 0
LANE_Y_LEFT_1 = 0
LANE_X_DOWN = 0
LANE_X_UP = 0
LANE_Y_RIGHT = 0
LANE_Y_LEFT = 0
LANE_DIV_DOWN = 0
LANE_DIV_UP = 0
LANE_DIV_RIGHT = 0
LANE_DIV_LEFT = 0

def update_layout(w: int, h: int) -> None:
    """Recalculates all spatial coordinates based on new window size."""
    global WIDTH, HEIGHT, SIM_SCALE
    global INTERSECTION_LEFT, INTERSECTION_RIGHT, INTERSECTION_TOP, INTERSECTION_BOTTOM
    global CROSSWALK_OFFSET, CROSSWALK_WIDTH
    global CROSSWALK_NORTH_Y0, CROSSWALK_NORTH_Y1, CROSSWALK_SOUTH_Y0, CROSSWALK_SOUTH_Y1
    global CROSSWALK_WEST_X0, CROSSWALK_WEST_X1, CROSSWALK_EAST_X0, CROSSWALK_EAST_X1
    global STOP_LINE_GAP, STOP_LINE_Y, STOP_LINE_X, STOP_LINE_SOUTH_Y, STOP_LINE_EAST_X
    global LANE_X_DOWN_0, LANE_X_DOWN_1, LANE_X_UP_0, LANE_X_UP_1
    global LANE_Y_RIGHT_0, LANE_Y_RIGHT_1, LANE_Y_LEFT_0, LANE_Y_LEFT_1
    global LANE_X_DOWN, LANE_X_UP, LANE_Y_RIGHT, LANE_Y_LEFT
    global LANE_DIV_DOWN, LANE_DIV_UP, LANE_DIV_RIGHT, LANE_DIV_LEFT

    WIDTH = w
    HEIGHT = h
    # Scale simulation elements based on how much larger the screen is compared to 800x800 base.
    SIM_SCALE = max(1.0, min(1.8, min(WIDTH / 800.0, HEIGHT / 800.0)))
    
    # Base intersection size is 200, scale it up.
    ix_size = int(200 * SIM_SCALE)
    cx, cy = WIDTH // 2, HEIGHT // 2
    
    INTERSECTION_LEFT = cx - ix_size // 2
    INTERSECTION_RIGHT = cx + ix_size // 2
    INTERSECTION_TOP = cy - ix_size // 2
    INTERSECTION_BOTTOM = cy + ix_size // 2

    # Crosswalk geometry
    CROSSWALK_OFFSET = int(28 * SIM_SCALE)
    CROSSWALK_WIDTH = int(20 * SIM_SCALE)

    CROSSWALK_NORTH_Y0 = INTERSECTION_TOP - CROSSWALK_OFFSET
    CROSSWALK_NORTH_Y1 = CROSSWALK_NORTH_Y0 + CROSSWALK_WIDTH
    CROSSWALK_SOUTH_Y0 = INTERSECTION_BOTTOM + (CROSSWALK_OFFSET - CROSSWALK_WIDTH)
    CROSSWALK_SOUTH_Y1 = CROSSWALK_SOUTH_Y0 + CROSSWALK_WIDTH
    CROSSWALK_WEST_X0 = INTERSECTION_LEFT - CROSSWALK_OFFSET
    CROSSWALK_WEST_X1 = CROSSWALK_WEST_X0 + CROSSWALK_WIDTH
    CROSSWALK_EAST_X0 = INTERSECTION_RIGHT + (CROSSWALK_OFFSET - CROSSWALK_WIDTH)
    CROSSWALK_EAST_X1 = CROSSWALK_EAST_X0 + CROSSWALK_WIDTH

    # Stop lines
    STOP_LINE_GAP = int(12 * SIM_SCALE)
    STOP_LINE_Y = CROSSWALK_NORTH_Y0 - STOP_LINE_GAP
    STOP_LINE_X = CROSSWALK_WEST_X0 - STOP_LINE_GAP
    STOP_LINE_SOUTH_Y = CROSSWALK_SOUTH_Y1 + STOP_LINE_GAP
    STOP_LINE_EAST_X = CROSSWALK_EAST_X1 + STOP_LINE_GAP

    # Lanes - calculating relative to center
    # In original: center 400, inner=360 (-40), outer=315 (-85). 
    # For scaled, we multiply offset by SIM_SCALE.
    inner_off = int(40 * SIM_SCALE)
    outer_off = int(85 * SIM_SCALE)
    
    LANE_X_DOWN_0 = cx - inner_off
    LANE_X_DOWN_1 = cx - outer_off
    LANE_X_UP_0   = cx + inner_off - int(10 * SIM_SCALE) # Original 430 is +30 offset
    LANE_X_UP_1   = cx + outer_off - int(23 * SIM_SCALE) # Original 462 is +62 offset

    # Adjust precise centering mathematically (inner lanes symmetrically placed)
    # Let's just mirror them perfectly relative to center:
    inner_dist = int(35 * SIM_SCALE)
    outer_dist = int(75 * SIM_SCALE)
    
    LANE_X_DOWN_0 = cx - inner_dist
    LANE_X_DOWN_1 = cx - outer_dist
    LANE_X_UP_0   = cx + inner_dist
    LANE_X_UP_1   = cx + outer_dist

    LANE_Y_RIGHT_0 = cy - inner_dist
    LANE_Y_RIGHT_1 = cy - outer_dist
    LANE_Y_LEFT_0  = cy + inner_dist
    LANE_Y_LEFT_1  = cy + outer_dist

    # Backward-compat aliases
    LANE_X_DOWN  = LANE_X_DOWN_0
    LANE_X_UP    = LANE_X_UP_0
    LANE_Y_RIGHT = LANE_Y_RIGHT_0
    LANE_Y_LEFT  = LANE_Y_LEFT_0

    # Inner-lane dividers
    LANE_DIV_DOWN  = (LANE_X_DOWN_0 + int(5*SIM_SCALE) + LANE_X_DOWN_1 + int(5*SIM_SCALE)) // 2
    LANE_DIV_UP    = (LANE_X_UP_0 + int(5*SIM_SCALE) + LANE_X_UP_1 + int(5*SIM_SCALE)) // 2
    LANE_DIV_RIGHT = (LANE_Y_RIGHT_0 + int(5*SIM_SCALE) + LANE_Y_RIGHT_1 + int(5*SIM_SCALE)) // 2
    LANE_DIV_LEFT  = (LANE_Y_LEFT_0 + int(5*SIM_SCALE) + LANE_Y_LEFT_1 + int(5*SIM_SCALE)) // 2

# Initialize default layout
update_layout(WIDTH, HEIGHT)

# Movement (pixels per frame at ~60 FPS)
CAR_MAX_SPEED = 1.55
CAR_SPEED = CAR_MAX_SPEED
CAR_ACCEL = 0.085
CAR_DECEL = 0.16

# Scales all vehicle top speeds (modified at runtime by weather mode)
WEATHER_SPEED_FACTOR = 1.0

SPAWN_RATE = 0.015

# Phase length in frames (~3 s at 60 FPS)
GREEN_TIME = 180
RED_TIME = 180
YELLOW_TIME = 45
ALL_RED_CLEARANCE_TIME = 24
MIN_GREEN_TIME = 120
MAX_GREEN_TIME = 240
PEDESTRIAN_CLEARANCE_TIME = 45
PEDESTRIAN_CROSSING_TIME = 180
PEDESTRIAN_REQUEST_COOLDOWN = 360
PEDESTRIAN_TRIGGER_RATE = 0.002
PEDESTRIAN_QUEUE_DELAY_THRESHOLD = 7
PEDESTRIAN_BUSY_PHASE_BUFFER = 70
ACCIDENT_ACTIVE_TIME = 300
ACCIDENT_ALL_RED_TIME = 120
ACCIDENT_RETRIGGER_COOLDOWN = 180

# Minimum bumper gap; above this distance cars begin easing off
FOLLOW_GAP = 8
FOLLOW_EASE_DISTANCE = 36

# ── Vehicle type spawn weights ─────────────────────────────────────────────
# [car, truck, motorcycle]
VEHICLE_TYPE_WEIGHTS = [0.70, 0.20, 0.10]

# ── Per-type top-speed parameters (mean, std, min, max) px/frame ───────────
SPEED_PARAMS_CAR        = (1.55, 0.18, 0.9,  2.1)
SPEED_PARAMS_TRUCK      = (1.10, 0.12, 0.6,  1.5)
SPEED_PARAMS_MOTORCYCLE = (1.90, 0.22, 1.2,  2.5)

# ── Vehicle color palettes ─────────────────────────────────────────────────
CAR_COLORS = [
    (0,   200,  80),   # green
    (60,  140, 255),   # blue
    (240, 240, 240),   # white
    (255,  80,  60),   # red
    (0,   210, 210),   # teal
    (180, 180, 200),   # silver
    (255, 200,  50),   # yellow
]
TRUCK_COLORS = [
    (230, 130,  40),   # orange
    (160, 120,  90),   # brown
    (200, 200,  80),   # olive
    (100, 160, 200),   # steel blue
]
MOTO_COLORS = [
    (180,  60, 220),   # purple
    (0,   230, 180),   # cyan-green
    (255, 100,  40),   # orange-red
    (220, 220,  60),   # yellow-green
]

# ── AI Algorithm Configuration ────────────────────────────────────────────────
# Active AI mode: "FUZZY" | "GA" | "QL" | "ALL"
AI_MODE = "ALL"

# ── Q-Learning hyperparameters ─────────────────────────────────────────────────
QL_ALPHA          = 0.15    # learning rate
QL_GAMMA          = 0.90    # discount factor
QL_EPSILON_START  = 0.90    # initial exploration rate
QL_EPSILON_END    = 0.05    # minimum exploration rate
QL_EPSILON_DECAY  = 0.9992  # per-step multiplicative decay
QL_QUEUE_BINS     = [0, 3, 7]  # bin thresholds: [low, medium, high)

# ── Genetic Algorithm hyperparameters ─────────────────────────────────────────
GA_POP_SIZE        = 24     # population size
GA_GENERATIONS     = 40     # number of generations per run
GA_MUTATION_SIGMA  = 15.0   # Gaussian mutation std-dev (frames)
GA_ELITE_COUNT     = 2      # elites carried forward unchanged
GA_MIN_GREEN       = 60     # minimum allowed green time (frames)
GA_MAX_GREEN       = 360    # maximum allowed green time (frames)

# ── Fuzzy Logic parameters ────────────────────────────────────────────────────
FUZZY_MAX_QUEUE    = 12     # queue depth mapped to membership 1.0
FUZZY_MAX_WAIT     = 300    # waiting frames mapped to membership 1.0
FUZZY_EXT_SHORT    = 30     # frames added for SHORT output centroid
FUZZY_EXT_MEDIUM   = 90     # frames added for MEDIUM output centroid
FUZZY_EXT_LONG     = 180    # frames added for LONG output centroid

COLORS = {
    "road": (50, 50, 50),
    "car": (0, 200, 80),
    "ambulance": (220, 40, 40),
    "bg": (30, 30, 30),
    "text": (255, 255, 255),
    "stop_line": (255, 230, 80),
    "signal_housing": (40, 40, 40),
    "signal_red_dim": (80, 30, 30),
    "signal_green_dim": (30, 80, 30),
    "signal_white_dim": (90, 90, 90),
    "signal_red_on": (255, 50, 50),
    "signal_green_on": (80, 255, 100),
    "signal_white_on": (245, 245, 245),
    "violation_flash_a": (255, 215, 70),
    "violation_flash_b": (235, 45, 55),
    "violation_alert": (255, 230, 120),
    "violation_banner_bg": (48, 12, 12),
    "violation_banner_border": (200, 70, 70),
    "dashboard_panel": (22, 24, 30),
    "dashboard_panel_border": (70, 75, 90),
    "crosswalk": (235, 235, 235),
    "pedestrian_active": (255, 220, 80),
    "ped_signal_walk_on": (180, 255, 180),
    "ped_signal_walk_dim": (50, 90, 50),
    "ped_signal_stop_on": (255, 90, 90),
    "ped_signal_stop_dim": (90, 45, 45),
    "accident_warning": (255, 80, 80),
    "accident_marker": (255, 40, 40),
}
