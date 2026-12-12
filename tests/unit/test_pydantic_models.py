from quartz_solar_forecast.inverters.mock import MockInverter
from quartz_solar_forecast.pydantic_models import PVSiteWithInverter

SITE = {"latitude": 51.75, "longitude": -1.25, "capacity_kwp": 1.25}


def test_inverter_type_none_is_valid():
    site = PVSiteWithInverter(**SITE, inverter_type=None)
    assert site.inverter_type is None
    assert isinstance(site.get_inverter(), MockInverter)


def test_inverter_type_omitted_is_valid():
    site = PVSiteWithInverter(**SITE)
    assert site.inverter_type is None


def test_inverter_type_json_null_is_valid():
    site = PVSiteWithInverter.model_validate_json(
        '{"latitude": 51.75, "longitude": -1.25, "capacity_kwp": 1.25, "inverter_type": null}'
    )
    assert site.inverter_type is None


def test_inverter_type_schema_lists_supported_types():
    schema = PVSiteWithInverter.model_json_schema()["properties"]["inverter_type"]
    assert schema["enum"] == ["enphase", "solis", "givenergy", "solarman", "victron", None]
