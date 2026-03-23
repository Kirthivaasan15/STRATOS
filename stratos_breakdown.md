# STRATOS System Architecture: Complete Engineering Breakdown

---

## 1. SYSTEM OBJECTIVE

*   **Optimization Goal**: Minimize the mathematical expectation of the final finishing position at the end of the race, while maximizing the probability of position gain and minimizing traffic risk.
*   **Objective Function**: The system evaluates strategy scenarios $S$ and aims to find $s^* = \arg\min_{s \in S} \text{CompositeScore}(s)$, where the composite score is a weighted combination of:
    *   Expected finishing position: $E[\text{Pos}] = \frac{1}{N} \sum_{i=1}^{N} \text{Pos}_i$
    *   Position probability distribution penalties: Heavily penalizing scenarios with high $P90$ (90th percentile worst-case position).
    *   Traffic risk penalty: Probability of exiting pit lane into high-density traffic.
*   **Constraints**:
    *   **Tyre Compound Rules**: Must use at least two different dry compounds if the race remains dry.
    *   **Track Limits & Distance**: Race ends exactly at `total_laps`.
    *   **Time Constraints**: Strategy generation and 10,000 Monte Carlo trials must conclude within $<2.0$ seconds to ensure real-time dashboard responsiveness.
    *   **Available Pit Laps**: Decisions are constrained to an immediate look-ahead window of `current_lap + 2` to `current_lap + 16` (half range of 8).

---

## 2. INPUT DATA PIPELINE

*   **Data Sources**: Live telemetry strictly ingested from the unauthenticated OpenF1 REST API (`https://api.openf1.org/v1`).
    *   Endpoints: `/laps`, `/position`, `/pit`, `/car_data`, `/weather`, `/track_status`, `/location`.
*   **Schema (Pydantic v2)**:
    *   `LapData`: `driver_number`, `lap_number`, `sector_1_time`, `sector_2_time`, `sector_3_time`, `lap_duration`.
    *   `CarTelemetry`: `rpm`, `speed_kmh`, `throttle`, `brake`, `n_gear`, `drs`, `date`.
    *   `LocationSnapshot`: `x`, `y` coordinates.
*   **Data Latency**: Polling loop runs asynchronously. `POLL_INTERVAL_SECONDS` defaults to 3 seconds with staggered $0.5$s delays between endpoint requests to prevent HTTP 429 Too Many Requests errors. Total pipeline latency is $\sim 5-7$ seconds from real-world event to internal state update.
*   **Missing Data Handling**:
    *   Coordinates: If track layout coordinates are missing, a heuristic extracts the last 1200 data points from reference drivers (e.g., driver 1 or 44) to reconstruct the circuit map dynamically.
    *   Pace/Gap: Defaults applied (`VehicleParams(base_pace=92.0)`).
*   **Synchronization**: Deduplication is performed inside the `TelemetryStream` before updating `StateManager`. Caching by `latest_seen_lap` and strict timestamp comparisons (`curr.date > prev.date`).

---

## 3. STATE REPRESENTATION

*   **State Vector at time $t$**: Encapsulated in the immutable `RaceState` dataclass.
*   **Session State**: `session_key`, `circuit`, `total_laps`, `track_temp`, `air_temp`, `track_flag` (CLEAR, VSC, SC), `safety_car_active`.
*   **Driver State ($\mathbb{R}^{25}$ per driver)**:
    *   *Positional*: `position`, `gap_to_leader`, `gap_ahead`.
    *   *Timing*: `last_lap_time`, `best_lap_time`, `current_lap`, Sector times.
    *   *Tyre*: `stint` object (`Compound`, `stint_laps`), `pit_count`, `last_pit_lap`.
    *   *Telemetry*: `speed_kmh`, `throttle`, `brake`, `n_gear`, `rpm`, `drs`, `x`, `y`.
*   **Dimensionality**: A dense grid. 20 active drivers $\times$ 25 features + 10 global session flags $\approx$ 510 dimensions per state tick.

---

## 4. TYRE MODEL

*   **Degradation Model**: Cumulative lap time loss modeled as a piecewise linear function mapped over three phases: Stable (no wear), Linear (standard wear), and Cliff (accelerated non-linear wear).
*   **Equation**: 
    $$ \Delta t_{deg}(L) = \delta_{initial} + r_{linear} \cdot \max(0, \min(L - L_{stable}, L_{cliff} - L_{stable})) + r_{cliff} \cdot \max(0, L - L_{cliff}) $$
    where $L$ is tyre age in laps.
*   **Parameters**: Calibrated per circuit/compound via a dictionary mapping (`_PARAMS`).
    *   Example (Soft): $L_{stable}=5$, $L_{cliff}=15$, $r_{linear}=0.09$, $r_{cliff}=0.22$.
*   **Temperature Sensitivity**: Base degradation rates are augmented linearly if `track_temp > 40.0^\circ C$. $r_{adj} = r_{base} + (T - 40.0) \cdot k_{sens}$, where $k_{sens}$ is compound-specific (e.g., 0.010 for Softs).
*   **Stochasticity**: Gaussian variance applied per lap in the Monte Carlo engine: $N(\mu=\Delta t_{deg}, \sigma=0.05 + 0.005 \cdot L)$.

---

## 5. FUEL MODEL

*   **Relationship**: Linearly subtracts lap time as mass decreases.
*   **Equation**: 
    $$ \text{Fuel Improvement}(L) = (M_{start} - M_{remaining}) \cdot c_{fuel} $$
*   **Parameters**:
    *   $c_{fuel}$: `FUEL_LAP_TIME_COEFF = 0.03$ s/kg.
    *   Burn Rate: `FUEL_CONSUMPTION_PER_LAP = 1.75$ kg/lap.
    *   $M_{start}$: 105.0 kg.

---

## 6. RACE SIMULATION ENGINE

*   **Lap Simulation Step**:
    1.  **Base Calculation**: `Base Pace - Fuel Improvement(Lap) + Tyre Wear(Age, Compound)`.
    2.  **Safety Car Overlay**: Generate SC/VSC/Red Flag boolean masks via Poisson sampling. If SC is active, lap time is overwritten to $Base Pace + 35.0$ seconds.
    3.  **Noise Overlay**: Add Gaussian pace variance $N(0, \sigma_{pace})$ across an $N \times L$ numpy matrix.
    4.  **Traffic Penalty**: Apply `dirty_air_loss` if `gap_ahead < 2.0s`. Reduces time loss if DRS is available and `gap <= 1.0s`.
    5.  **Pit Stops**: If the lap matches a planned pit window, a random pit loss $N(base\_loss, 0.8)$ is added. If SC is active, pit loss is drastically reduced (35% of normal cost for SC, 55% for VSC).
*   **Vectorization**: The engine pre-computes $S \times N \times L$ (Scenarios $\times$ Trials $\times$ Laps) tensor operations using NumPy, eliminating Python `for` loops inside the trial scope.
*   **Overtakes**: Not modeled geometrically. Instead, handled temporally. A car stuck in dirty air loses time. If their simulated cumulative race time drops below the car ahead, they are assumed to have passed.

---

## 7. OPTIMIZATION ENGINE

*   **Algorithm**: Grid Search (Brute-force) Scenario Generation $\rightarrow$ Monte Carlo Simulation $\rightarrow$ Ranking.
*   **Decision Variables**:
    *   Pit Stop Lap: Range from $Lap_{curr} + 2$ to $Lap_{curr} + 16$ (step of 2).
    *   Compound Choices: Next compound $\in$ {Soft, Medium, Hard}.
    *   Number of future stops: Evaluates 0, 1, and 2 stop variants.
*   **Search Space**: Typically 100 to 250 discrete branch permutations per driver per tick.
*   **Time Complexity**: $O(|S| \cdot N_{trials} \cdot |L_{remaining}| \cdot |Drivers|)$. Using NumPy vectorization limits execution to $<2$ seconds per 10,000 trials.

---

## 8. COMPETITOR MODELING

*   **Behavior**: Dynamic, heuristic-based.
*   **Logic**: Rivals run their current compound until it hits a hardcoded maximum life limit (`SOFT: 22, MEDIUM: 35, HARD: 55`). Upon hitting the limit, they automatically pit for a fresh compound (switching to Hard if currently on Soft/Med, else Medium).
*   **Prediction Horizon**: End of the race. All competitors are simulated lap-by-lap alongside the target driver to generate a dynamic matrix of cumulative times.

---

## 9. UNCERTAINTY HANDLING

*   **Safety Car (Poisson Process)**: 
    *   Base probabilities: SC ($0.035$/lap), VSC ($0.025$/lap), Red Flag ($0.005$/lap).
    *   Circuit Mutliplier: E.g., Monaco = $2.2x$, Monza = $1.0x$.
    *   Duration: Sampled from $N(\mu=4.0, \sigma=1.8)$ laps for SC, or fixed 3 mins for VSC.
*   **Weather Changes**: Temperature fluctuations alter degradation rates directly. Rain triggers wet/intermediate compounds which carry aggressive degradation traits when misused.
*   **Confidence Intervals**: Outputs precise distributions of finishing positions (P10 best case, P50 median, P90 worst case).

---

## 10. OUTPUT

*   **STRATOS Deliverables**: An ordered list of `StrategyScore` objects for a selected driver.
*   **Format**: Contains expected finishing positions, variance, probability of undercutting rivals, traffic risk scores (density of cars at pit exit), and SC-reliance metrics.
*   **Frequency**: Recalculated constantly while dashboard is active, dependent on the background event loop polling rate (every ~5-10s).

---

## 11. PERFORMANCE

*   **Runtime**: Under $2.0$ seconds per evaluation cycle parsing 10,000 parallel universe trials for twenty drivers over remaining laps.
*   **Bottlenecks**: Peak memory throughput when creating massive Cartesian noise tensors `(n_trials * remaining_laps)`. API polling latencies strictly bounded by OpenF1 server stability.
*   **Scalability Limits**: Cannot scale past $\sim 50,000$ trials per second on standard hardware without GPU acceleration (e.g., CuPy/JAX) due to memory bandwidth limits on large float64 array broad-casting.

---

## 12. VALIDATION

*   **Accuracy Measurement**: Evaluates `position_gain_probability` (fraction of Monte Carlo runs where $Pos_{final} < Pos_{current}$).
*   **Comparison**: Compares expected Monte Carlo baseline against actual live race progression in real-time.
*   **Error Metrics**: Standard deviation of the resulting finishing position delta.

---

## 13. KNOWN LIMITATIONS

*   **Weak Overtaking Physics**: STRATOS models track positioning fundamentally as a pure time-trial math problem. It does not factor in defensive driving lines, track width, or DRS trains (beyond crude dirty-air time penalties).
*   **Zero-Sum Collisions**: The SC model injects neutralizations statistically, but does not explicitly DNF (Did Not Finish) cars that cause the SC, keeping the grid at 20 cars artificially long.
*   **Naive Rival Strategy**: Competitors use a greedy, static deterioration heuristic to trigger pit stops rather than running their own Nash Equilibrium / Game Theory optimization.
*   **Red Flag Inaccuracy**: Red flags are treated as extremely long Virtual Safety Cars rather than triggering a red-flag pit lane tyre swap and a standing grid restart, fundamentally skewing gap delta mathematics.

---

## 14. CODE ARCHITECTURE

*   **Modules**:
    1.  `stratos/ingestion/`: OpenF1 HTTP client (`OpenF1Client`), Async Poller (`TelemetryStream`), Validation (`schemas.py`).
    2.  `stratos/state/`: Single-source of truth dataclasses (`RaceState`), synchronized Mutex updates (`StateManager`).
    3.  `stratos/models/`: Physics equations for `tyre_degradation`, `vehicle_performance`, `traffic_model`, `pit_stop_model`.
    4.  `stratos/simulation/`: `RaceSimulator` handles vectorized numpy Monte Carlo execution; `safety_car` handles Poisson events.
    5.  `stratos/strategy/`: `StrategyOptimizer` builds combinatorial pit trees and scores them via `evaluator.py`.
    6.  `stratos/dashboard/`: Plotly Dash frontend components.
*   **Data Flow**: 
    OpenF1 API $\rightarrow$ (HTTPX) $\rightarrow$ `TelemetryStream` $\rightarrow$ (Pydantic Models) $\rightarrow$ `StateManager` $\rightarrow$ (`RaceState`) $\rightarrow$ `StrategyOptimizer` + `RaceSimulator` $\rightarrow$ `Dashboard`

---

## 15. SAMPLE RUN

*   **Scenario**: Lap 24, Driver 1 (Verstappen) running P1, currently on Medium tyres, gap to P2 is 3.5s.
*   **Inputs**: `RaceState(current_lap=24, total=58)`. Driver 1 stint age = 24.
*   **Generation**: `StrategyOptimizer` creates paths:
    *   Stay Out.
    *   Pit Lap 25 for Hards.
    *   Pit Lap 27 for Hards.
*   **Execution**: `RaceSimulator.run(scenario, 10000)`:
    *   *Stay Out*: Tyre degradation hits cliff phase at lap 35. Time loss exponentially increases. $E[\text{Pos}] = 4.2$.
    *   *Pit Lap 25*: Pays 23.8s pit penalty immediately. Exits P4. Laps 26-58 run on fresh Hards matching $Base Pace$. Overtakes cars ahead as they degrade or pit. $E[\text{Pos}] = 1.1$.
*   **Output**: Ranks Pit Lap 25 as the superior strategy. Dashboard flashes recommendation to pit.
