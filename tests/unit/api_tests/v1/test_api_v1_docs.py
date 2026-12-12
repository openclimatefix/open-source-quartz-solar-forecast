import json
import re
from unittest import mock

import pandas as pd
from fastapi.testclient import TestClient

from api.v1 import api as api_module


def test_api_description_examples():
    request_example = re.search(r"-d '(\{.*?\n\})'", api_module.description, re.S).group(1)
    response_example = re.search(r"```json\n(.*?)\n```", api_module.description, re.S).group(1)
    request_body = json.loads(request_example)
    response_body = json.loads(response_example)

    def fake_run_forecast(site, ts=None, **kwargs):
        index = pd.date_range(ts, periods=2, freq="15min")
        return pd.DataFrame({"power_kw": [1.0, 2.0]}, index=index)

    with mock.patch.object(api_module, "run_forecast", fake_run_forecast):
        response = TestClient(api_module.app).post("/forecast/", json=request_body)

    assert response.status_code == 200
    assert response.json().keys() == response_body.keys()
    assert isinstance(response_body["predictions"]["power_kw"], dict)
    assert isinstance(response.json()["predictions"]["power_kw"], dict)
