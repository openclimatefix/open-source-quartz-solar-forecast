"""Offline tests for the default timestamp of run_forecast (no network, clock patched).

The patched clock puts the UTC time and the local time on different days and at different
offsets from the 15 minute grid, so the tests do not depend on the TZ of the machine.
"""

from datetime import datetime

import pandas as pd
import pytest

import quartz_solar_forecast.forecast as forecast_module
from quartz_solar_forecast.forecast import run_forecast
from quartz_solar_forecast.pydantic_models import PVSite

NOW_UTC = pd.Timestamp("2025-06-01 23:07:30", tz="UTC")
LOCAL_OFFSET = pd.Timedelta(hours=5)


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch):
    def fake_now(tz=None):
        if tz is None:
            return (NOW_UTC + LOCAL_OFFSET).tz_localize(None)
        return NOW_UTC.tz_convert(tz)

    class FrozenDatetime(datetime):
        @classmethod
        def today(cls):
            return (NOW_UTC + LOCAL_OFFSET).tz_localize(None).to_pydatetime()

    monkeypatch.setattr(pd.Timestamp, "now", staticmethod(fake_now))
    monkeypatch.setattr(forecast_module, "datetime", FrozenDatetime)


@pytest.fixture
def site():
    return PVSite(latitude=51.5, longitude=-0.1, capacity_kwp=4)


def test_gb_default_ts_is_utc_floor(monkeypatch, site):
    seen = {}

    def fake_forecast(nwp_source, nwp_xr, pv_xr, ts, model=None):
        seen["ts"] = ts
        return pd.DataFrame({"power_kw": [0.0]}, index=[ts])

    monkeypatch.setattr(forecast_module, "get_nwp", lambda site, ts, nwp_source: None)
    monkeypatch.setattr(forecast_module, "make_pv_data", lambda site, ts, live_generation: None)
    monkeypatch.setattr(forecast_module, "forecast_v1_tilt_orientation", fake_forecast)

    result = run_forecast(site=site, model="gb")

    assert seen["ts"] == pd.Timestamp("2025-06-01 23:00")
    assert result.index[0] == pd.Timestamp("2025-06-01 23:00")


def test_multi_nwp_default_ts_is_utc_floor(monkeypatch, site):
    seen = {}

    def fake_v3(site, ts, model=None):
        seen["ts"] = ts
        return pd.DataFrame({"power_kw": [0.0]}, index=[ts])

    monkeypatch.setattr(forecast_module, "forecast_v3", fake_v3)

    run_forecast(site=site, model="multi_nwp")

    assert seen["ts"] == pd.Timestamp("2025-06-01 23:00")


def test_xgb_default_start_is_utc(monkeypatch, site):
    seen = {}

    class FakePredictor:
        def load_model(self):
            pass

        def predict_power_output(self, **kwargs):
            seen.update(kwargs)
            dates = pd.date_range("2025-06-01", periods=72, freq="h")
            return pd.DataFrame({"date": dates, "power_kw": 1.0})

    monkeypatch.setattr(forecast_module, "TryolabsSolarPowerPredictor", FakePredictor)

    result = run_forecast(site=site, model="xgb")

    assert seen["start_date"] == "2025-06-01"
    assert result.index[0] == pd.Timestamp("2025-06-01 23:00")
