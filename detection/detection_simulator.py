import random

from smart_traffic_system import config


def detect_pedestrian():
    """Simulate random pedestrian crossing demand."""
    return random.random() < config.PEDESTRIAN_TRIGGER_RATE


def _inside_intersection(car) -> bool:
    """Return True when a vehicle overlaps the intersection bounds."""
    return (
        car.x + car.w > config.INTERSECTION_LEFT
        and car.x < config.INTERSECTION_RIGHT
        and car.y + car.h > config.INTERSECTION_TOP
        and car.y < config.INTERSECTION_BOTTOM
    )


def _overlap_or_close(c1, c2) -> bool:
    """Detect collision or near-collision proximity for two vehicles."""
    overlap = (
        c1.x < c2.x + c2.w
        and c1.x + c1.w > c2.x
        and c1.y < c2.y + c2.h
        and c1.y + c1.h > c2.y
    )
    if overlap:
        return True

    cx1 = c1.x + c1.w / 2.0
    cy1 = c1.y + c1.h / 2.0
    cx2 = c2.x + c2.w / 2.0
    cy2 = c2.y + c2.h / 2.0
    return abs(cx1 - cx2) < 12 and abs(cy1 - cy2) < 12


def detect_accident_event(cars):
    """Detect accident-like events among vehicles near the intersection.

    Returns:
        dict | None: Event payload with point, lane, and pair identifier.
    """
    for i, c1 in enumerate(cars):
        for c2 in cars[i + 1 :]:
            if not (_inside_intersection(c1) or _inside_intersection(c2)):
                continue
            if not _overlap_or_close(c1, c2):
                continue
            return {
                "point": (
                    int((c1.x + c2.x + c1.w / 2.0 + c2.w / 2.0) / 2.0),
                    int((c1.y + c2.y + c1.h / 2.0 + c2.h / 2.0) / 2.0),
                ),
                "affected_lane": (c1.direction, c1.lane),
                "pair_key": tuple(sorted((id(c1), id(c2)))),
            }
    return None


def detect_accident(cars):
    """Return True if any accident event is currently detected."""
    return detect_accident_event(cars) is not None