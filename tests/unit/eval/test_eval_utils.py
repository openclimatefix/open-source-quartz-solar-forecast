import numpy as np
import pandas as pd
import xarray as xr

from quartz_solar_forecast.eval.pv import build_pv_truth
from quartz_solar_forecast.eval.utils import combine_forecast_ground_truth


def test_combine_forecast_ground_truth_keeps_nan_truth():
    timestamps = pd.date_range("2021-05-08 10:00", periods=3, freq="h")
    forecast_df = pd.DataFrame(
        {
            "pv_id": [1.0, 1.0, 1.0],
            "timestamp": timestamps,
            "horizon_hour": [0, 1, 2],
            "power_kw": [0.5, 0.6, 0.7],
        }
    )
    ground_truth_df = pd.DataFrame(
        {
            "pv_id": ["1", "1", "1"],
            "timestamp": timestamps,
            "value": [0.4, np.nan, 0.8],
            "horizon_hour": [0, 1, 2],
        }
    )

    combined = combine_forecast_ground_truth(forecast_df, ground_truth_df)

    assert len(combined) == 3
    assert list(combined["forecast_power"]) == [0.5, 0.6, 0.7]
    assert combined["generation_power"].isna().tolist() == [False, True, False]
    assert combined["generation_power"].iloc[2] == 0.8
    assert pd.api.types.is_integer_dtype(combined["pv_id"])


def test_combine_with_build_pv_truth_ids_and_missing_site():
    times = pd.date_range("2021-05-08 00:00", periods=96, freq="h")
    pv_ds = xr.Dataset({"1": ("datetime", np.arange(96.0) * 1000)}, coords={"datetime": times})
    testset = pd.DataFrame({"pv_id": [1, 2], "timestamp": ["2021-05-08 10:00:00"] * 2})
    truth = build_pv_truth(testset, pv_ds)

    forecast_df = truth[["pv_id", "timestamp", "horizon_hour"]].copy()
    forecast_df["power_kw"] = 1.0
    combined = combine_forecast_ground_truth(forecast_df, truth)

    assert len(combined) == 2 * 49
    site_1 = combined[combined["pv_id"] == 1]
    site_2 = combined[combined["pv_id"] == 2]
    assert site_1["generation_power"].tolist() == [float(10 + h) for h in range(49)]
    assert site_2["generation_power"].isna().all()
