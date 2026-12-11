"""Offline tests for how live generation reaches the gb model.

Weather is synthetic clear-sky data and inverters are stubs, so no network is used.
"""

import numpy as np
import pandas as pd
import pvlib
import pytest

from quartz_solar_forecast.data import format_nwp_data
from quartz_solar_forecast.forecast import run_forecast
from quartz_solar_forecast.pydantic_models import PVSite, PVSiteWithInverter

LAT, LON = 51.5, -0.1


def synthetic_nwp(site, ts, nwp_source="icon"):
    """Replacement for quartz_solar_forecast.forecast.get_nwp with clear-sky hourly weather."""
    times = pd.date_range(pd.Timestamp(ts).normalize(), periods=8 * 24, freq="h")
    ghi = pvlib.location.Location(site.latitude, site.longitude).get_clearsky(
        times.tz_localize("UTC")
    )["ghi"].to_numpy()
    df = pd.DataFrame(
        {
            "t": 15.0,
            "prate": 0.0,
            "lcc": 0.0,
            "mcc": 0.0,
            "hcc": 0.0,
            "si10": 10.0,
            "dswrf": ghi,
            "dlwrf": 0.75 * ghi,
            "vis": 24000.0,
        },
        index=times,
    ).astype("float64")
    return format_nwp_data(df, nwp_source, site)


def clear_sky_pv_kw(capacity_kw, start, end, tilt=35, orientation=180):
    """Clear-sky PV power in kW every 15 minutes with naive UTC timestamps."""
    times = pd.date_range(start, end, freq="15min")
    location = pvlib.location.Location(LAT, LON)
    aware = times.tz_localize("UTC")
    solpos = location.get_solarposition(aware)
    clearsky = location.get_clearsky(aware)
    poa = pvlib.irradiance.get_total_irradiance(
        tilt,
        orientation,
        solpos["apparent_zenith"],
        solpos["azimuth"],
        clearsky["dni"],
        clearsky["ghi"],
        clearsky["dhi"],
    )["poa_global"].fillna(0)
    power = 0.8 * capacity_kw * np.clip(poa.to_numpy() / 1000.0, 0, None)
    return pd.DataFrame({"timestamp": times, "power_kw": power})


@pytest.fixture(autouse=True)
def offline_nwp(monkeypatch):
    monkeypatch.setattr("quartz_solar_forecast.forecast.get_nwp", synthetic_nwp)


def forecast(capacity, ts, live=None, site_class=PVSite, **site_kwargs):
    site = site_class(latitude=LAT, longitude=LON, capacity_kwp=capacity, **site_kwargs)
    return run_forecast(site=site, ts=ts, live_generation=live)["power_kw"]


def stub_inverter(monkeypatch, history):
    class StubInverter:
        def get_data(self, ts):
            return history.copy()

    monkeypatch.setattr(PVSiteWithInverter, "get_inverter", lambda self: StubInverter())


def energy(power):
    return power.sum() / 4


def test_night_reading_does_not_change_forecast():
    ts = pd.Timestamp("2025-06-01 02:00")
    one_zero = pd.DataFrame({"timestamp": [pd.Timestamp("2025-06-01 01:45")], "power_kw": [0.0]})
    without_live = forecast(4, ts)
    with_live = forecast(4, ts, one_zero)
    assert energy(without_live) > 10
    assert energy(with_live) == pytest.approx(energy(without_live), rel=0.01)


def test_short_cloudy_history_does_not_collapse_forecast():
    ts = pd.Timestamp("2025-06-01 07:00")
    cloudy = pd.DataFrame(
        {"timestamp": pd.to_datetime(["2025-06-01 06:30", "2025-06-01 06:45"]), "power_kw": [0.3, 0.4]}
    )
    without_live = forecast(4, ts)
    with_cloudy = forecast(4, ts, cloudy)
    # without live data 34.33 kWh, on main 16.06 kWh, with the site capacity 22.32 kWh. The
    # lower readings still reduce the forecast through the recent power feature.
    assert energy(with_cloudy) > 0.6 * energy(without_live)


def test_api_example_live_data_keeps_site_capacity():
    ts = pd.Timestamp("2025-06-01 10:00")
    live = pd.DataFrame(
        {"timestamp": pd.to_datetime(["2025-06-01 09:30", "2025-06-01 09:45"]), "power_kw": [2.2, 2.5]}
    )
    without_live = forecast(5, ts)
    with_live = forecast(5, ts, live)
    # without live data 42.54 kWh, on main 40.79 kWh, with the site capacity 41.06 kWh
    assert energy(with_live) == pytest.approx(energy(without_live), rel=0.1)


def test_week_of_clear_sky_history_is_used():
    ts = pd.Timestamp("2025-06-01 10:00")
    week = clear_sky_pv_kw(5, "2025-05-25 00:00", "2025-06-01 09:45")
    with_week = forecast(5, ts, week)
    assert energy(with_week) == pytest.approx(53.622799, abs=1e-5)
    assert not np.allclose(with_week, forecast(5, ts))


def test_inverter_data_scaled_like_live_generation_argument(monkeypatch):
    capacity = 8.0
    ts = pd.Timestamp("2025-06-01 10:00")
    history = clear_sky_pv_kw(capacity, "2025-05-25 00:00", "2025-06-01 09:45")
    stub_inverter(monkeypatch, history)

    via_argument = forecast(capacity, ts, history.copy())
    via_inverter = forecast(capacity, ts, site_class=PVSiteWithInverter, inverter_type="enphase")
    pd.testing.assert_series_equal(via_inverter, via_argument)


def test_live_generation_argument_is_not_modified():
    capacity = 8.0
    ts = pd.Timestamp("2025-06-01 10:00")
    history = clear_sky_pv_kw(capacity, "2025-05-25 00:00", "2025-06-01 09:45")
    original = history.copy()
    forecast(capacity, ts, history)
    pd.testing.assert_frame_equal(history, original)
