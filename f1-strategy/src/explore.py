import requests
import pandas as pd

BASE = "https://api.openf1.org/v1"

sessions = pd.DataFrame(requests.get(f"{BASE}/sessions", params={"year": 2025, "session_name": "Race"}, timeout=30).json())
print(sessions[["session_key", "location", "date_start"]].head(10))

bahrain = sessions[sessions["location"].str.contains("Sakhir|Bahrain", case=False, na=False)].iloc[0]
session_key = int(bahrain["session_key"])

laps = pd.DataFrame(requests.get(f"{BASE}/laps", params={"session_key": session_key}, timeout=30).json())
stints = pd.DataFrame(requests.get(f"{BASE}/stints", params={"session_key": session_key}, timeout=30).json())
print(laps[["driver_number", "lap_number", "lap_duration", "date_start"]].head(20))
print(stints[["driver_number", "stint_number", "compound", "lap_start", "lap_end", "tyre_age_at_start"]].head(10))

ver_laps = laps[laps["driver_number"] == 1].dropna(subset=["lap_duration"])
fastest = ver_laps.sort_values("lap_duration").iloc[0]
car = pd.DataFrame(
    requests.get(
        f"{BASE}/car_data",
        params={
            "session_key": session_key,
            "driver_number": 1,
            "date>": fastest["date_start"],
        },
        timeout=30,
    ).json()
)

print(car[["date", "speed", "throttle", "brake", "drs"]].head(10))