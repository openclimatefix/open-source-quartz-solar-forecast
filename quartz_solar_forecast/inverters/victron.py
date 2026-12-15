from collections.abc import Callable
from datetime import datetime, timedelta

import pandas as pd
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from quartz_solar_forecast.inverters.inverter import AbstractInverter

try:
    from ocf_vrmapi.vrm import VRM_API
except ImportError:
    print("Tried to import ocf_vrmapi but couldnt, Victron Inverter functions won't work")


# ocf_vrmapi requests the statistics with interval="15mins"
INTERVAL_HOURS = 0.25
PV_FLOWS = ("Pc", "Pb", "Pg")


class VictronSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    username: str = Field(alias="VICTRON_USER")
    password: str = Field(alias="VICTRON_PASS")


class VictronInverter(AbstractInverter):
    def __init__(self, get_sites: Callable, get_kwh_stats: Callable):
        self.__get_sites = get_sites
        self.__get_kwh_stats = get_kwh_stats

    @classmethod
    def from_settings(cls, settings: VictronSettings):
        api = VRM_API(username=settings.username, password=settings.password)

        def get_sites():
            return api.get_user_sites(api.user_id)

        end = datetime.now()
        start = end - timedelta(weeks=1)

        def get_kwh_stats(site_id):
            return api.get_kwh_stats(site_id, start=start, end=end)

        return cls(get_sites, get_kwh_stats)

    def get_data(self, ts: pd.Timestamp) -> pd.DataFrame:
        sites = self.__get_sites()
        # get first site (bit of a guess)
        first_site_id = sites["records"][0]["idSite"]

        stats = self.__get_kwh_stats(first_site_id)

        records = stats["records"]

        # "kwh" is the sum of all energy flows per interval (PV, battery and grid), so
        # the PV generation is the sum of the flows that start at PV: to consumers (Pc),
        # to battery (Pb) and to grid (Pg). Flows without records are zero.
        timestamps = pd.DataFrame(records["kwh"], columns=["timestamp", "kwh"])["timestamp"]
        pv_kwh = pd.Series(0.0, index=timestamps)
        for flow in PV_FLOWS:
            if flow in records:
                values = pd.DataFrame(records[flow], columns=["timestamp", "kwh"])
                pv_kwh = pv_kwh.add(values.set_index("timestamp")["kwh"], fill_value=0.0)
        pv_kwh = pv_kwh.reindex(timestamps)

        df = pd.DataFrame(
            {
                "timestamp": pd.to_datetime(timestamps, unit="ms"),
                "power_kw": pv_kwh.to_numpy() / INTERVAL_HOURS,
            }
        )
        return df
