import os
from unittest import mock

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api.v0 import api as api_module
from api.v0.api import app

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

envs = {
    "ENPHASE_CLIENT_ID": "1",
    "ENPHASE_SYSTEM_ID": "1",
    "ENPHASE_API_KEY": "test_key",
    "ENPHASE_CLIENT_SECRET": "secret_secret",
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


def test_getenphse_authorization_url(client, monkeypatch):

    monkeypatch.setattr(os, "environ", envs)

    response = client.get("/solar_inverters/enphase/auth_url")
    assert response.status_code == 200
    assert isinstance(response.json()["auth_url"], str)


def test_getenphse_token_and_system_id_bad_redirect_url(client, bad_redirect_url, monkeypatch):

    monkeypatch.setattr(os, "environ", envs)

    response = client.post(
        "/solar_inverters/enphase/token_and_id", json={"redirect_url": bad_redirect_url}
    )
    response_body = response.json()
    assert response.status_code == 400
    assert response_body["detail"] == "Invalid redirect URL"


def test_getenphse_token_and_system_id_bad_redirect_url(
    client, bad_redirect_url_correct_param, monkeypatch
):

    monkeypatch.setattr(os, "environ", envs)

    response = client.post(
        "/solar_inverters/enphase/token_and_id",
        json={"redirect_url": bad_redirect_url_correct_param},
    )
    response_body = response.json()
    assert response.status_code == 400
    assert "Error getting access token and system ID: " in response_body["detail"]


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


@pytest.mark.parametrize("inverter_type", [None, "enphase"])
def test_api_forecast_keeps_tilt_and_orientation(client, inverter_type):
    site = {
        "latitude": 51.75,
        "longitude": -1.25,
        "capacity_kwp": 3,
        "tilt": 10,
        "orientation": 90,
    }
    if inverter_type:
        site["inverter_type"] = inverter_type
    seen = []

    def fake_run_forecast(site, ts=None, **kwargs):
        seen.append((site.tilt, site.orientation, site.inverter_type))
        return pd.DataFrame({"power_kw": [0.0]}, index=pd.date_range(ts, periods=1))

    with mock.patch.object(api_module, "run_forecast", fake_run_forecast):
        response = client.post("/forecast/", json={"site": site, "timestamp": "2025-06-01 12:00:00"})

    assert response.status_code == 200
    assert seen
    assert all(tilt == 10 and orientation == 90 for tilt, orientation, _ in seen)
    assert seen[0][2] is None
    assert [s[2] for s in seen[1:]] == ([] if inverter_type is None else [inverter_type])
