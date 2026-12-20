import pandas as pd

from quartz_solar_forecast.eval.metrics import metrics


def test_metrics_uses_one_metadata_row_per_site(capsys):
    # pv_metadata from get_pv_metadata has one row per testset row. Site 1 has three
    # testset rows here, and its results must still be counted once.
    results_df = pd.DataFrame(
        {
            "pv_id": [1, 1, 2, 2],
            "horizon_hour": [0, 1, 0, 1],
            "forecast_power": [1.0, 1.0, 1.0, 1.0],
            "generation_power": [2.0, 2.0, 5.0, 5.0],
        }
    )
    pv_metadata = pd.DataFrame(
        {
            "pv_id": [1, 1, 1, 2],
            "timestamp": pd.to_datetime(
                ["2021-05-08 10:00", "2021-05-09 10:00", "2021-05-10 10:00", "2021-05-08 10:00"]
            ),
            "capacity": [4.0, 4.0, 4.0, 8.0],
        }
    )

    metrics(results_df, pv_metadata, include_night=True)

    # absolute errors 1, 1, 4, 4 and normalised errors 0.25, 0.25, 0.5, 0.5
    first_line = capsys.readouterr().out.splitlines()[0]
    assert first_line == "MAE: 2.5 kw, normalized 37.5 %"
