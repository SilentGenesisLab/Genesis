"""Train communication weights using DEAP. Evaluate against muted and retrained baselines."""

import argparse
import csv
import json
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from deap import algorithms, base, tools

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from genesis.alarm import CONDITIONS, DURATION, scenario, summary
from genesis.model import HZ

TRAIN = tuple(range(401, 407))
HOLD_OUT = tuple(range(4911, 4935))
POPULATION = 28
GENERATIONS = 18
SEED = 41


class Objective(base.Fitness):
    weights = (1.0,)


class Weights(list):
    def __init__(self, values):
        super().__init__(values)
        self.fitness = Objective()


def one(seed, dna, signals):
    w = scenario(seed, dna, signals)
    w.run(DURATION * HZ)
    assert w.births == w.rescues == w.added == 0
    return summary(w)


def evaluate(item):
    dna, signals = item
    rows = [one(seed, dna, signals) for seed in TRAIN]
    return (sum(row["teamEnergy"] for row in rows) / len(TRAIN),)


def optimize(pool, signals):
    random.seed(SEED)
    box = base.Toolbox()
    box.register("weight", random.uniform, -2.2, 2.2)
    box.register("individual", tools.initRepeat, Weights, box.weight, n=5)
    box.register("population", tools.initRepeat, list, box.individual)
    box.register("mate", tools.cxBlend, alpha=0.25)
    box.register("mutate", tools.mutGaussian, mu=0, sigma=0.55, indpb=0.45)
    box.register("select", tools.selTournament, tournsize=3)
    group = box.population(POPULATION)
    progress = []
    for epoch in range(GENERATIONS + 1):
        if epoch:
            parents = box.select(group, POPULATION - 3)
            group = tools.selBest(group, 3) + algorithms.varAnd(parents, box, 0.66, 0.71)
        active = [x for x in group if not x.fitness.valid]
        for x in active:
            x[:] = [min(6, max(-6, v)) for v in x]
        scores = pool.map(evaluate, [(list(x), signals) for x in active])
        for x, val in zip(active, scores):
            x.fitness.values = val
        best = tools.selBest(group, 1)[0]
        mean = np.mean([x.fitness.values[0] for x in group])
        row = {
            "communication": int(signals),
            "generation": epoch,
            "evaluated": len(active),
            "bestEnergy": round(best.fitness.values[0], 3),
            "meanEnergy": round(float(mean), 3),
        }
        progress.append(row)
        print(row, flush=True)
    return list(best), progress


def write_csv(path, rows):
    with path.open("w", newline="") as f:
        table = csv.DictWriter(f, fieldnames=rows[0].keys())
        table.writeheader()
        table.writerows(rows)


def main(options):
    dst = BASE / "artifacts"
    dst.mkdir(exist_ok=True, parents=True)
    model = BASE / "genesis/alarm.json"
    if options.train:
        with ProcessPoolExecutor(max_workers=options.workers) as pool:
            informed, progress = optimize(pool, True)
            baseline, history = optimize(pool, False)
        trained = {
            "signal": informed,
            "constant": baseline,
            "trainingSeeds": TRAIN,
            "population": POPULATION,
            "generations": GENERATIONS,
            "seed": SEED,
        }
        model.write_text(json.dumps(trained, indent=2), "utf8")
        write_csv(dst / "alarm-training.csv", progress + history)
    params = json.loads(model.read_text("utf8"))
    assert not set(params["trainingSeeds"]) & set(HOLD_OUT)
    rows = []
    for condition in CONDITIONS:
        dna = params["constant" if condition == "constant" else "signal"]
        sample = [
            {"condition": condition, "seed": seed, **one(seed, dna, condition == "signal")}
            for seed in HOLD_OUT
        ]
        rows += sample
        print(
            condition,
            {
                k: round(float(np.mean([r[k] for r in sample])), 3)
                for k in ("green", "receivers", "teamEnergy", "kills")
            },
            flush=True,
        )
    write_csv(dst / "alarm.csv", rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--train", action="store_true")
    p.add_argument("--workers", type=int, default=3)
    main(p.parse_args())
