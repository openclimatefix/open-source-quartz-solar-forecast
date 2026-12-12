from quartz_solar_forecast.eval.metrics import mean_baseline_abs_error, metrics
import pandas as pd
import numpy as np


def test_metrics():

    # create a fake dataframe

    results_df = pd.DataFrame(
        columns=[
            "pv_id",
            "timestamp",
            "horizon_hour",
            "forecast_power",
            "generation_power",
        ],
        data=np.random.random((100, 5)),
    )

    pv_metadata = pd.DataFrame(
        columns=[
            "pv_id",
            "capacity",
        ],
        data=np.random.random((100, 2)),
    )

    # call the metrics function
    metrics(results_df, pv_metadata)


def _results_and_metadata():
    # site 1: generation 0.0, 1.0, 5.0 (mean 2.0), site 2: generation 3.0, 5.0 (mean 4.0)
    results_df = pd.DataFrame(
        {
            "pv_id": [1, 1, 1, 2, 2],
            "timestamp": pd.date_range("2021-05-08 10:00", periods=5, freq="h"),
            "horizon_hour": [0, 1, 2, 0, 1],
            "forecast_power": [1.0, 1.0, 2.0, 4.0, 4.0],
            "generation_power": [0.0, 1.0, 5.0, 3.0, 5.0],
        }
    )
    pv_metadata = pd.DataFrame({"pv_id": [1, 2], "capacity": [4.0, 2.0]})
    return results_df, pv_metadata


def test_mean_baseline_abs_error():
    results_df, _ = _results_and_metadata()
    error = mean_baseline_abs_error(results_df)
    # |2-0|, |2-1|, |2-5|, |4-3|, |4-5|
    assert error.tolist() == [2.0, 1.0, 3.0, 1.0, 1.0]


def test_mean_baseline_abs_error_ignores_missing_generation():
    results_df, _ = _results_and_metadata()
    results_df.loc[2, "generation_power"] = np.nan
    error = mean_baseline_abs_error(results_df)
    # site 1 mean is 0.5 without the missing value
    assert error.iloc[:2].tolist() == [0.5, 0.5]
    assert np.isnan(error.iloc[2])


def test_metrics_prints_baseline_with_night(capsys):
    results_df, pv_metadata = _results_and_metadata()
    metrics(results_df, pv_metadata, include_night=True)
    out = capsys.readouterr().out
    # model abs errors 1, 0, 3, 1, 1: MAE 1.2, normalized (0.25, 0, 0.75, 0.5, 0.5) mean 0.4
    assert "MAE: 1.2 kw, normalized 40.0 %" in out
    # baseline abs errors 2, 1, 3, 1, 1: MAE 1.6, normalized (0.5, 0.25, 0.75, 0.5, 0.5) mean 0.5
    assert "Reference baseline" in out
    assert "uses test data" in out
    assert "MAE: 1.6 kw, normalized 50.0 %" in out


def test_metrics_baseline_uses_day_filter(capsys):
    results_df, pv_metadata = _results_and_metadata()
    # night rows (generation <= 0.1) are removed before the site mean is taken
    metrics(results_df, pv_metadata, include_night=False)
    out = capsys.readouterr().out
    # site 1 keeps 1.0 and 5.0 (mean 3.0), site 2 keeps 3.0 and 5.0 (mean 4.0)
    # baseline abs errors 2, 2, 1, 1: MAE 1.5, normalized (0.5, 0.5, 0.5, 0.5) mean 0.5
    assert "MAE: 1.5 kw, normalized 50.0 %" in out
    # model abs errors 0, 3, 1, 1: MAE 1.25, normalized (0, 0.75, 0.5, 0.5) mean 0.4375
    assert "MAE: 1.25 kw, normalized 43.75 %" in out
