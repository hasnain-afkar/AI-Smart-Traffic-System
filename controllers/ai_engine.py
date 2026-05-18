"""
AI Engine – Three real AI algorithms for adaptive traffic signal control.

Algorithms
----------
1. FuzzyController   – Mamdani fuzzy inference; maps queue density + wait
                       pressure → adaptive green-phase extension (frames).
2. GeneticOptimizer  – Micro-GA that evolves optimal per-direction green
                       durations whenever the scenario changes.
3. QLearningAgent    – Tabular Q-learning (81 states × 4 actions); learns
                       which approach to prioritise from reward feedback.

AIEngine facade coordinates all three and surfaces live statistics for
the dashboard renderer.
"""

from __future__ import annotations

import math
import random

try:
    from smart_traffic_system import config
except ModuleNotFoundError:
    import config

try:
    from smart_traffic_system.utils.helpers import clamp as _clamp
except ModuleNotFoundError:
    from utils.helpers import clamp as _clamp


# ══════════════════════════════════════════════════════════════════════════════
#  HELPER UTILITIES
# ══════════════════════════════════════════════════════════════════════════════

def _tri(x: float, a: float, b: float, c: float) -> float:
    """Triangular membership function on [a, b, c]."""
    if x <= a or x >= c:
        return 0.0
    if x <= b:
        return (x - a) / (b - a) if b != a else 1.0
    return (c - x) / (c - b) if c != b else 1.0


def _trap(x: float, a: float, b: float, c: float, d: float) -> float:
    """Trapezoidal membership function on [a, b, c, d]."""
    if x <= a or x >= d:
        return 0.0
    if x <= b:
        return (x - a) / (b - a) if b != a else 1.0
    if x <= c:
        return 1.0
    return (d - x) / (d - c) if d != c else 1.0





# ══════════════════════════════════════════════════════════════════════════════
#  1. FUZZY LOGIC CONTROLLER
# ══════════════════════════════════════════════════════════════════════════════

class FuzzyController:
    """
    Mamdani-style fuzzy inference system.

    Inputs
    ------
    density  : float  0–1  (normalized queue length for the active approach)
    urgency  : float  0–1  (normalized waiting time = starvation pressure)

    Output
    ------
    extension : int  frames to ADD to the base MIN_GREEN_TIME for this phase.

    Membership functions
    --------------------
    Density  : LOW  MEDIUM  HIGH   (triangular / trapezoidal)
    Urgency  : LOW  MEDIUM  HIGH
    Extension: SHORT  MEDIUM  LONG  (crisp centroids via centroid defuzz)

    Rules (Mamdani min-of-antecedent → max-of-rules aggregation)
    -------------------------------------------------------------
    R1: density=HIGH   AND urgency=HIGH   → LONG
    R2: density=HIGH   AND urgency=MEDIUM → LONG
    R3: density=MEDIUM AND urgency=HIGH   → LONG
    R4: density=HIGH   AND urgency=LOW    → MEDIUM
    R5: density=MEDIUM AND urgency=MEDIUM → MEDIUM
    R6: density=LOW    AND urgency=HIGH   → MEDIUM
    R7: density=MEDIUM AND urgency=LOW    → SHORT
    R8: density=LOW    AND urgency=MEDIUM → SHORT
    R9: density=LOW    AND urgency=LOW    → SHORT
    """

    # ── Input membership functions ─────────────────────────────────────────
    @staticmethod
    def _density_low(d: float) -> float:
        return _trap(d, 0.0, 0.0, 0.25, 0.50)

    @staticmethod
    def _density_medium(d: float) -> float:
        return _tri(d, 0.25, 0.50, 0.75)

    @staticmethod
    def _density_high(d: float) -> float:
        return _trap(d, 0.50, 0.75, 1.0, 1.0)

    @staticmethod
    def _urgency_low(u: float) -> float:
        return _trap(u, 0.0, 0.0, 0.25, 0.50)

    @staticmethod
    def _urgency_medium(u: float) -> float:
        return _tri(u, 0.25, 0.50, 0.75)

    @staticmethod
    def _urgency_high(u: float) -> float:
        return _trap(u, 0.50, 0.75, 1.0, 1.0)

    # ── Last computed membership degrees (for dashboard display) ───────────
    def __init__(self) -> None:
        self.last_density: float = 0.0
        self.last_urgency: float = 0.0
        self.last_d_low: float = 0.0
        self.last_d_med: float = 0.0
        self.last_d_high: float = 0.0
        self.last_u_low: float = 0.0
        self.last_u_med: float = 0.0
        self.last_u_high: float = 0.0
        self.last_extension: int = config.FUZZY_EXT_SHORT
        self.last_out_short: float = 0.0
        self.last_out_medium: float = 0.0
        self.last_out_long: float = 0.0

    def compute_extension(
        self,
        queue_count: int,
        waiting_frames: int,
    ) -> int:
        """Return green-phase extension in frames for the active approach."""
        density = _clamp(queue_count / config.FUZZY_MAX_QUEUE, 0.0, 1.0)
        urgency = _clamp(waiting_frames / config.FUZZY_MAX_WAIT, 0.0, 1.0)

        d_low  = self._density_low(density)
        d_med  = self._density_medium(density)
        d_high = self._density_high(density)
        u_low  = self._urgency_low(urgency)
        u_med  = self._urgency_medium(urgency)
        u_high = self._urgency_high(urgency)

        # Rule firing strengths (min of antecedents)
        r_long   = max(
            min(d_high, u_high),
            min(d_high, u_med),
            min(d_med,  u_high),
        )
        r_medium = max(
            min(d_high, u_low),
            min(d_med,  u_med),
            min(d_low,  u_high),
        )
        r_short  = max(
            min(d_med,  u_low),
            min(d_low,  u_med),
            min(d_low,  u_low),
        )

        # Centroid defuzzification (weighted centroid of crisp singleton outputs)
        c_short  = config.FUZZY_EXT_SHORT
        c_medium = config.FUZZY_EXT_MEDIUM
        c_long   = config.FUZZY_EXT_LONG
        total_strength = r_short + r_medium + r_long
        if total_strength < 1e-6:
            extension = c_short
        else:
            extension = int(
                (r_short * c_short + r_medium * c_medium + r_long * c_long)
                / total_strength
            )

        # Cache for dashboard
        self.last_density   = density
        self.last_urgency   = urgency
        self.last_d_low     = d_low
        self.last_d_med     = d_med
        self.last_d_high    = d_high
        self.last_u_low     = u_low
        self.last_u_med     = u_med
        self.last_u_high    = u_high
        self.last_extension = extension
        self.last_out_short  = r_short
        self.last_out_medium = r_medium
        self.last_out_long   = r_long

        return extension

    def get_stats(self) -> dict:
        return {
            "density":    self.last_density,
            "urgency":    self.last_urgency,
            "d_low":      self.last_d_low,
            "d_med":      self.last_d_med,
            "d_high":     self.last_d_high,
            "u_low":      self.last_u_low,
            "u_med":      self.last_u_med,
            "u_high":     self.last_u_high,
            "out_short":  self.last_out_short,
            "out_medium": self.last_out_medium,
            "out_long":   self.last_out_long,
            "extension":  self.last_extension,
        }


# ══════════════════════════════════════════════════════════════════════════════
#  2. GENETIC ALGORITHM OPTIMIZER
# ══════════════════════════════════════════════════════════════════════════════

class GeneticOptimizer:
    """
    Micro-Genetic Algorithm that finds an optimal static signal plan.

    Chromosome
    ----------
    [t_N, t_S, t_E, t_W]  – green-phase duration (frames) for each approach.

    Fitness
    -------
    Minimize estimated total vehicle-delay using Little's Law approximation:
        delay ≈ sum_over_approaches( queue_i × wait_factor_i )
    where wait_factor_i = (cycle_time - t_i) / cycle_time.

    Operators
    ---------
    Selection : binary tournament
    Crossover : single-point on gene list
    Mutation  : Gaussian perturbation, clipped to [GA_MIN_GREEN, GA_MAX_GREEN]
    Elitism   : top GA_ELITE_COUNT chromosomes preserved each generation
    """

    APPROACHES = ("N", "S", "E", "W")

    def __init__(self) -> None:
        self._plan: dict[str, int] = {a: config.MIN_GREEN_TIME for a in self.APPROACHES}
        self._fitness_history: list[float] = []
        self._last_queues: dict[str, float] = {a: 0.0 for a in self.APPROACHES}
        self._generation: int = 0
        self._best_fitness: float = float("inf")
        self._ran: bool = False

    # ── Internal GA helpers ────────────────────────────────────────────────

    def _random_chromosome(self) -> list[float]:
        return [
            random.uniform(config.GA_MIN_GREEN, config.GA_MAX_GREEN)
            for _ in self.APPROACHES
        ]

    def _fitness(self, chrom: list[float], avg_queues: dict[str, float]) -> float:
        """Lower is better. Estimate total delay across all approaches."""
        cycle = sum(chrom) + len(chrom) * config.YELLOW_TIME
        total_delay = 0.0
        for i, approach in enumerate(self.APPROACHES):
            t_i = chrom[i]
            q_i = avg_queues.get(approach, 0.0)
            # Vehicles waiting during the red portion of the cycle
            red_fraction = max(0.0, (cycle - t_i) / cycle)
            total_delay += q_i * red_fraction * cycle
        return total_delay

    def _tournament(
        self, pop: list[list[float]], fits: list[float]
    ) -> list[float]:
        a, b = random.sample(range(len(pop)), 2)
        return pop[a] if fits[a] < fits[b] else pop[b]

    def _crossover(
        self, p1: list[float], p2: list[float]
    ) -> tuple[list[float], list[float]]:
        if random.random() < 0.9 and len(p1) > 1:
            pt = random.randint(1, len(p1) - 1)
            return p1[:pt] + p2[pt:], p2[:pt] + p1[pt:]
        return p1[:], p2[:]

    def _mutate(self, chrom: list[float]) -> list[float]:
        return [
            _clamp(
                g + random.gauss(0, config.GA_MUTATION_SIGMA),
                config.GA_MIN_GREEN,
                config.GA_MAX_GREEN,
            )
            for g in chrom
        ]

    # ── Public API ─────────────────────────────────────────────────────────

    def run(self, avg_queues: dict[str, float]) -> None:
        """Execute one full GA run and store the resulting optimal plan."""
        self._last_queues = dict(avg_queues)
        pop = [self._random_chromosome() for _ in range(config.GA_POP_SIZE)]
        fits = [self._fitness(c, avg_queues) for c in pop]
        self._fitness_history.clear()
        self._generation = 0

        for _ in range(config.GA_GENERATIONS):
            # Elitism
            sorted_pairs = sorted(zip(fits, pop), key=lambda x: x[0])
            new_pop: list[list[float]] = [p for _, p in sorted_pairs[: config.GA_ELITE_COUNT]]
            new_fits: list[float] = [f for f, _ in sorted_pairs[: config.GA_ELITE_COUNT]]

            while len(new_pop) < config.GA_POP_SIZE:
                p1 = self._tournament(pop, fits)
                p2 = self._tournament(pop, fits)
                c1, c2 = self._crossover(p1, p2)
                c1, c2 = self._mutate(c1), self._mutate(c2)
                new_pop.extend([c1, c2])
                new_fits.extend([
                    self._fitness(c1, avg_queues),
                    self._fitness(c2, avg_queues),
                ])

            pop  = new_pop[: config.GA_POP_SIZE]
            fits = new_fits[: config.GA_POP_SIZE]
            self._fitness_history.append(min(fits))
            self._generation += 1

        best_idx = min(range(len(fits)), key=lambda i: fits[i])
        best = pop[best_idx]
        self._best_fitness = fits[best_idx]
        self._plan = {
            approach: int(round(best[i]))
            for i, approach in enumerate(self.APPROACHES)
        }
        self._ran = True

    def green_time_for(self, approach: str) -> int:
        """Return GA-optimised green time for the given approach."""
        return self._plan.get(approach, config.MIN_GREEN_TIME)

    def get_stats(self) -> dict:
        return {
            "plan":          dict(self._plan),
            "best_fitness":  self._best_fitness,
            "generation":    self._generation,
            "ran":           self._ran,
            "fit_history":   self._fitness_history[-8:],  # last 8 gen values
        }


# ══════════════════════════════════════════════════════════════════════════════
#  3. Q-LEARNING AGENT
# ══════════════════════════════════════════════════════════════════════════════

class QLearningAgent:
    """
    Tabular Q-learning for traffic signal control.

    State space
    -----------
    (q_N_bin, q_S_bin, q_E_bin, q_W_bin)  each ∈ {0=low, 1=medium, 2=high}
    → 3^4 = 81 discrete states.

    Action space
    ------------
    0=N  1=S  2=E  3=W  (which approach gets the next green phase)

    Q-table
    -------
    81 × 4 matrix of floats, initialised to optimistic 10.0 to encourage
    early exploration.

    Reward
    ------
    Each tick:  +cars_cleared  – 5 × violations  – 1 × accident_active

    Update rule  (off-policy, Bellman)
    -----------
    Q(s,a) += α × [r + γ × max_a' Q(s',a') − Q(s,a)]
    """

    APPROACHES     = ("N", "S", "E", "W")
    N_STATES       = 81   # 3^4
    N_ACTIONS      = 4

    def __init__(self) -> None:
        # Optimistic initialisation encourages exploration early on
        self._q: list[list[float]] = [
            [10.0] * self.N_ACTIONS for _ in range(self.N_STATES)
        ]
        self._epsilon:  float = config.QL_EPSILON_START
        self._alpha:    float = config.QL_ALPHA
        self._gamma:    float = config.QL_GAMMA
        self._steps:    int   = 0
        self._last_state:  int | None = None
        self._last_action: int | None = None
        self._cumulative_reward: float = 0.0
        self._last_reward: float = 0.0
        self._last_q_vals: list[float] = [0.0] * self.N_ACTIONS

    # ── State discretization ───────────────────────────────────────────────

    @staticmethod
    def _bin(count: int) -> int:
        thresholds = config.QL_QUEUE_BINS
        if count < thresholds[1]:
            return 0
        if count < thresholds[2]:
            return 1
        return 2

    @classmethod
    def _encode_state(cls, queues: dict[str, int]) -> int:
        b_n = cls._bin(queues.get("N", 0))
        b_s = cls._bin(queues.get("S", 0))
        b_e = cls._bin(queues.get("E", 0))
        b_w = cls._bin(queues.get("W", 0))
        return b_n * 27 + b_s * 9 + b_e * 3 + b_w

    # ── ε-greedy policy ────────────────────────────────────────────────────

    def _select_action(self, state: int) -> int:
        if random.random() < self._epsilon:
            return random.randrange(self.N_ACTIONS)
        q_row = self._q[state]
        return max(range(self.N_ACTIONS), key=lambda a: q_row[a])

    # ── Q-table update ─────────────────────────────────────────────────────

    def _update(self, s: int, a: int, r: float, s_next: int) -> None:
        q_sa    = self._q[s][a]
        q_max   = max(self._q[s_next])
        td_target = r + self._gamma * q_max
        self._q[s][a] += self._alpha * (td_target - q_sa)

    # ── Public API ─────────────────────────────────────────────────────────

    def decide(self, queues: dict[str, int]) -> str:
        """
        Choose the next approach to give green based on current Q-values.
        Returns one of 'N', 'S', 'E', 'W'.
        """
        state  = self._encode_state(queues)
        action = self._select_action(state)
        self._last_state  = state
        self._last_action = action
        self._last_q_vals = self._q[state][:]
        return self.APPROACHES[action]

    def learn(
        self,
        queues_next: dict[str, int],
        reward: float,
    ) -> None:
        """
        Apply one Q-learning update given the next observed state and reward.
        Call this every simulation tick after the environment has stepped.
        """
        if self._last_state is None or self._last_action is None:
            return
        s_next = self._encode_state(queues_next)
        self._update(self._last_state, self._last_action, reward, s_next)
        self._cumulative_reward += reward
        self._last_reward = reward
        self._steps += 1
        # Epsilon decay
        self._epsilon = max(
            config.QL_EPSILON_END,
            self._epsilon * config.QL_EPSILON_DECAY,
        )

    def reset(self) -> None:
        """Preserve learned Q-table across scenario resets (transfer learning)."""
        # We intentionally keep _q across resets so knowledge transfers.
        self._last_state  = None
        self._last_action = None
        self._cumulative_reward = 0.0
        self._steps = 0

    def get_stats(self) -> dict:
        return {
            "epsilon":          self._epsilon,
            "steps":            self._steps,
            "cumulative_reward": self._cumulative_reward,
            "last_reward":      self._last_reward,
            "last_action":      self._last_action,
            "last_q_vals":      self._last_q_vals[:],
            "last_state":       self._last_state,
        }


# ══════════════════════════════════════════════════════════════════════════════
#  4. AI ENGINE FACADE
# ══════════════════════════════════════════════════════════════════════════════

class AIEngine:
    """
    Facade that coordinates all three AI algorithms and exposes a clean
    interface to the main simulation loop.

    Usage (per-tick)
    ----------------
    1.  Call  `engine.decide(queues, waiting, active_approach)` to get the
        recommended next approach and fuzzy green-time extension.
    2.  Call  `engine.learn(queues_next, cars_cleared, violations, accident)`
        to update the Q-learning agent.
    3.  Call  `engine.run_ga(avg_queues)` when the scenario changes.
    4.  Call  `engine.get_stats()` for dashboard data.
    """

    APPROACHES = ("N", "S", "E", "W")

    def __init__(self) -> None:
        self.fuzzy = FuzzyController()
        self.ga    = GeneticOptimizer()
        self.ql    = QLearningAgent()
        self._mode = config.AI_MODE
        self._recommended_approach: str = "N"
        self._recommended_extension: int = config.FUZZY_EXT_SHORT

    # ── Main per-tick decision ─────────────────────────────────────────────

    def decide(
        self,
        queues:          dict[str, int],
        waiting_frames:  dict[str, int],
        active_approach: str,
    ) -> tuple[str, int]:
        """
        Return (recommended_approach, green_extension_frames).

        recommended_approach : the approach the AI thinks should be green next.
        green_extension_frames : extra frames to add to the current green phase.
        """
        # ── Q-Learning: pick next approach ────────────────────────────────
        ql_approach = self.ql.decide(queues)

        # ── Fuzzy Logic: compute green extension for active approach ───────
        q_active  = queues.get(active_approach, 0)
        wf_active = waiting_frames.get(active_approach, 0)
        fuzzy_ext = self.fuzzy.compute_extension(q_active, wf_active)

        # ── Combine: QL picks direction, Fuzzy modulates phase length ──────
        self._recommended_approach  = ql_approach
        self._recommended_extension = fuzzy_ext

        return ql_approach, fuzzy_ext

    def learn(
        self,
        queues_next:  dict[str, int],
        cars_cleared: int,
        violations:   int,
        accident:     bool,
    ) -> None:
        """Update Q-learning agent with the reward from the last tick."""
        reward = (
            cars_cleared * 1.0
            - violations * 5.0
            - (1.0 if accident else 0.0)
        )
        self.ql.learn(queues_next, reward)

    def run_ga(self, avg_queues: dict[str, float]) -> None:
        """Re-run the GA optimizer (call on scenario change / reset)."""
        self.ga.run(avg_queues)

    def reset_episode(self) -> None:
        """Partial reset: preserve Q-table but clear episode counters."""
        self.ql.reset()

    # ── Stats for dashboard ────────────────────────────────────────────────

    def get_stats(self) -> dict:
        return {
            "mode":    self._mode,
            "fuzzy":   self.fuzzy.get_stats(),
            "ga":      self.ga.get_stats(),
            "ql":      self.ql.get_stats(),
            "approach": self._recommended_approach,
        }
