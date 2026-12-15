from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from quartz_solar_forecast import forecast
from quartz_solar_forecast.pydantic_models import PVSite

SITE = PVSite(latitude=51.75, longitude=-1.25, capacity_kwp=1.25)
UTC_START = datetime(2026, 6, 1, 12, 0)


@pytest.fixture
def received(monkeypatch):
    """Replace the predictors with fakes that record ts and return a naive UTC forecast."""
    calls = []

    def fake_predict(ts):
        calls.append(ts)
        index = pd.date_range(UTC_START, periods=3, freq="15min", name="date")
        return pd.DataFrame({"power_kw": [0.1, 0.2, 0.3]}, index=index)

    monkeypatch.setattr(forecast, "predict_ocf", lambda site, model, ts, *rest: fake_predict(ts))
    monkeypatch.setattr(forecast, "predict_tryolabs", lambda site, ts: fake_predict(ts))
    monkeypatch.setattr(forecast, "forecast_v3", lambda site, ts: fake_predict(ts))
    return calls


@pytest.mark.parametrize("model", ["gb", "xgb", "multi_nwp"])
def test_aware_ts_is_passed_as_naive_utc_and_output_is_aware(received, model):
    tz = timezone(timedelta(hours=-7))
    ts = datetime(2026, 6, 1, 5, 0, tzinfo=tz)

    df = forecast.run_forecast(site=SITE, model=model, ts=ts)

    assert received == [UTC_START]
    assert received[0].tzinfo is None
    assert str(df.index.tz) == str(tz)
    assert df.index[0] == pd.Timestamp(ts)
    assert df.index.name == "date"


def test_aware_iso_string_is_supported(received):
    df = forecast.run_forecast(site=SITE, model="gb", ts="2026-06-01T14:00:00+02:00")

    assert received == [UTC_START]
    assert df.index[0] == pd.Timestamp("2026-06-01T14:00:00+02:00")


@pytest.mark.parametrize("ts", [UTC_START, "2026-06-01T12:00:00", None])
def test_naive_or_missing_ts_is_unchanged(received, ts):
    df = forecast.run_forecast(site=SITE, model="gb", ts=ts)

    assert received == [ts]
    assert df.index.tz is None
