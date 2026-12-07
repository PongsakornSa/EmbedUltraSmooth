"""Train the "will someone turn the AC on soon?" model and export it to C.

Input : CSV files written by serial_logger.py (one LOG row per minute from the gateway)
Output: gateway/include/ac_model.h  (weights for the on-device MLP in gateway/src/ai.cpp)

Label for a row t (only rows where the AC is OFF):
    y = 1  if a manual "AC on" press happens within the next HORIZON_MIN minutes
    y = 0  otherwise

Model: MLP 9 -> 8 (ReLU) -> 1 (sigmoid), trained with numpy (no extra libraries),
so every step can be explained in Q&A.

Usage:
    python ai/train_model.py ai/data/*.csv            # train on real logs
    python ai/train_model.py --synthetic              # bootstrap model from simulated data
    python ai/train_model.py --synthetic ai/data/*.csv  # mix both
"""
import argparse
import csv
import glob
import math
import os
import random

import numpy as np

COLUMNS = ["tag", "epoch", "in_temp", "in_rh", "co2", "occupied", "lux", "out_temp",
           "hour_sin", "hour_cos", "slope", "out_pm25", "ac_on", "fan", "window", "presses", "ai_prob"]
FEATURES = ["in_temp", "in_rh", "co2", "occupied", "lux", "out_temp", "hour_sin", "hour_cos", "slope"]
HORIZON_MIN = 10
HIDDEN = 8
THRESHOLD = 0.70  # must match AI_ON_THRESHOLD in gateway/include/config.h

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEADER_OUT = os.path.join(ROOT, "gateway", "include", "ac_model.h")


# ----------------------------------------------------------------------------- data
def load_logs(paths):
    """Return a list of runs; each run is a list of dict rows in time order."""
    runs = []
    for path in paths:
        rows = []
        with open(path, newline="", encoding="utf-8") as f:
            for rec in csv.reader(f):
                if not rec or rec[0] != "LOG" or len(rec) != len(COLUMNS):
                    continue
                try:
                    row = {k: float(v) for k, v in zip(COLUMNS[1:], rec[1:])}
                except ValueError:
                    continue
                if any(math.isnan(row[k]) for k in FEATURES):
                    continue
                rows.append(row)
        if rows:
            runs.append(rows)
            print(f"loaded {len(rows):5d} rows from {path}")
    return runs


def synthetic_runs(days=21, seed=7):
    """Simulated classroom: weekday classes 08-16, room heats up with people and sun.
    People press the AC button when it feels hot (comfort threshold varies per press)."""
    rng = random.Random(seed)
    runs = []
    for day in range(days):
        weekday = day % 7 < 5
        rows = []
        temp = 27.0 + rng.uniform(-1, 1)
        co2 = 450.0
        out_base = 30 + rng.uniform(-2, 3)
        ac_on = False
        comfort = rng.uniform(28.0, 29.5)  # how hot before someone presses today
        for minute in range(6 * 60, 20 * 60):
            hour = minute / 60
            occupied = weekday and (8 <= hour < 12 or 13 <= hour < 16) and rng.random() > 0.03
            out_temp = out_base + 3 * math.sin(math.pi * (hour - 9) / 12) + rng.gauss(0, 0.2)
            lux = max(0, 600 * math.sin(math.pi * (hour - 6) / 13)) + (300 if occupied else 0) + rng.gauss(0, 20)
            prev = temp
            if ac_on:
                temp += (24.5 - temp) * 0.06
            else:
                temp += (out_temp - temp) * 0.01 + (0.025 if occupied else 0) + lux / 600 * 0.006
            temp += rng.gauss(0, 0.03)
            co2 += (12 if occupied else 0) - (co2 - 420) * (0.03 if ac_on else 0.015) + rng.gauss(0, 3)
            press = 0
            if not ac_on and occupied and temp + rng.gauss(0, 0.3) > comfort and rng.random() < 0.25:
                press, ac_on = 1, True
            if ac_on and not occupied and rng.random() < 0.1:
                ac_on = False  # last person leaves and switches off
            rows.append(dict(
                epoch=day * 86400 + minute * 60, in_temp=temp, in_rh=60 + rng.gauss(0, 2), co2=co2,
                occupied=1.0 if occupied else 0.0, lux=lux, out_temp=out_temp,
                hour_sin=math.sin(2 * math.pi * hour / 24), hour_cos=math.cos(2 * math.pi * hour / 24),
                slope=(temp - prev) * 10, out_pm25=30, ac_on=1.0 if (ac_on and not press) else 0.0,
                fan=0, window=0, presses=press, ai_prob=0))
        # slope = change over the last 10 minutes (same as the gateway)
        for i, r in enumerate(rows):
            j = max(0, i - 10)
            r["slope"] = (r["in_temp"] - rows[j]["in_temp"]) * 10 / max(1, i - j)
        runs.append(rows)
    return runs


def make_dataset(runs):
    X, y = [], []
    for rows in runs:
        presses = [r["presses"] for r in rows]
        for t, r in enumerate(rows):
            if r["ac_on"] >= 0.5:
                continue  # AC already on: nothing to predict
            future = presses[t + 1: t + 1 + HORIZON_MIN]
            if len(future) < HORIZON_MIN:
                continue
            X.append([r[k] for k in FEATURES])
            y.append(1.0 if sum(future) > 0 else 0.0)
    return np.array(X, dtype=np.float32), np.array(y, dtype=np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="*", help="LOG csv files from serial_logger.py")
    ap.add_argument("--synthetic", action="store_true", help="add simulated classroom data")
    args = ap.parse_args()

    paths = [p for pat in args.csv for p in glob.glob(pat)]
    runs = load_logs(paths)
    if args.synthetic:
        runs += synthetic_runs()
    if not runs:
        ap.error("no data: pass CSV files and/or --synthetic")

    X, y = make_dataset(runs)
    print(f"{len(runs)} run(s), {len(y)} rows, {int(y.sum())} positive ({100 * y.mean():.1f} %)")
    print("feature means:", dict(zip(FEATURES, np.round(X.mean(0), 2))))


if __name__ == "__main__":
    main()
