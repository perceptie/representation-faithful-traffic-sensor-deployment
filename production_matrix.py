"""Prespecified urban benchmark workloads. Row order never uses results or P/Q differences."""
from __future__ import annotations
from dataclasses import asdict, dataclass

CITIES = ("Winterswijk", "Manhattan", "Amsterdam", "Utrecht", "Rotterdam")
SEEDS = (20261130, 20261131, 20261132)
MAIN = (("Unif", "Unit"), ("Esc", "Unit"), ("Prox", "Unit"), ("Esc", "Hetero"),
        ("Prox", "Hetero"), ("Esc", "Port"))
RADIUS_REGIMES = (("Esc", "Hetero"), ("Prox", "Unit"))
RADII = (15, 20, 30, 50)
EXACT = ("PACE-Opt", "Hub-Opt", "Naive-Benders")
GREEDY = ("PACE-Greedy", "Degree", "OD-Freq")
COMPACT = "Compact-MILP-Env"
STAGES = {"exp1": "exp1_mincost", "exp2": "exp2_maxcov", "exp3": "exp3_radius_recourse",
          "exp4": "exp4_ablation", "exp5": "exp5_scaling"}


@dataclass(frozen=True)
class Case:
    part: str
    city: str
    regime: str
    cost: str
    seed: int
    radius: int = 20
    queries: int = 25
    ratio: float = 0.5
    fixed: int | None = None
    grid_n: int | None = None
    avg_ports: int | None = None

    @property
    def key(self):
        return "_".join(str(v) for v in asdict(self).values())

    @property
    def sparse(self):
        return self.part == "3c"

    @property
    def structural(self):
        return self.part == "3b"

    @property
    def reference(self):
        return self.city, self.regime, self.cost, self.seed, self.radius, self.queries

    @property
    def methods(self):
        compact = False
        if self.part == "1":
            compact = self.seed == SEEDS[0] and self.cost == "Unit"
        elif self.part == "2":
            compact = (self.seed == SEEDS[0] and self.ratio == .5 and
                       (self.regime, self.cost) in (("Esc", "Unit"), ("Prox", "Unit")))
        if self.part in ("1", "2"):
            return EXACT + GREEDY + ((COMPACT,) if compact else ())
        if self.part in ("3a", "5b_phase"):
            return EXACT[:2]
        if self.part == "3c":
            return EXACT + GREEDY[:1]
        if self.part == "4":
            return tuple("V" + str(i) for i in range(5))
        if self.part == "5a":
            return ("PACE-Opt", "Naive-Benders", "PACE-Greedy") + ((COMPACT,) if self.queries <= 25 else ())
        if self.part == "5b_size":
            return ("PACE-Opt", "Naive-Benders", COMPACT)
        return ()

    @property
    def modes(self):
        if self.part == "3b":
            return ()
        if self.part == "2" or self.fixed:
            return ("max_cov",)
        if self.part in ("1", "5a", "5b_size") or (self.part == "3a" and self.seed != SEEDS[0]):
            return ("min_cost",)
        return ("min_cost", "max_cov")

    @property
    def recourse(self):
        return self.part in ("1", "3a", "5b_phase")

    @property
    def limit(self):
        return 120 if self.part.startswith("5") else 90


def matrix(stage):
    if stage == "exp1":
        cases = [Case("1", c, w, k, s) for c in CITIES for w, k in MAIN for s in SEEDS]
    elif stage == "exp2":
        cases = [Case("2", c, w, k, s) for c in CITIES for w, k in MAIN[:4] for s in SEEDS]
        cases += [Case("2", c, w, k, SEEDS[0], ratio=b)
                  for c in CITIES for w, k in RADIUS_REGIMES for b in (.25, .75)]
    elif stage == "exp3":
        cases = [Case("3a", c, w, k, s, r) for c in CITIES for r in RADII
                 for w, k in RADIUS_REGIMES for s in SEEDS]
        cases += [Case("3b", c, "Unif", "Unit", SEEDS[0], r) for c in CITIES for r in RADII]
        cases += [Case("3c", "Amsterdam", w, "Unit", s) for w in ("Unif", "Esc", "Prox") for s in SEEDS]
        cases += [Case("3c", "Rotterdam", w, "Unit", s, fixed=b)
                  for w in ("Unif", "Esc", "Prox") for s in SEEDS for b in (5, 10)]
    elif stage == "exp4":
        cases = [Case("4", c, w, "Unit", s) for c in CITIES for w in ("Unif", "Prox") for s in SEEDS]
    elif stage == "exp5":
        cases = [Case("5a", c, w, "Unit", s, queries=q) for c in CITIES[2:] for w in ("Esc", "Prox")
                 for q in (10, 25, 50, 100, 200) if w == "Esc" or q < 200 for s in SEEDS]
        cases += [Case("5b_phase", "Grid", w, k, s, grid_n=20, avg_ports=p)
                  for p in (1, 2, 3, 4, 6) for w, k in RADIUS_REGIMES for s in range(SEEDS[0], SEEDS[0]+5)]
        cases += [Case("5b_size", "Grid", "Esc", "Unit", s, grid_n=n, avg_ports=3)
                  for n in (10, 15, 20, 30, 40, 50) for s in SEEDS]
    else:
        raise ValueError(stage)
    expected = dict(exp1=90, exp2=80, exp3=167, exp4=30, exp5=149)[stage]
    if len(cases) != expected or len({c.key for c in cases}) != expected:
        raise ValueError("Invalid prespecified matrix")
    return cases

