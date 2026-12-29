import os
import pandas as pd
from sqlalchemy import create_engine
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error
from sklearn.model_selection import GroupKFold

FUEL = 0.055
engine = create_engine(os.environ["DATABASE_URL"])
data = pd.read_sql("SELECT * FROM clean_laps", engine)

def apply_fuel_correction(df: pd.DataFrame, fuel_per_lap: float = FUEL) -> pd.DataFrame:
    out = df.copy()
    out["corrected"] = out["lap_time_s"] - fuel_per_lap * (out["total_laps"] - out["lap_number"])
    return out

data = apply_fuel_correction(data, FUEL)

def features(df: pd.DataFrame, use_age: bool = True) -> pd.DataFrame:
    X = pd.get_dummies(df[["driver", "compound"]], dtype=float)
    if use_age:
        for c in ["SOFT", "MEDIUM", "HARD"]:
            X[f"age_{c}"] = df["tyre_age"].astype(float) * (df["compound"] == c)
    return X

def evaluate(df: pd.DataFrame, use_age: bool) -> float:
    X, y = features(df, use_age), df["corrected"]
    groups = df["driver"] + "_" + df["stint"].astype(str)
    n_splits = min(5, groups.nunique())
    if n_splits < 2:
        return float("nan")
    errors = []
    for train, test in GroupKFold(n_splits=n_splits).split(X, y, groups):
        model = LinearRegression().fit(X.iloc[train], y.iloc[train])
        errors.append(mean_absolute_error(y.iloc[test], model.predict(X.iloc[test])))
    return sum(errors) / len(errors)


def fit(df: pd.DataFrame):
    X = features(df)
    model = LinearRegression().fit(X, df["corrected"])
    return dict(zip(X.columns, model.coef_)), model.intercept_


if __name__ == "__main__":
    for race, df in data.groupby("race"):
        print(
            race,
            "no tyre age:",
            round(evaluate(df, False), 3),
            "with tyre age:",
            round(evaluate(df, True), 3),
        )
        coefs, _ = fit(df)
        print({k: round(v, 3) for k, v in coefs.items() if k.startswith(("age", "compound"))})