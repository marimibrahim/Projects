import json
import os
import time
from pathlib import Path
import hashlib

import numpy as np
import pandas as pd
import requests
from sqlalchemy import create_engine, text

BASE_URL = "https://api.openf1.org/v1"
RACES = ["Bahrain", "Spain", "Austria", "Hungary", "Mexico City", "Monaco", "Yas Island", "Monza"]
CACHE_DIR = Path("cache/openf1")

engine = create_engine(os.environ["DATABASE_URL"])

def get_json(endpoint: str, params: dict) -> list[dict]:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    raw_key = f"{endpoint}:{json.dumps(params, sort_keys=True)}"
    digest = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:16]
    cache_file = CACHE_DIR / f"{endpoint.replace('/', '_')}_{digest}.json"
    if cache_file.exists():
        return json.loads(cache_file.read_text(encoding="utf-8"))

    url = f"{BASE_URL}/{endpoint.lstrip('/')}"
    for attempt in range(4):
        resp = requests.get(url, params=params, timeout=30)
        if resp.status_code == 429:
            time.sleep(2 * (attempt + 1))
            continue
        resp.raise_for_status()
        data = resp.json()
        cache_file.write_text(json.dumps(data), encoding="utf-8")
        time.sleep(0.5)
        return data
    raise RuntimeError(f"Rate limited repeatedly on {endpoint} with {params}")

def attach_stints(laps_df: pd.DataFrame, stints_df: pd.DataFrame) -> pd.DataFrame:
    laps_df = laps_df.copy()
    laps_df["stint"] = pd.NA
    laps_df["compound"] = pd.NA
    laps_df["tyre_age"] = pd.NA

    if stints_df.empty:
        return laps_df

    for _, s in stints_df.iterrows():
        drv = s.get("driver_number")
        start = s.get("lap_start")
        end = s.get("lap_end")
        if pd.isna(drv) or pd.isna(start):
            continue
        mask = (laps_df["driver_number"] == drv) &  (laps_df["lap_number"] >= start)
        if pd.notna(end):
            mask &= laps_df["lap_number"] <= end
        laps_df.loc[mask, "stint"] = s.get("stint_number")
        laps_df.loc[mask, "compound"] = str(s.get("compound", "")).upper() or pd.NA
        age_start = s.get("tyre_age_at_start", 0)
        age_start = 0 if pd.isna(age_start) else int(age_start)
        laps_df.loc[mask, "tyre_age"] = age_start + (laps_df.loc[mask, "lap_number"] - int(start))
    return laps_df

def estimate_distance_m(car_df: pd.DataFrame) -> np.ndarray:
    if car_df.empty:
        return np.array([], dtype=float)
    speeds_ms = pd.to_numeric(car_df.get("speed"), errors="coerce").fillna(0).to_numpy() / 3.6
    if "date" in car_df.columns:
        dt = pd.to_datetime(car_df["date"], errors="coerce").diff().dt.total_seconds().fillna(0).clip(lower=0, upper=5).to_numpy()
    else:
        dt = np.full(len(car_df), 0.27)
    return np.cumsum(speeds_ms * dt)

def load_race(sessions_df: pd.DataFrame, name: str) -> None:
    match = sessions_df[
        sessions_df["location"].str.contains(name, case=False, na=False)
        | sessions_df["country_name"].str.contains(name, case=False, na=False)
    ]
    if match.empty:
        print(f"Skipping {name}: session not found in 2025 OpenF1 races")
        return

    session_key = int(match.iloc[0]["session_key"])
    drivers_df = pd.DataFrame(get_json("drivers", {"session_key": session_key}))
    laps_raw = pd.DataFrame(get_json("laps", {"session_key": session_key}))
    stints_df = pd.DataFrame(get_json("stints", {"session_key": session_key}))
    pits_df = pd.DataFrame(get_json("pit", {"session_key": session_key}))

    if laps_raw.empty:
        print(f"Skipping {name}: no laps returned")
        return

    driver_map = {}
    if not drivers_df.empty:
        for _, r in drivers_df.iterrows():
            driver_map[r["driver_number"]] = (
                str(r.get("name_acronym") or r["driver_number"]),
                str(r.get("team_name") or "Unknown"),
            )

    laps_merged = attach_stints(laps_raw, stints_df)

    pit_pairs = set()
    if not pits_df.empty:
        for _, p in pits_df.iterrows():
            pit_pairs.add((p.get("driver_number"), p.get("lap_number")))

    total_laps = int(laps_merged["lap_number"].max())

    with engine.begin() as con:
        con.execute(text("DELETE FROM races WHERE season=2025 AND name=:n"), {"n": name})
        race_id = con.execute(
            text("INSERT INTO races (season, name, total_laps) VALUES (2025, :n, :t) RETURNING race_id"),
            {"n": name, "t": total_laps},
        ).scalar_one()

        rows = []
        for _, r in laps_merged.iterrows():
            drv_num = r["driver_number"]
            code, team = driver_map.get(drv_num, (str(drv_num), "Unknown"))
            lap_num = int(r["lap_number"])
            lap_dur = r.get("lap_duration")
            is_pit = (drv_num, lap_num) in pit_pairs
            rows.append(
                {
                    "race_id": race_id,
                    "driver": code,
                    "team": team,
                    "lap_number": lap_num,
                    "stint": None if pd.isna(r.get("stint")) else int(r["stint"]),
                    "compound": None if pd.isna(r.get("compound")) else str(r["compound"]),
                    "tyre_age": None if pd.isna(r.get("tyre_age")) else int(r["tyre_age"]),
                    "lap_time_s": None if pd.isna(lap_dur) else float(lap_dur),
                    "track_status": "1",
                    "is_accurate": pd.notna(lap_dur) and not is_pit,
                    "pit_lap": is_pit,
                }
            )
        pd.DataFrame(rows).to_sql("laps", con, if_exists="append", index=False)

        for drv_num, (code, _) in driver_map.items():
            d_laps = laps_merged[(laps_merged["driver_number"] == drv_num) & laps_merged["lap_duration"].notna()]
            if d_laps.empty:
                continue
            fastest = d_laps.sort_values("lap_duration").iloc[0]
            params = {"session_key": session_key, "driver_number": int(drv_num)}
            if pd.notna(fastest.get("date_start")):
                params["date>"] = fastest["date_start"]
            car_df = pd.DataFrame(get_json("car_data", params))
            if car_df.empty:
                continue
            car_df = car_df.head(500).copy() 
            drs_vals = pd.to_numeric(car_df.get("drs"), errors="coerce").fillna(0)
            brake_vals = pd.to_numeric(car_df.get("brake"), errors="coerce").fillna(0) != 0
            pd.DataFrame(
                {
                    "race_id": race_id,
                    "driver": code,
                    "lap_number": int(fastest["lap_number"]),
                    "sample": range(len(car_df)),
                    "distance_m": estimate_distance_m(car_df),
                    "speed_kmh": pd.to_numeric(car_df.get("speed"), errors="coerce").fillna(0).to_numpy(),
                    "throttle": pd.to_numeric(car_df.get("throttle"), errors="coerce").fillna(0).to_numpy(),
                    "brake": brake_vals.to_numpy(),
                    "drs_open": (drs_vals >= 10).to_numpy(),
                }
            ).to_sql("telemetry", con, if_exists="append", index=False)

    print("Loaded", name)


if __name__ == "__main__":
    sessions_df = pd.DataFrame(get_json("sessions", {"year": 2025, "session_name": "Race"}))
    for race in RACES:
        load_race(sessions_df, race)