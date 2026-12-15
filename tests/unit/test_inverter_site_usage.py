import importlib.util
from pathlib import Path
from unittest import mock

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_inverter_example_passes_inverter_type_to_forecast():
    pytest.importorskip("plotly")
    spec = importlib.util.spec_from_file_location(
        "inverter_example", ROOT / "examples" / "inverter_example.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    result = pd.DataFrame({"power_kw": [1.0]})
    with (
        mock.patch.object(module, "run_forecast", return_value=result) as run_forecast,
        mock.patch("plotly.graph_objects.Figure.show"),
    ):
        module.main(save_outputs=False)

    site_live = run_forecast.call_args_list[0].kwargs["site"]
    assert site_live.inverter_type == "enphase"
    assert getattr(run_forecast.call_args_list[1].kwargs["site"], "inverter_type", None) is None


def test_dashboard_2_posts_inverter_type():
    pytest.importorskip("plotly")
    testing = pytest.importorskip("streamlit.testing.v1")
    app = testing.AppTest.from_file(
        str(ROOT / "dashboards" / "dashboard_2" / "app.py"), default_timeout=30
    )
    app.run()
    app.sidebar.selectbox[0].select("Solis")
    response = mock.Mock()
    response.json.return_value = {}
    with mock.patch("requests.post", return_value=response) as post:
        app.run()
        app.sidebar.button[0].click()
        app.run()

    assert not app.exception
    assert post.call_args.kwargs["json"]["site"]["inverter_type"] == "solis"
