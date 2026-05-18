from __future__ import annotations

import math
import random

import pygame

from smart_traffic_system import config


class PedestrianAgent:
    """An animated pedestrian that walks across a crosswalk during a pedestrian phase."""

    SPEED = 1.4  # pixels per frame

    # Skin and shirt colour options for visual variety
    _SKIN = [(255, 220, 170), (210, 165, 105), (150, 100, 60), (240, 200, 160)]
    _SHIRTS = [
        (220, 60, 60), (60, 100, 220), (60, 180, 80),
        (220, 180, 40), (180, 60, 200), (60, 200, 210),
    ]

    def __init__(self, crosswalk: str, delay: int = 0):
        """
        Args:
            crosswalk: "N", "S", "E", or "W" — which crosswalk to use.
            delay: frames to wait before starting movement (stagger groups).
        """
        self.crosswalk = crosswalk
        self.done = False
        self._delay = delay
        self._anim_t = random.uniform(0.0, math.pi * 2)
        self.skin = random.choice(self._SKIN)
        self.shirt = random.choice(self._SHIRTS)
        rng = random.randint

        # Place at a random offset within the crosswalk stripe width
        if crosswalk == "N":
            self.x = float(config.INTERSECTION_LEFT - 6)
            self.y = float(config.CROSSWALK_NORTH_Y0 + rng(3, 14))
            self._dx, self._dy = self.SPEED, 0.0
            self._end = config.INTERSECTION_RIGHT + 8.0
        elif crosswalk == "S":
            self.x = float(config.INTERSECTION_RIGHT + 6)
            self.y = float(config.CROSSWALK_SOUTH_Y0 + rng(3, 14))
            self._dx, self._dy = -self.SPEED, 0.0
            self._end = config.INTERSECTION_LEFT - 8.0
        elif crosswalk == "W":
            self.x = float(config.CROSSWALK_WEST_X0 + rng(3, 14))
            self.y = float(config.INTERSECTION_TOP - 6)
            self._dx, self._dy = 0.0, self.SPEED
            self._end = config.INTERSECTION_BOTTOM + 8.0
        else:  # E
            self.x = float(config.CROSSWALK_EAST_X0 + rng(3, 14))
            self.y = float(config.INTERSECTION_BOTTOM + 6)
            self._dx, self._dy = 0.0, -self.SPEED
            self._end = config.INTERSECTION_TOP - 8.0

    def update(self) -> None:
        if self._delay > 0:
            self._delay -= 1
            return
        self.x += self._dx
        self.y += self._dy
        self._anim_t += 0.25

        if self._dx > 0 and self.x >= self._end:
            self.done = True
        elif self._dx < 0 and self.x <= self._end:
            self.done = True
        elif self._dy > 0 and self.y >= self._end:
            self.done = True
        elif self._dy < 0 and self.y <= self._end:
            self.done = True

    def draw(self, screen) -> None:
        if self._delay > 0:
            return
        x, y = int(self.x), int(self.y)
        leg = int(math.sin(self._anim_t) * 4)

        # Shadow
        pygame.draw.ellipse(screen, (20, 20, 20), (x - 4, y + 8, 8, 3))

        # Legs (animated walking stride)
        pygame.draw.line(screen, (60, 60, 80), (x, y + 5), (x - 2 - leg, y + 12), 2)
        pygame.draw.line(screen, (60, 60, 80), (x, y + 5), (x + 2 + leg, y + 12), 2)

        # Body / shirt
        pygame.draw.ellipse(screen, self.shirt, (x - 4, y - 3, 8, 9))

        # Head
        pygame.draw.circle(screen, self.skin, (x, y - 5), 4)

        # Arms swinging
        arm = int(math.cos(self._anim_t) * 3)
        pygame.draw.line(screen, self.skin, (x - 3, y), (x - 5 - arm, y + 4), 1)
        pygame.draw.line(screen, self.skin, (x + 3, y), (x + 5 + arm, y + 4), 1)
