import asyncio
from datetime import UTC, datetime, timedelta
from unittest import mock

import pandas as pd

from quartz_solar_forecast.inverters import solis
from quartz_solar_forecast.inverters.solis import SoliscloudAPI, SolisData, SolisSettings

# 25 hours ago is never on the current UTC day and is always inside the 7 day window.
NOW = datetime.now(UTC).replace(second=0, microsecond=0) - timedelta(hours=25)
NOW = NOW.replace(minute=NOW.minute - NOW.minute % 5)


def _ms(offset_minutes: int = 0) -> int:
    return int((NOW + timedelta(minutes=offset_minutes)).timestamp() * 1000)


def _fetch(inverter_list, inverter_day):
    """Run SolisData.get_solis_data with a mocked SoliscloudAPI. No network is used."""
    settings = SolisSettings(SOLIS_CLOUD_API_KEY="key", SOLIS_CLOUD_API_KEY_SECRET="secret")

    async def get_inverter_list(self, soliscloud):
        return inverter_list

    async def no_sleep(_):
        return None

    session = mock.MagicMock()
    session.return_value.__aenter__ = mock.AsyncMock(return_value=None)
    session.return_value.__aexit__ = mock.AsyncMock(return_value=False)
    with (
        mock.patch.object(SolisData, "get_inverter_list", get_inverter_list),
        mock.patch.object(SoliscloudAPI, "inverter_day", inverter_day),
        mock.patch.object(solis.asyncio, "sleep", no_sleep),
        mock.patch.object(solis, "ClientSession", session),
    ):
        return asyncio.run(SolisData(settings).get_solis_data())


def _day_data(readings):
    """Build an inverter_day mock. readings maps inverter sn to a list of (offset, watt)."""

    async def inverter_day(self, key, secret, *, currency, time, time_zone, inverter_sn):
        if time != NOW.strftime("%Y-%m-%d"):
            return []
        return [
            {"dataTimestamp": _ms(offset), "pac": watt} for offset, watt in readings[inverter_sn]
        ]

    return inverter_day


def test_two_inverters_are_summed_per_timestamp():
    readings = {"A": [(0, 2000.0), (5, 2500.0)], "B": [(0, 1000.0), (5, 500.0)]}
    out = _fetch([{"sn": "A"}, {"sn": "B"}], _day_data(readings))

    assert out["timestamp"].is_unique
    assert out["power_kw"].tolist() == [3.0, 3.0]
    assert list(out.columns) == ["timestamp", "power_kw"]


def test_inverter_readings_are_aligned_to_a_5_minute_grid():
    # Inverter B reports 2 minutes after inverter A.
    readings = {"A": [(0, 2000.0), (5, 2000.0)], "B": [(2, 1000.0), (7, 1000.0)]}
    out = _fetch([{"sn": "A"}, {"sn": "B"}], _day_data(readings))

    assert out["timestamp"].is_unique
    assert out["power_kw"].tolist() == [3.0, 3.0]


def test_single_inverter_is_unchanged():
    out = _fetch([{"sn": "A"}], _day_data({"A": [(0, 2000.0), (5, 1000.0)]}))

    assert out["power_kw"].tolist() == [2.0, 1.0]


def test_incomplete_bins_are_dropped():
    readings = {"A": [(0, 2000.0), (5, 2000.0)], "B": [(0, 1000.0)]}
    out = _fetch([{"sn": "A"}, {"sn": "B"}], _day_data(readings))

    assert out["power_kw"].tolist() == [3.0]
    assert out["timestamp"].iloc[0] == pd.Timestamp(NOW.replace(tzinfo=None))


def test_failed_day_is_skipped():
    calls = []
    good = _day_data({"A": [(0, 2000.0), (5, 1000.0)]})

    async def inverter_day(self, key, secret, **kwargs):
        calls.append(kwargs["time"])
        if len(calls) == 1:
            raise RuntimeError("API down")
        return await good(self, key, secret, **kwargs)

    out = _fetch([{"sn": "A"}], inverter_day)

    assert len(calls) == 7
    assert out["power_kw"].tolist() == [2.0, 1.0]


def test_all_days_failing_returns_empty_frame():
    async def inverter_day(self, key, secret, **kwargs):
        raise RuntimeError("API down")

    out = _fetch([{"sn": "A"}], inverter_day)

    assert out.empty
    assert list(out.columns) == ["timestamp", "power_kw"]
