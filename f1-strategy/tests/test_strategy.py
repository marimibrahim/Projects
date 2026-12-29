import numpy as np
import pandas as pd
import pytest

import src.strategy as strategy


@pytest.fixture
def sample_race_df() -> pd.DataFrame:
    rows = []
    drivers = ["DRV1", "DRV2"]
    compounds = [
        ("SOFT", 0.12, 0.0, 12),
        ("MEDIUM", 0.07, 0.0, 20),
        ("HARD", 0.04, 0.0, 25),
    ]
    total_laps = 30

    for driver_idx, driver in enumerate(drivers):
        driver_offset = -0.3 if driver_idx == 0 else 0.3
        for compound, slope, comp_offset, max_age in compounds:
            for age in range(1, max_age + 1):
                lap_time = 90.0 + driver_offset + comp_offset + slope * age
                rows.append(
                    {
                        "race": "TestGP",
                        "driver": driver,
                        "compound": compound,
                        "tyre_age": age,
                        "total_laps": total_laps,
                        "lap_time_s": lap_time,
                    }
                )
    return pd.DataFrame(rows)


def test_fit_returns_coefs_and_intercept(sample_race_df):
    coefs, intercept = strategy.fit(sample_race_df)

    assert isinstance(coefs, dict)
    assert isinstance(intercept, float)
    assert np.isfinite(intercept)
    assert "age_SOFT" in coefs
    assert "age_MEDIUM" in coefs
    assert "age_HARD" in coefs
    # Soft should degrade faster than hard on our synthetic data.
    assert coefs["age_SOFT"] > coefs["age_HARD"]


def test_fit_prefers_corrected_column_when_present(sample_race_df):
    df = sample_race_df.copy()
    df["corrected"] = df["lap_time_s"] - 5.0

    _, intercept_raw = strategy.fit(sample_race_df)
    _, intercept_corr = strategy.fit(df)

    assert intercept_corr == pytest.approx(intercept_raw - 5.0, abs=1e-6)


def test_simulate_enforces_constraints_and_sorting(monkeypatch, sample_race_df):
    monkeypatch.setattr(strategy, "data", sample_race_df)

    results = strategy.simulate("TestGP", top_n=5)

    assert len(results) == 5
    times = [row[0] for row in results]
    assert times == sorted(times)

    limits = (
        sample_race_df.groupby("compound")["tyre_age"].max().astype(int).to_dict()
    )
    total_laps = int(sample_race_df["total_laps"].iloc[0])

    for time_s, tyres, lengths in results:
        assert len(tyres) == len(lengths)
        assert len(lengths) - 1 in (1, 2)
        assert len(set(tyres)) >= 2
        assert sum(lengths) == total_laps
        assert all(n >= strategy.MIN_STINT_LAPS for n in lengths)
        assert all(n <= limits[c] for c, n in zip(tyres, lengths))
        assert time_s > total_laps * 80.0


def test_compare_stops_returns_both_tiers_and_pit_delta(monkeypatch, sample_race_df):
    monkeypatch.setattr(strategy, "data", sample_race_df)

    comp = strategy.compare_stops("TestGP")

    assert set(comp.keys()) == {1, 2}
    one_stop = comp[1]
    two_stop = comp[2]

    assert one_stop is not None
    assert two_stop is not None
    assert len(one_stop[2]) == 2
    assert len(two_stop[2]) == 3

    # With identical synthetic slopes and a 22s pit penalty, 1-stop should beat 2-stop.
    assert one_stop[0] < two_stop[0]


def test_compare_stops_missing_race_returns_nones(monkeypatch, sample_race_df):
    monkeypatch.setattr(strategy, "data", sample_race_df)

    comp = strategy.compare_stops("NonExistentGP")
    assert comp == {1: None, 2: None}