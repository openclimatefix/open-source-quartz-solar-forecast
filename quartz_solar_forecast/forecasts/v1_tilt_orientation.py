import os

import numpy as np
import pandas as pd
import xarray as xr
from psp.data_sources.nwp import NwpDataSource
from psp.data_sources.pv import NetcdfPvDataSource
from psp.serialization import load_model
from psp.typings import X

dir_path = os.path.dirname(os.path.realpath(__file__))

# The model takes the capacity of a site from the 0.99 quantile of the PV history it is given and
# only uses the capacity of the site when that history is empty. It looks back 7 days (from
# midnight), and inverter adapters return one week of data, so 6 days counts as covering it.
MIN_LIVE_HISTORY = pd.Timedelta(days=6)


def site_capacity_getter(d: xr.Dataset) -> float:
    """
    Capacity getter for the psp model: the 0.99 quantile of the PV history if it covers at
    least MIN_LIVE_HISTORY and is positive, otherwise the capacity of the site.

    :param d: the PV data of the site from psp, with the variable "power" over the dimension
        "ts" and the coordinate "capacity"
    :return: the capacity in the units of the PV data
    """
    power = d["power"]
    valid_ts = power.coords["ts"].values[np.isfinite(power.values)]
    if len(valid_ts) > 0 and valid_ts.max() - valid_ts.min() >= np.timedelta64(MIN_LIVE_HISTORY):
        quantile = float(power.quantile(0.99))
        if np.isfinite(quantile) and quantile > 0:
            return quantile
    return float(d.coords["capacity"].values)


def forecast_v1_tilt_orientation(
    nwp_source: str, nwp_xr: xr.Dataset, pv_xr: xr.Dataset, ts: pd.Timestamp, model=None
):
    """
    Run the forecast

    This runs the pv-site-prediction model, that uses tilt and orientation from the psp library.
    """

    if model is None:
        model = load_model(f"{dir_path}/../models/model-0.4.0.pkl")

    # format pv and nwp data
    pv_data_source = NetcdfPvDataSource(
        pv_xr,
        id_dim_name="pv_id",
        timestamp_dim_name="timestamp",
        rename={"generation_kw": "power", "kwp": "capacity"},
        ignore_pv_ids=[],
    )
    # make NwpDataSource
    nwp = NwpDataSource(nwp_xr, value_name=nwp_source)
    model.set_data_sources(pv_data_source=pv_data_source, nwp_data_sources={nwp_source: nwp})
    # private attribute of the psp model, psp is pinned in pyproject.toml
    model._capacity_getter = site_capacity_getter

    # make prediction.
    # Note pv_id=1 is arbitrary, but the pv_xr must have this in it.
    x = X(pv_id="1", ts=ts)
    pred = model.predict(x)

    # format into timerange and put into pd dataframe
    times = pd.date_range(start=x.ts, periods=len(pred.powers), freq="15min")
    pred_df = pd.DataFrame({"power_kw": pred.powers}, index=times)

    return pred_df
