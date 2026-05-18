# AI Smart Traffic Control System

## Overview

AI Smart Traffic Control System is a Python + Pygame traffic intersection simulator with **three fully implemented AI algorithms** — Fuzzy Logic, a Genetic Algorithm, and Q-Learning — working together in real-time for adaptive signal control. It also features emergency vehicle handling, pedestrian flow management, accident detection, and a modern command-centre dashboard with live AI metric visualisation.

Recently, the system has been upgraded to include **real-time Computer Vision** for live traffic detection using YOLOv8, and **Hardware Integration** via an ESP32 microcontroller to operate physical traffic lights.

---

## AI Algorithms

### 🟡 Fuzzy Logic Controller (`controllers/ai_engine.py → FuzzyController`)

A **Mamdani-style fuzzy inference system** that maps queue density and starvation urgency into a dynamic green-phase extension.

| Component | Detail |
|-----------|--------|
| Input 1 — **Density** | Normalised queue length for the active approach (0 – 1) |
| Input 2 — **Urgency** | Normalised waiting-frame accumulation for that approach (0 – 1) |
| Membership sets | LOW / MEDIUM / HIGH per input, using triangular & trapezoidal functions |
| Rules | 9 Mamdani rules (e.g. density=HIGH ∧ urgency=HIGH → LONG) |
| Defuzzification | Weighted centroid of SHORT (30 f) / MEDIUM (90 f) / LONG (180 f) crisp singletons |
| Output | Extra frames added to the current green phase before triggering yellow |

**Dashboard display:** live density bar, urgency bar, three-strip density membership bands (LOW/MED/HIGH), output-strength mini-bars (S/M/L), and the computed extension value.

---

### 🔵 Genetic Algorithm Optimizer (`controllers/ai_engine.py → GeneticOptimizer`)

A **micro-GA that evolves an optimal static timing plan** per direction, triggered automatically whenever the scenario changes (Reset, Rush Hour, Emergency, Normal).

| Component | Detail |
|-----------|--------|
| Chromosome | `[t_N, t_S, t_E, t_W]` — green-phase durations in frames |
| Fitness | Little's Law delay estimate — minimises total vehicle-wait across one full cycle |
| Population | 24 chromosomes |
| Generations | 40 |
| Selection | Binary tournament |
| Crossover | Single-point, 90 % rate |
| Mutation | Gaussian perturbation σ = 15 frames, clipped to [60, 360] |
| Elitism | Top 2 chromosomes preserved each generation |

**Dashboard display:** per-direction green bars (N / S / E / W with seconds label), best fitness score, generation count, and a convergence sparkline of the last 8 fitness values.

---

### 🟣 Q-Learning Agent (`controllers/ai_engine.py → QLearningAgent`)

A **tabular reinforcement-learning agent** that decides which approach receives the next green phase. It learns from every simulation tick and improves over time.

| Component | Detail |
|-----------|--------|
| State space | `(q_N_bin, q_S_bin, q_E_bin, q_W_bin)` — each ∈ {0=low, 1=med, 2=high} → **81 states** |
| Action space | 4 actions: N\_GREEN / S\_GREEN / E\_GREEN / W\_GREEN |
| Q-table | 81 × 4 matrix, optimistically initialised to 10.0 |
| Policy | ε-greedy; ε starts at 0.90, decays × 0.9992 per step down to 0.05 |
| Learning rule | Off-policy Bellman update: `Q(s,a) += α[r + γ·max Q(s',·) − Q(s,a)]` |
| Hyperparameters | α = 0.15, γ = 0.90 |
| Reward signal | `+cars_cleared − 5×violations − 1×accident_active` |
| Transfer learning | Q-table is **preserved across scenario resets** so knowledge accumulates |

**Dashboard display:** ε exploration bar, average reward bar, step counter, and a 4-bar Q-value strip for the current state (brightest bar = chosen action).

---

### How the three algorithms work together

```
Each simulation tick
│
├─ Fuzzy Logic  → computes green extension for the CURRENT active approach
│                  (modulates how long the present green lasts)
│
├─ Q-Learning   → selects the NEXT approach to give green
│                  (decides which direction goes next at transition time)
│
└─ Genetic Algo → supplies the BASE green duration used as MIN_GREEN_TIME
                   per direction (runs offline on scenario change)
```

Hard overrides (emergency vehicle, accident all-red) always take priority over AI decisions.

---

## Hardware & Computer Vision Integration

### 📹 Real-Time Detection (`vision/run_intersection.py`)
The project utilizes **YOLOv8** for live traffic detection. Through an external camera feed (such as an **Iriun Webcam** via an Android device), it continuously monitors physical intersections to dynamically alter traffic light behaviour based on real-world conditions.
- Detects **Cars, Trucks, Motorcycles**, and handles **Pedestrians**.
- Recognises **Ambulances** (emergency vehicles) to trigger immediate priority clearing of the respective lane.
- Calculates waiting time per lane and force-clears lanes that have been waiting beyond maximum thresholds.

### 🚦 ESP32 Traffic Light Controller (`arduino/traffic_light_controller.ino`)
The Python vision script communicates directly with an **ESP32 Microcontroller** over a USB Serial interface to operate a physical traffic light model.
- Parses incoming string commands (e.g., `NORTH_BLOCKED_SOUTH_WEST`, `EMERGENCY_EAST`, `PED`, `IDLE`).
- Safely manages LED pin toggles for all directions (North, South, East, West), including dedicated Pedestrian signal pins.

---

## Traffic Simulation Features

### Road & Vehicles
- **Adaptive Responsive UI** — The simulation layout automatically scales to any screen resolution up to 1080p, cleanly adjusting intersection geometry, lane widths, and UI placements.
- **Two lanes per direction** — inner (fast) and outer lane; vehicles stay assigned independently.
- **Three vehicle types** — cars (70 %), trucks (20 %), motorcycles (10 %), each with distinct size, colour palette, top speed, and following gap.
- **Per-vehicle speed variation** — Gaussian-sampled top speed per type so traffic naturally spreads out.
- **Smooth Bézier turning** — tangent-correct quadratic Bézier arcs with numerically computed arc lengths; vehicles slow to 55–70 % of top speed through corners.
- **Turn signal indicators** — orange blinkers flash on the correct side before and during every turn.
- **Gap-following physics** — acceleration, braking, and minimum bumper gap vary by vehicle type.
- **Weather speed factor** — all vehicle speeds scaled by a runtime multiplier.

### Signal Control
- AI-driven phase selection (Q-Learning direction + Fuzzy extension + GA base timing).
- Emergency vehicle priority — immediate green for the emergency approach.
- Protected pedestrian phase with queue-aware safety gating.
- Yellow → All-Red → Next-Green transitions.
- Red-light violation detection with flash animation and counter.

### Pedestrian System
- Animated agents spawn on 2–4 crosswalks when the pedestrian phase activates.
- Randomised skin/shirt colours, staggered start delays, walking-stride animation.
- Safety gating: crossing refused during high queue pressure, emergencies, or busy phases.

### Accident Handling
- Proximity collision detection for vehicles inside the intersection.
- All-red safety override, blocked-lane enforcement, accident marker at impact point.

---

## Dashboard & Controls

### Left Panel — AI Algorithms (orange border)
Three collapsible sections showing live metrics for Fuzzy Logic, GA, and Q-Learning every frame.

### Right Panel — Traffic Analytics (blue border)
Live vehicle count, active green direction, total wait count, violations, emergencies, and throughput bar. Hover the info dot for per-direction queue breakdown.

### Top Header
Simulation clock, speed multiplier, running/paused status, current scenario mode, and keyboard hint.

### Toast Notifications
Event-driven toasts for emergencies, accidents, violations, pedestrian phases, and scenario changes.

---

## Technologies Used

| Technology | Role |
|------------|------|
| Python 3.10+ | Core language |
| Pygame | Rendering, event loop, real-time display |
| YOLOv8 & OpenCV | Real-time computer vision, object detection, and tracking |
| ESP32 & Arduino C++ | Hardware serial control for physical traffic light models |
| Fuzzy Logic (Mamdani) | Adaptive green-phase duration |
| Genetic Algorithm | Offline optimal timing plan per direction |
| Q-Learning (RL) | Online adaptive approach selection |
| Quadratic Bézier curves | Physics-accurate vehicle turning arcs |
| Object-Oriented Programming | Vehicle, controller, agent, renderer classes |

---

## How To Run

1. Install Python 3.10+.
2. Install dependencies:
   ```
   pip install -r requirements.txt
   ```
3. Start the simulation:
   ```
   python main.py
   ```
   *(To run the live vision detection with the ESP32 hardware, run `python vision/run_intersection.py` instead).*

---

## Controls

### Keyboard
| Key | Action |
|-----|--------|
| `P` | Request pedestrian crossing |
| `Space` | Pause / Resume simulation |
| `Tab` | Show / Hide analytics panels |

### On-Screen Buttons
| Button | Effect |
|--------|--------|
| Start | Resume simulation |
| Pause | Pause simulation |
| Reset | Clear vehicles, reset counters; triggers GA re-optimise |
| Rush Hour | High spawn rate, sim speed ×1.3; triggers GA re-optimise |
| Emergency | High spawn rate, speed factor 0.85; triggers GA re-optimise |
| Accident | Trigger accident test at intersection centre |
| Pedestrian | Increase pedestrian demand rate |
| Normal Mode | Restore baseline rates; triggers GA re-optimise |

---

## Project Structure

```
smart_traffic_system/
├── main.py                          # Entry point, main loop, AI integration
├── config.py                        # All constants: geometry, timings, colours,
│                                    #   vehicle params, AI hyperparameters
├── arduino/
│   └── traffic_light_controller.ino # ESP32 serial traffic light controller
├── controllers/
│   ├── ai_engine.py                 # ★ FuzzyController, GeneticOptimizer,
│   │                                #     QLearningAgent, AIEngine facade
│   └── traffic_controller.py        # Signal phase state machine (Yellow/Red/Green)
├── models/
│   ├── car.py                       # Vehicle entity: physics, Bézier turning, rendering
│   └── pedestrian.py                # Animated pedestrian agent
├── simulation/
│   ├── spawner.py                   # Multi-lane, multi-type vehicle spawning
│   └── environment.py               # Environment container
├── detection/
│   └── detection_simulator.py       # Pedestrian demand and accident detection
├── vision/
│   └── run_intersection.py          # Real-time YOLO detection and hardware link
└── ui/
    ├── renderer.py                  # Road, lane markings, signals, crosswalks
    └── dashboard.py                 # AI panel, analytics panel, HUD, toasts
```

---

## AI Hyperparameters (`config.py`)

### Q-Learning
| Parameter | Value | Notes |
|-----------|-------|-------|
| `QL_ALPHA` | 0.15 | Learning rate |
| `QL_GAMMA` | 0.90 | Discount factor |
| `QL_EPSILON_START` | 0.90 | Initial exploration rate |
| `QL_EPSILON_END` | 0.05 | Minimum exploration rate |
| `QL_EPSILON_DECAY` | 0.9992 | Per-step multiplicative decay |
| Queue bins | [0, 3, 7] | Thresholds for low / medium / high |

### Genetic Algorithm
| Parameter | Value | Notes |
|-----------|-------|-------|
| `GA_POP_SIZE` | 24 | Population size |
| `GA_GENERATIONS` | 40 | Generations per run |
| `GA_MUTATION_SIGMA` | 15.0 | Gaussian mutation std-dev (frames) |
| `GA_ELITE_COUNT` | 2 | Elites preserved per generation |
| `GA_MIN_GREEN` | 60 | Minimum green time (frames) |
| `GA_MAX_GREEN` | 360 | Maximum green time (frames) |

### Fuzzy Logic
| Parameter | Value | Notes |
|-----------|-------|-------|
| `FUZZY_MAX_QUEUE` | 12 | Queue depth → membership 1.0 |
| `FUZZY_MAX_WAIT` | 300 | Wait frames → membership 1.0 |
| `FUZZY_EXT_SHORT` | 30 f | SHORT output centroid |
| `FUZZY_EXT_MEDIUM` | 90 f | MEDIUM output centroid |
| `FUZZY_EXT_LONG` | 180 f | LONG output centroid |

---

## Simulation Parameters (`config.py`)
| Parameter | Value | Notes |
|-----------|-------|-------|
| Lane count | 2 per direction | Inner + outer |
| Car top speed | ~1.55 px/frame | Gaussian-sampled ±0.18 |
| Truck top speed | ~1.10 px/frame | Gaussian-sampled ±0.12 |
| Motorcycle top speed | ~1.90 px/frame | Gaussian-sampled ±0.22 |
| Spawn rate (normal) | 1.5 % per frame | ~0.9 vehicles/second |
| Min green time | 120 frames | ~2 s at 60 FPS |
| Max green time | 240 frames | ~4 s at 60 FPS |
| Pedestrian phase | 180 frames | ~3 s |

---

## Future Improvements
- Multi-intersection network with spillback propagation
- Deep Q-Network (DQN) upgrade for continuous state space
- Protected left-turn phase (dedicated LTG signal head)
- Data export and long-run analytics logging
- REST API and web dashboard integration