from types import SimpleNamespace

import pytest
from products import DEFAULT_PRODUCT, component_clause, components_for, product_of


def _issue(*components):
    return SimpleNamespace(fields=SimpleNamespace(components=[SimpleNamespace(name=c) for c in components]))


def test_components_for_is_case_insensitive():
    assert components_for("alp il") == ["ALP IL - Administration", "ALP IL - Operation", "ALP IL - Reservation"]


def test_components_for_unknown_product_raises():
    with pytest.raises(ValueError):
        components_for("Midoco")


def test_alp_il_component_makes_issue_alp_il():
    assert product_of(_issue("ALP IL - Reservation")) == "ALP IL"


def test_service_center_issue_is_bistro_connect():
    assert product_of(_issue("Service center")) == "Bistro Connect"


def test_issue_without_components_falls_back_to_default_product():
    assert product_of(_issue()) == DEFAULT_PRODUCT == "Bistro Connect"


def test_component_clause_include_and_exclude():
    assert component_clause("ALP IL") == (
        'component in ("ALP IL - Administration", "ALP IL - Operation", "ALP IL - Reservation")'
    )
    assert component_clause("ALP IL", exclude=True).startswith('component not in ("ALP IL - Administration"')
