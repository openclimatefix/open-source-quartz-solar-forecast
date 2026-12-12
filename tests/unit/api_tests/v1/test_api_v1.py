import importlib
import os
import sys
from unittest import mock

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api.v1 import api as api_module
from api.v1.api import app

expected_prediction_key = "power_kw"
expected_dict_keys = ["timestamp", "predictions"]
prediction_key = expected_dict_keys[1]
expected_number_of_values = 192
expected_response_on_wrong_types = {
    "detail": [
        {
            "loc": ["body", "site", "latitude"],
            "msg": "Input should be less than or equal to 90",
            "type": "less_than_equal",
            "input": 91,
            "ctx": {"le": 90.0},
        },
        {
            "loc": ["body", "site", "longitude"],
            "msg": "Input should be greater than or equal to -180",
            "type": "greater_than_equal",
            "input": -181,
            "ctx": {"ge": -180.0},
        },
        {
            "loc": ["body", "site", "capacity_kwp"],
            "msg": "Input should be greater than or equal to 0",
            "type": "greater_than_equal",
            "input": -1,
            "ctx": {"ge": 0.0},
        },
        {
            "loc": ["body", "site", "tilt"],
            "msg": "Input should be less than or equal to 90",
            "type": "less_than_equal",
            "input": 91,
            "ctx": {"le": 90.0},
        },
        {
            "loc": ["body", "site", "orientation"],
            "msg": "Input should be less than or equal to 360",
            "type": "less_than_equal",
            "input": 361,
            "ctx": {"le": 360.0},
        },
    ]
}


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def body():
    return {
        "site": {
            "latitude": -90,
            "longitude": -180,
            "capacity_kwp": 0,
            "tilt": 35,
            "orientation": 180,
            "inverter_type": "string",
        },
        "timestamp": "2021-01-26 01:15:00",
        "live_generation": [
            {
                "timestamp": "2021-01-26 01:10:00",
                "generation": 0.0
            }
        ]
    }


@pytest.fixture
def body_short():
    return {
        "site": {
            "latitude": -90,
            "longitude": -180,
            "capacity_kwp": 0,
        },
        "timestamp": "2021-01-26 01:15:00",
    }


@pytest.fixture
def body_wrong():
    return {
        "site": {
            "latitude": 91,
            "longitude": -181,
            "capacity_kwp": -1,
            "tilt": 91,
            "orientation": 361,
            "inverter_type": "string",
        },
        "timestamp": "2021-01-26 01:15:00",
    }


@pytest.fixture
def bad_redirect_url(client):
    return "url"


@pytest.fixture
def bad_redirect_url_correct_param(client):
    return "url?code=code"


def test_api_ok(client, body):
    response = client.post("/forecast/", json=body)
    response_body = response.json()
    assert response.status_code == 200
    assert isinstance(response_body[prediction_key][expected_prediction_key], dict)
    assert all(
        [key in response_body.keys() for key in expected_dict_keys]
    ), "Expected dictonary key is missing"
    assert (
        len(response_body[prediction_key][expected_prediction_key]) == expected_number_of_values
    ), "Expected number of values is wrong"


def test_api_ok_short(client, body_short):
    response = client.post("/forecast/", json=body_short)
    response_body = response.json()

    assert response.status_code == 200
    assert isinstance(response_body[prediction_key][expected_prediction_key], dict)
    assert all(
        [key in response_body.keys() for key in expected_dict_keys]
    ), "Expected dictonary key is missing"
    assert len(response_body[prediction_key][expected_prediction_key]) == expected_number_of_values


def test_api_wrong_body(client, body_wrong):
    # Tests all wrong data types responses
    response = client.post("/forecast/", json=body_wrong)
    response_body = response.json()

    assert response.status_code == 422
    assert response_body == expected_response_on_wrong_types




def _import_api_module(monkeypatch):
    """Import a fresh copy of api.v1.api and restore the original module afterwards."""
    monkeypatch.delitem(sys.modules, "api.v1.api")
    monkeypatch.setattr(sys.modules["api.v1"], "api", api_module)
    return importlib.import_module("api.v1.api")


def test_apitally_is_not_initialised_without_client_id(monkeypatch):
    monkeypatch.delenv("APITALLY_CLIENT_ID", raising=False)
    with mock.patch("apitally.fastapi.init") as init:
        _import_api_module(monkeypatch)
    init.assert_not_called()


def test_apitally_init_options(monkeypatch):
    monkeypatch.setenv("APITALLY_CLIENT_ID", "apt_" + "a" * 24)
    monkeypatch.setenv("APITALLY_ENVIRONMENT", "test_env")
    with mock.patch("apitally.fastapi.init") as init:
        module = _import_api_module(monkeypatch)
    init.assert_called_once_with(
        module.app,
        write_token="apt_" + "a" * 24,
        env="test_env",
        capture_request_headers=True,
        capture_request_body=True,
        capture_response_body=True,
        capture_logs=True,
    )


@pytest.mark.parametrize(
    "timestamp, expected",
    [
        ("2025-06-01T12:00:00+02:00", "2025-06-01 10:00:00"),
        ("2025-06-01T12:00:00Z", "2025-06-01 12:00:00"),
        ("2025-06-01T12:00:00", "2025-06-01 12:00:00"),
    ],
)
def test_api_timestamp_is_converted_to_utc(client, timestamp, expected):
    site = {"latitude": 51.5, "longitude": -0.1, "capacity_kwp": 4}
    seen = {}

    def fake_run_forecast(site, ts=None, **kwargs):
        seen["ts"] = ts
        return pd.DataFrame({"power_kw": [0.0]}, index=pd.date_range(ts, periods=1))

    with mock.patch.object(api_module, "run_forecast", fake_run_forecast):
        response = client.post("/forecast/", json={"site": site, "timestamp": timestamp})

    assert response.status_code == 200
    assert seen["ts"] == pd.Timestamp(expected)
    assert seen["ts"].tzinfo is None
    assert pd.Timestamp(response.json()["timestamp"]) == pd.Timestamp(expected)


def test_api_live_generation_mixed_offsets_are_converted_to_utc(client):
    site = {"latitude": 51.5, "longitude": -0.1, "capacity_kwp": 4}
    live_generation = [
        {"timestamp": "2025-10-26T01:45:00+02:00", "generation": 1.0},
        {"timestamp": "2025-10-26T02:00:00+01:00", "generation": 2.0},
    ]
    seen = {}

    def fake_run_forecast(site, ts=None, live_generation=None, **kwargs):
        seen["live_generation"] = live_generation
        return pd.DataFrame({"power_kw": [0.0]}, index=pd.date_range(ts, periods=1))

    with mock.patch.object(api_module, "run_forecast", fake_run_forecast):
        response = client.post(
            "/forecast/",
            json={
                "site": site,
                "timestamp": "2025-10-26T02:15:00+01:00",
                "live_generation": live_generation,
            },
        )

    assert response.status_code == 200
    timestamps = seen["live_generation"]["timestamp"]
    assert list(timestamps) == [pd.Timestamp("2025-10-25 23:45"), pd.Timestamp("2025-10-26 01:00")]
    assert timestamps.dt.tz is None
