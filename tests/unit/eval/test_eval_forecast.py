from quartz_solar_forecast.eval.forecast import run_forecast

import pandas as pd
import pytest


def test_run_forecast():
    pv_df = pd.DataFrame(
        [
            {
                "timestamp": pd.Timestamp("2021-01-26 01:15:00"),
                "latitude": 51.5,
                "longitude": 0.0,
                "capacity": 1.0,
                "pv_id": 1.0,
            }
        ]
    )

    nwp_df = pd.DataFrame(
        columns=[
            "pv_id",
            "timestamp",
            "t",
            "prate",
            "dswrf",
            "dlwrf",
            "lcc",
            "mcc",
            "hcc",
            "vis",
            "si10",
            "time",
        ],
        data=[
            [
                1,
                pd.Timestamp("2021-01-26 01:15:00"),
                1.0,
                1.0,
                1.0,
                1.0,
                0.0,
                0.0,
                0.0,
                0,
                0,
                pd.Timestamp("2021-01-26 01:15:00"),
            ],
            [
                1,
                pd.Timestamp("2021-01-26 01:15:00"),
                1.0,
                1.0,
                1.0,
                1.0,
                0.0,
                0.0,
                0.0,
                0,
                0,
                pd.Timestamp("2021-01-26 01:30:00"),
            ],
        ],
    )

    # format timestamp
    pv_df["timestamp"] = pd.to_datetime(pv_df["timestamp"])
    nwp_df["timestamp"] = pd.to_datetime(nwp_df["timestamp"])
    nwp_df["time"] = pd.to_datetime(nwp_df["time"])

    _ = run_forecast(pv_df=pv_df, nwp_df=nwp_df, nwp_source="ICON")


def test_hourly_forecast_aligns_with_ground_truth(monkeypatch):
    """Rows at :00 and :45 both keep all 48 horizons when merged with the ground truth."""
    import quartz_solar_forecast.eval.forecast as eval_forecast
    from quartz_solar_forecast.eval.utils import combine_forecast_ground_truth

    def fake_forecast_v1(nwp_source, nwp_xr, pv_xr, ts, model=None):
        times = pd.date_range(ts, periods=48 * 4, freq="15min")
        return pd.DataFrame({"power_kw": range(len(times))}, index=times, dtype=float)

    monkeypatch.setattr(eval_forecast, "load_model", lambda path: None)
    monkeypatch.setattr(eval_forecast, "format_nwp_data", lambda **kwargs: None)
    monkeypatch.setattr(eval_forecast, "make_pv_data", lambda site, ts: None)
    monkeypatch.setattr(eval_forecast, "forecast_v1", fake_forecast_v1)

    timestamps = {1: pd.Timestamp("2021-06-01 10:00"), 2: pd.Timestamp("2021-06-01 10:45")}
    pv_df = pd.DataFrame(
        {
            "pv_id": list(timestamps),
            "timestamp": list(timestamps.values()),
            "latitude": 51.5,
            "longitude": -0.1,
            "capacity": 3.0,
        }
    )
    nwp_df = pd.DataFrame(
        {
            "pv_id": list(timestamps),
            "timestamp": list(timestamps.values()),
            "time": list(timestamps.values()),
            "t": 1.0,
        }
    )
    # ground truth as eval.pv.get_pv_truth labels it, at the base time plus i hours
    truth = pd.concat(
        pd.DataFrame(
            {
                "pv_id": str(pv_id),
                "timestamp": [ts + pd.Timedelta(hours=i) for i in range(49)],
                "value": 1.0,
                "horizon_hour": range(49),
            }
        )
        for pv_id, ts in timestamps.items()
    )

    forecast = eval_forecast.run_forecast(pv_df=pv_df, nwp_df=nwp_df)
    combined = combine_forecast_ground_truth(forecast, truth)

    assert combined.groupby("pv_id").size().to_dict() == {1: 48, 2: 48}
    first = combined[combined["horizon_hour"] == 0].set_index("pv_id")
    assert first.loc[2, "timestamp"] == pd.Timestamp("2021-06-01 10:45")
    # the first hour of the 10:45 forecast is the mean of its four 15 minute steps
    assert first.loc[2, "forecast_power"] == pytest.approx(1.5)
