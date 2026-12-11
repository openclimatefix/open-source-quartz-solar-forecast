import os

import numpy as np
import pandas as pd
import xarray as xr
from huggingface_hub import HfFileSystem

fs = HfFileSystem()


def get_pv_metadata(testset: pd.DataFrame):
    # download from hugginface or load from cache
    cache_dir = "data/pv"
    metadata_file = f"{cache_dir}/metadata.csv"
    if not os.path.exists(metadata_file):
        os.makedirs(cache_dir, exist_ok=True)
        fs.get("datasets/openclimatefix/uk_pv/metadata.csv", metadata_file)

    # Load in the dataset
    metadata_df = pd.read_csv(metadata_file)

    # join metadata with testset
    metadata_df = metadata_df.rename(columns={"ss_id": "pv_id"})
    combined_data = testset.merge(metadata_df, on="pv_id", how="left")

    # only keep the columns we need
    combined_data = combined_data[
        ["pv_id", "timestamp", "latitude_rounded", "longitude_rounded", "kwp"]
    ]

    # rename latitude_rounded to latitude and longitude_rounded to longitude
    combined_data = combined_data.rename(
        columns={
            "latitude_rounded": "latitude",
            "longitude_rounded": "longitude",
            "kwp": "capacity",
        }
    )

    # format datetime
    combined_data["timestamp"] = pd.to_datetime(combined_data["timestamp"])

    return combined_data


def build_pv_truth(testset: pd.DataFrame, pv_ds: xr.Dataset, n_horizons: int = 49) -> pd.DataFrame:
    """
    Build the ground truth for every testset row and every horizon.

    Each row of the testset (pv_id, timestamp) is expanded to ``n_horizons`` hourly
    timestamps (horizon 0 to n_horizons - 1). The generation is taken from the data
    variable named ``str(pv_id)`` at exactly that timestamp and converted from W to kW.
    The value is NaN if the site or the timestamp is not in the dataset.

    :param testset: dataframe with the columns pv_id and timestamp
    :param pv_ds: dataset with a ``datetime`` dimension and one variable per pv_id in W
    :param n_horizons: number of hourly horizons per testset row
    :return: dataframe with the columns pv_id (str), timestamp, value (kW) and horizon_hour,
        ordered by testset row and then horizon. The index is the horizon.
    """
    n_rows = len(testset)
    horizons = np.tile(np.arange(n_horizons, dtype="int64"), n_rows)
    pv_ids = np.repeat(testset["pv_id"].astype(str).to_numpy(), n_horizons)
    base = pd.DatetimeIndex(pd.to_datetime(testset["timestamp"])).repeat(n_horizons)
    timestamps = base + pd.to_timedelta(horizons, unit="h")

    values = np.full(len(timestamps), np.nan)
    sites = [pv_id for pv_id in pd.unique(pv_ids) if pv_id in pv_ds.data_vars]
    if sites:
        unique_timestamps = timestamps.unique()
        # one reindex for all sites, missing timestamps become NaN
        grid = (
            pv_ds[sites]
            .reindex(datetime=unique_timestamps)
            .to_array("pv_id")
            .astype("float64")
            .transpose("pv_id", "datetime")
            .values
        )
        site_idx = pd.Index(sites).get_indexer(pv_ids)
        time_idx = unique_timestamps.get_indexer(timestamps)
        found = site_idx >= 0
        values[found] = grid[site_idx[found], time_idx[found]] / 1000  # to convert from w to kw

    return pd.DataFrame(
        {"pv_id": pv_ids, "timestamp": timestamps, "value": values, "horizon_hour": horizons},
        index=horizons,
    )


def get_pv_truth(testset: pd.DataFrame):
    print("Loading PV data")

    # download from hugginface or load from cache
    cache_dir = "data/pv"
    metadata_file = f"{cache_dir}/pv.netcdf"
    if not os.path.exists(metadata_file):
        print("Loading from HF)")
        os.makedirs(cache_dir, exist_ok=True)
        fs.get("datasets/openclimatefix/uk_pv/pv.netcdf", metadata_file)

    # Load in the dataset
    pv_ds = xr.open_dataset(metadata_file, engine="h5netcdf")

    return build_pv_truth(testset, pv_ds)
