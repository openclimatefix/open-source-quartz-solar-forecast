"""Unit tests of the capacity getter that is set on the psp model."""

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from quartz_solar_forecast.forecasts.v1_tilt_orientation import site_capacity_getter

SITE_CAPACITY = 4.0


def pv_dataset(power, start="2025-06-01 00:00", freq="15min"):
    ts = pd.date_range(start, periods=len(power), freq=freq)
    return xr.Dataset(
        {"power": ("ts", np.asarray(power, dtype=float))},
        coords={"ts": ts, "capacity": SITE_CAPACITY},
    )


def test_two_readings_give_site_capacity():
    assert site_capacity_getter(pv_dataset([0.3, 0.4])) == SITE_CAPACITY


def test_empty_and_nan_history_give_site_capacity():
    assert site_capacity_getter(pv_dataset([])) == SITE_CAPACITY
    assert site_capacity_getter(pv_dataset([np.nan])) == SITE_CAPACITY


def test_week_with_positive_quantile_gives_quantile():
    power = np.abs(np.sin(np.linspace(0, 14 * np.pi, 7 * 96 + 1))) * 3.0
    data = pv_dataset(power)
    assert site_capacity_getter(data) == pytest.approx(float(np.quantile(power, 0.99)))


def test_week_of_zeros_gives_site_capacity():
    assert site_capacity_getter(pv_dataset(np.zeros(7 * 96 + 1))) == SITE_CAPACITY


def test_span_is_taken_from_non_nan_values():
    power = np.full(7 * 96 + 1, np.nan)
    power[-8:] = 2.0
    assert site_capacity_getter(pv_dataset(power)) == SITE_CAPACITY
