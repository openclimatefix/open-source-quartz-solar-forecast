import datetime as dt

import pandas as pd
import pytest
import requests
from requests_cache.policy import CacheActions

from quartz_solar_forecast import data
from quartz_solar_forecast.pydantic_models import PVSite
from quartz_solar_forecast.weather.open_meteo import (
    FORECAST_CACHE_EXPIRE_AFTER,
    get_cached_session,
)

FORECAST_URL = "https://api.open-meteo.com/v1/dwd-icon?latitude=51.5&longitude=-0.1"
ARCHIVE_URL = (
    "https://archive-api.open-meteo.com/v1/archive?latitude=51.5&longitude=-0.1"
)


def _expire_after(session, url):
    request = requests.Request("GET", url).prepare()
    key = session.cache.create_key(request)
    return CacheActions.from_request(key, request, session.settings).expire_after


@pytest.fixture
def session(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return get_cached_session()


def test_forecast_url_expires(session):
    assert _expire_after(session, FORECAST_URL) == FORECAST_CACHE_EXPIRE_AFTER


def test_archive_url_never_expires(session):
    assert _expire_after(session, ARCHIVE_URL) == -1


@pytest.mark.parametrize("days_back, expected", [(0, "forecast"), (200, "archive")])
def test_get_nwp_uses_expiring_session(tmp_path, monkeypatch, days_back, expected):
    monkeypatch.chdir(tmp_path)
    used = {}

    def fake_client(session):
        used["expire_after"] = _expire_after(
            session, ARCHIVE_URL if expected == "archive" else FORECAST_URL
        )
        raise RuntimeError("stop before the network call")

    monkeypatch.setattr(data.openmeteo_requests, "Client", fake_client)
    ts = pd.Timestamp(dt.datetime.now() - dt.timedelta(days=days_back))
    with pytest.raises(RuntimeError, match="stop before"):
        data.get_nwp(PVSite(latitude=51.5, longitude=-0.1, capacity_kwp=1), ts)
    assert used["expire_after"] == (
        -1 if expected == "archive" else FORECAST_CACHE_EXPIRE_AFTER
    )
