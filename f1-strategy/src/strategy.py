import os
from itertools import product

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sqlalchemy import create_engine

PIT_LOSS = 22.0
MIN_STINT_LAPS = 5

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://postgres:postgres@localhost:5432/f1",
)
engine = create_engine(DATABASE_URL)
data = pd.read_sql("SELECT * FROM clean_laps", engine)


def features(df: pd.DataFrame) -> pd.DataFrame:
    driver_dummies = pd.get_dummies(df["driver"], prefix="driver", dtype=float)
    compound_dummies = pd.get_dummies(df["compound"], prefix="compound", dtype=float)

    # Center compound dummies so offsets sum to ~0 per race.
    if not compound_dummies.empty:
        compound_dummies = compound_dummies.sub(compound_dummies.mean(axis=1), axis=0)

    age_cols = {}
    for compound in sorted(df["compound"].dropna().unique()):
        age_cols[f"age_{compound}"] = np.where(
            df["compound"] == compound,
            df["tyre_age"].astype(float),
            0.0,
        )

    return pd.concat(
        [driver_dummies, compound_dummies, pd.DataFrame(age_cols, index=df.index)],
        axis=1,
    )


def fit(df: pd.DataFrame):
    X = features(df)
    target_col = "corrected" if "corrected" in df.columns else "lap_time_s"
    model = LinearRegression().fit(X, df[target_col])
    return dict(zip(X.columns, model.coef_)), float(model.intercept_)


def _score_stops(race: str, stops: int, step: int = 1):
    df = data[data["race"] == race]
    if df.empty:
        return []

    coefs, intercept = fit(df)
    total = int(df["total_laps"].iloc[0])
    limit = df.groupby("compound")["tyre_age"].max().astype(int).to_dict()

    def stint_time(compound: str, n_laps: int) -> float:
        offset = coefs.get(f"compound_{compound}", 0.0)
        slope = coefs.get(f"age_{compound}", 0.0)
        return sum(intercept + offset + slope * age for age in range(1, n_laps + 1))

    results = []
    candidates = range(MIN_STINT_LAPS, total, max(1, step))

    for tyres in product(limit, repeat=stops + 1):
        if len(set(tyres)) < 2:
            continue
        for first in product(candidates, repeat=stops):
            if sum(first) > total - MIN_STINT_LAPS:
                continue
            lengths = [*first, total - sum(first)]
            if any(n > limit[c] for c, n in zip(tyres, lengths)):
                continue
            time_s = sum(map(stint_time, tyres, lengths)) + stops * PIT_LOSS
            results.append((float(time_s), tyres, lengths))

    return sorted(results, key=lambda row: row[0])


def simulate(race: str, top_n: int = 5):
    combined = []
    for stops in (1, 2):
        combined.extend(_score_stops(race, stops))
    combined.sort(key=lambda row: row[0])
    return combined[:top_n]


def best_by_stops(race: str, stops: int, top_n: int = 1):
    return _score_stops(race, stops)[:top_n]


def compare_stops(race: str):
    one = best_by_stops(race, 1, top_n=1)
    two = best_by_stops(race, 2, top_n=1)
    return {
        1: one[0] if one else None,
        2: two[0] if two else None,
    }


if __name__ == "__main__":
    race = "Bahrain"
    comparison = compare_stops(race)
    one_stop = comparison[1]
    two_stop = comparison[2]

    print(f"=== {race} 1-stop vs 2-stop ===")
    for stops, entry in ((1, one_stop), (2, two_stop)):
        if entry is None:
            print(f"{stops}-stop: no valid strategy")
        else:
            time_s, tyres, lengths = entry
            print(f"{stops}-stop: {time_s:7.1f}s  {tyres}  {lengths}")

    if one_stop and two_stop:
        delta = two_stop[0] - one_stop[0]
        winner = "2-stop" if delta < 0 else "1-stop"
        print(f"Delta (2-stop - 1-stop): {delta:+.1f}s -> {winner} wins")

RACES = ["Bahrain", "Spain", "Austria", "Hungary", "Mexico City", "Monaco"]


def _fmt_entry(entry):
    if entry is None:
        return "N/A"
    time_s, tyres, lengths = entry
    tyres_str = "/".join(tyres)
    splits_str = "-".join(str(n) for n in lengths)
    return f"{time_s:7.1f}s {tyres_str} [{splits_str}]"


def compare_all_races(races=RACES):
    rows = []
    for race in races:
        comp = compare_stops(race)
        one = comp.get(1)
        two = comp.get(2)

        if one is not None and two is not None:
            delta = two[0] - one[0]
            winner = "2-stop" if delta < 0 else "1-stop"
            delta_str = f"{delta:+6.1f}s"
        else:
            winner = "N/A"
            delta_str = "   N/A"

        rows.append(
            {
                "race": race,
                "1-stop": _fmt_entry(one),
                "2-stop": _fmt_entry(two),
                "delta (2-1)": delta_str,
                "winner": winner,
            }
        )

    df_summary = pd.DataFrame(rows)
    print(df_summary.to_string(index=False))
    return df_summary

if __name__ == "__main__":
    compare_all_races()