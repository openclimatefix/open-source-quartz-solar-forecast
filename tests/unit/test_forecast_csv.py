import pandas as pd
import pytest

import quartz_solar_forecast.utils.forecast_csv as forecast_csv


@pytest.mark.parametrize("index_name", [None, "date"])
def test_forecast_for_site_time_column(monkeypatch, index_name):
    index = pd.date_range("2024-03-10", periods=4, freq="h", name=index_name)

    def mock_forecast(site, model="gb", ts=None, nwp_source="icon"):
        return pd.DataFrame({"power_kw": [0.1, 0.5, 0.8, 0.6]}, index=index)

    monkeypatch.setattr(forecast_csv, "run_forecast", mock_forecast)

    predictions = forecast_csv.forecast_for_site(51.75, -1.25, 1.25)

    assert list(predictions.columns) == ["datetime", "power_kw"]
    assert list(predictions["datetime"]) == list(index)
