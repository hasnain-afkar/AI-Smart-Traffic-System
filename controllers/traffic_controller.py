from smart_traffic_system import config


class TrafficController:
    """State machine that coordinates adaptive traffic signals."""

    def __init__(self):
        self.current_signal = "N_GREEN"
        self.phase_timer = config.MIN_GREEN_TIME
        self._active_approach = "N"
        self._green_elapsed = 0
        self._pedestrian_requested = False
        self._pedestrian_crossing_timer = 0
        self._waiting = {k: 0 for k in ("N", "S", "E", "W")}

    @property
    def pedestrian_crossing_active(self) -> bool:
        """Return True when the controller is in pedestrian crossing phase."""
        return self.current_signal == "PEDESTRIAN"

    def request_pedestrian_crossing(self) -> None:
        """Queue a pedestrian phase to run at the next safe transition."""
        if self.current_signal != "PEDESTRIAN":
            self._pedestrian_requested = True

    def _choose_next_approach(
        self, queue_lengths: dict[str, int], emergency_approach: str | None
    ) -> str:
        """Choose next green direction from queue pressure and waiting age."""
        if emergency_approach:
            return emergency_approach
        best = self._active_approach
        best_score = -1
        for approach in ("N", "S", "E", "W"):
            q = int(queue_lengths.get(approach, 0))
            score = q * 10 + self._waiting[approach]
            if score > best_score:
                best_score = score
                best = approach
        return best

    def _start_yellow(self) -> None:
        """Move current active approach from green to yellow phase."""
        self.current_signal = f"YELLOW_{self._active_approach}"
        self.phase_timer = config.YELLOW_TIME

    def tick(
        self,
        queue_lengths: dict[str, int],
        emergency_approach: str | None = None,
        force_all_red: bool = False,
    ) -> None:
        """Advance controller by one simulation frame.

        Args:
            queue_lengths: Queue counts by approach key (N/S/E/W).
            emergency_approach: Optional emergency direction to prioritize.
            force_all_red: Forces all-red mode during safety events.
        """
        # Track waiting time to avoid starvation of low-volume approaches.
        for approach in ("N", "S", "E", "W"):
            if approach == self._active_approach and self.current_signal.endswith("_GREEN"):
                self._waiting[approach] = 0
            elif int(queue_lengths.get(approach, 0)) > 0:
                self._waiting[approach] += 1

        if self._pedestrian_crossing_timer > 0:
            # Active pedestrian cycle overrides vehicle phases.
            self.current_signal = "PEDESTRIAN"
            self._pedestrian_crossing_timer -= 1
            self.phase_timer = self._pedestrian_crossing_timer
            return

        if force_all_red:
            # External safety override (e.g., accident all-red).
            self.current_signal = "ALL_RED"
            self.phase_timer = config.ALL_RED_CLEARANCE_TIME
            return

        if self.current_signal.startswith("YELLOW_"):
            self.phase_timer -= 1
            if self.phase_timer <= 0:
                self.current_signal = "ALL_RED"
                self.phase_timer = config.ALL_RED_CLEARANCE_TIME
            return

        if self.current_signal == "ALL_RED":
            self.phase_timer -= 1
            if self.phase_timer <= 0 and self._pedestrian_requested:
                self._pedestrian_requested = False
                self.current_signal = "PEDESTRIAN"
                self._pedestrian_crossing_timer = config.PEDESTRIAN_CROSSING_TIME
                self.phase_timer = self._pedestrian_crossing_timer
            elif self.phase_timer <= 0:
                self._active_approach = self._choose_next_approach(
                    queue_lengths, emergency_approach
                )
                self.current_signal = f"{self._active_approach}_GREEN"
                self.phase_timer = config.MIN_GREEN_TIME
                self._green_elapsed = 0
            return

        # Green phase (single approach active).
        self._green_elapsed += 1
        self.phase_timer -= 1
        if self._pedestrian_requested and self.phase_timer <= 0:
            self._start_yellow()
            return

        if (
            emergency_approach
            and emergency_approach != self._active_approach
            and self.phase_timer <= 0
        ):
            self._start_yellow()
            return

        if self.phase_timer <= 0:
            next_approach = self._choose_next_approach(queue_lengths, emergency_approach)
            if (
                next_approach == self._active_approach
                and self._green_elapsed < config.MAX_GREEN_TIME
                and int(queue_lengths.get(self._active_approach, 0)) > 0
            ):
                self.phase_timer = 30
            else:
                self._start_yellow()
