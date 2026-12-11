import numpy as np
import pandas as pd
import pytest
import xarray as xr
from pandas.testing import assert_frame_equal

from quartz_solar_forecast.eval.pv import build_pv_truth


def old_get_pv_truth(testset: pd.DataFrame, pv_ds: xr.Dataset) -> pd.DataFrame:
    """Copy of the loop based get_pv_truth before it was vectorised (without the file loading)"""
    combined_data = []
    for _, row in testset.iterrows():
        pv_id = str(row["pv_id"])
        base_datetime = pd.to_datetime(row["timestamp"])
        for i in range(0, 49):
            future_datetime = base_datetime + pd.DateOffset(hours=i)
            try:
                selected_data = pv_ds[pv_id].sel(datetime=future_datetime)
                value = selected_data.values.item()
                value = value / 1000
            except KeyError:
                value = np.nan
            combined_data.append(
                pd.DataFrame(
                    {
                        "pv_id": pv_id,
                        "timestamp": future_datetime,
                        "value": value,
                        "horizon_hour": i,
                    },
                    index=[i],
                )
            )
    return pd.concat(combined_data)


@pytest.fixture
def pv_ds() -> xr.Dataset:
    """Two sites, 5 minute data for 3 days. Site 2 is float32, has NaN and has hour gaps."""
    times = pd.date_range("2021-05-08 00:00", periods=3 * 24 * 12, freq="5min")
    rng = np.random.default_rng(0)
    site_1 = rng.uniform(0, 3000, len(times))
    site_2 = rng.uniform(0, 3000, len(times)).astype("float32")
    site_2[::7] = np.nan
    ds = xr.Dataset(
        {"1": ("datetime", site_1), "2": ("datetime", site_2)}, coords={"datetime": times}
    )
    # remove some timestamps for site 1 by dropping them from the whole dataset
    return ds.drop_sel(datetime=pd.to_datetime(["2021-05-08 11:00", "2021-05-09 03:00"]))


@pytest.fixture
def testset() -> pd.DataFrame:
    # site 99 is not in the dataset, 2021-05-08 11:00 is missing from the dataset,
    # 2021-05-11 10:00 and later is after the end of the dataset
    return pd.DataFrame(
        {
            "pv_id": [1, 2, 99, 1, 1],
            "timestamp": [
                "2021-05-08 10:00:00",
                "2021-05-08 01:00:00",
                "2021-05-08 10:00:00",
                "2021-05-10 10:00:00",
                "2021-05-08 10:00:00",  # duplicate row
            ],
        }
    )


def test_build_pv_truth_equals_old_implementation(testset, pv_ds):
    new = build_pv_truth(testset, pv_ds)
    old = old_get_pv_truth(testset, pv_ds)
    assert_frame_equal(new, old)
    assert list(new.columns) == ["pv_id", "timestamp", "value", "horizon_hour"]
    assert len(new) == 49 * len(testset)


def test_build_pv_truth_hand_built_values(testset, pv_ds):
    truth = build_pv_truth(testset, pv_ds)
    first = truth.iloc[:49]

    assert (first["pv_id"] == "1").all()
    assert list(first["horizon_hour"]) == list(range(49))
    assert first["timestamp"].iloc[0] == pd.Timestamp("2021-05-08 10:00")
    assert first["timestamp"].iloc[48] == pd.Timestamp("2021-05-10 10:00")
    # present timestamp, W to kW
    expected = pv_ds["1"].sel(datetime="2021-05-08 10:00").item() / 1000
    assert first["value"].iloc[0] == expected
    # timestamp removed from the dataset (horizon 1 is 11:00 and horizon 17 is 03:00 next day)
    assert np.isnan(first["value"].iloc[1])
    assert np.isnan(first["value"].iloc[17])
    assert first["value"].drop(index=[1, 17]).notna().all()


def test_build_pv_truth_missing_site_is_nan(testset, pv_ds):
    truth = build_pv_truth(testset, pv_ds)
    missing_site = truth[truth["pv_id"] == "99"]
    assert len(missing_site) == 49
    assert missing_site["value"].isna().all()
    assert (
        missing_site["timestamp"] == pd.date_range("2021-05-08 10:00", periods=49, freq="h")
    ).all()


def test_build_pv_truth_timestamps_after_dataset_end_are_nan(pv_ds):
    # dataset ends 2021-05-10 23:55, so horizons from 2021-05-11 00:00 are missing
    testset = pd.DataFrame({"pv_id": [1], "timestamp": ["2021-05-10 20:00:00"]})
    truth = build_pv_truth(testset, pv_ds)
    assert truth["value"].iloc[:4].notna().all()
    assert truth["value"].iloc[4:].isna().all()
    assert_frame_equal(truth, old_get_pv_truth(testset, pv_ds))


def test_build_pv_truth_all_sites_missing(pv_ds):
    testset = pd.DataFrame({"pv_id": [98, 99], "timestamp": ["2021-05-08 10:00:00"] * 2})
    truth = build_pv_truth(testset, pv_ds)
    assert truth["value"].isna().all()
    assert_frame_equal(truth, old_get_pv_truth(testset, pv_ds))
