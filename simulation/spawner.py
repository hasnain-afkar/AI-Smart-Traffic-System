import random

from smart_traffic_system import config
from smart_traffic_system.models.car import Car

# Dynamic lane fetcher will be used inside spawn_car


def spawn_car() -> Car | None:
    """Randomly spawn one vehicle based on configured traffic intensity.

    Returns:
        Car | None: A newly spawned vehicle, or None for no spawn this frame.
    """
    if random.random() >= config.SPAWN_RATE:
        return None

    direction = random.choice(["down", "up", "right", "left"])
    is_emergency = random.random() < 0.03  # 3 % chance

    if is_emergency:
        vehicle_type = "car"
    else:
        vehicle_type = random.choices(
            ["car", "truck", "motorcycle"],
            weights=config.VEHICLE_TYPE_WEIGHTS,
            k=1,
        )[0]

    lane = random.randint(0, 1)

    route_intent = random.choices(
        ["straight", "left", "right"], weights=[0.68, 0.17, 0.15], k=1
    )[0]

    spawn_margin = 30

    if direction == "down":
        x = config.LANE_X_DOWN_0 if lane == 0 else config.LANE_X_DOWN_1
        y = -spawn_margin
    elif direction == "up":
        x = config.LANE_X_UP_0 if lane == 0 else config.LANE_X_UP_1
        y = config.HEIGHT + spawn_margin
    elif direction == "right":
        x = -spawn_margin
        y = config.LANE_Y_RIGHT_0 if lane == 0 else config.LANE_Y_RIGHT_1
    else:
        x = config.WIDTH + spawn_margin
        y = config.LANE_Y_LEFT_0 if lane == 0 else config.LANE_Y_LEFT_1

    return Car(x, y, direction, lane, is_emergency, route_intent, vehicle_type)
