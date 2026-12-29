from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import requests

from src.strategy import data

OUT_DIR = Path("reports")
OUT_DIR.mkdir(exist_ok=True)


def plot_tyre_degradation(race: str = "Bahrain") -> Path:
    df = data[data["race"] == race].copy()
    target = "corrected" if "corrected" in df.columns else "lap_time_s"

    fig, ax = plt.subplots(figsize=(9, 5))
    for compound, grp in df.groupby("compound"):
        if len(grp) < 10:
            continue
        summary = grp.groupby("tyre_age")[target].agg(["mean", "std"]).reset_index()
        ax.plot(summary["tyre_age"], summary["mean"], marker="o", markersize=3, label=compound)
        ax.fill_between(
            summary["tyre_age"],
            summary["mean"] - summary["std"],
            summary["mean"] + summary["std"],
            alpha=0.15,
        )

    ax.set_title(f"{race} 2025 — Lap Time vs. Tyre Age by Compound")
    ax.set_xlabel("Tyre Age (laps)")
    ax.set_ylabel(f"{target} (s)")
    ax.legend(title="Compound")
    ax.grid(True, alpha=0.3)

    out = OUT_DIR / "tyre_degradation.png"
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


def _fetch_openf1_drs_trace(session_key: int, driver_number: int) -> pd.DataFrame:
    url = "https://api.openf1.org/v1/car_data"
    resp = requests.get(
        url,
        params={"session_key": session_key, "driver_number": driver_number},
        timeout=30,
    )
    resp.raise_for_status()
    df = pd.DataFrame(resp.json())
    if df.empty:
        return df
    df["date"] = pd.to_datetime(df["date"], format="ISO8601", utc=True)
    df = df.sort_values("date").reset_index(drop=True)
    dt = df["date"].diff().dt.total_seconds().fillna(0.0).clip(lower=0.0, upper=2.0)
    speed_ms = df["speed"].astype(float) / 3.6
    df["distance_m"] = (speed_ms * dt).cumsum()
    df["drs_open"] = df["drs"].fillna(0).astype(int).isin([10, 12, 14])
    return df


def plot_drs_speed_trace(session_key: int = 9693, driver_number: int = 1) -> Path:
    fig, ax = plt.subplots(figsize=(10, 4.8))

    if {"distance_m", "speed", "drs_open"}.issubset(data.columns):
        df = data.dropna(subset=["distance_m", "speed"]).sort_values("distance_m")
    else:
        df = _fetch_openf1_drs_trace(session_key, driver_number)

    if df.empty:
        raise RuntimeError("No telemetry rows returned for DRS speed trace.")

    # Replace: trace = df.iloc[:600].copy()
    moving = df[df["speed"] > 50].reset_index(drop=True)
    trace = (moving if not moving.empty else df).iloc[:1200].copy()
    # Re-anchor cumulative distance to the start of the plotted window.
    trace["distance_m"] = trace["distance_m"] - trace["distance_m"].iloc[0]

    ax.plot(trace["distance_m"], trace["speed"], color="black", linewidth=1.2, label="Speed")

    open_mask = trace["drs_open"].to_numpy()
    x = trace["distance_m"].to_numpy()
    in_seg = False
    start = x[0]
    for i in range(len(trace)):
        if open_mask[i] and not in_seg:
            start = x[i]
            in_seg = True
        elif not open_mask[i] and in_seg:
            ax.axvspan(start, x[i], color="tab:green", alpha=0.22)
            in_seg = False
    if in_seg:
        ax.axvspan(start, x[-1], color="tab:green", alpha=0.22)

    ax.axvspan(0, 0, color="tab:green", alpha=0.22, label="DRS open")
    ax.set_title(f"Speed vs. Distance (DRS Open Shaded) — Driver #{driver_number}")
    ax.set_xlabel("Approximate Distance (m)")
    ax.set_ylabel("Speed (km/h)")
    ax.legend(loc="lower right")
    ax.grid(True, alpha=0.3)

    out = OUT_DIR / "drs_speed_trace.png"
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


if __name__ == "__main__":
    p1 = plot_tyre_degradation("Bahrain")
    print("Saved:", p1)
    try:
        p2 = plot_drs_speed_trace()
        print("Saved:", p2)
    except Exception as exc:
        print("DRS chart skipped (check session_key / network):", exc)