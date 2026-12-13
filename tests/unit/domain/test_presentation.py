import pytest

from domain.presentation import (
    format_four_decimals,
    format_grouped_ratio,
    format_grouped_whole,
    format_one_decimal,
    format_optional,
    format_percent,
    format_price,
    format_ratio,
    format_six_decimals,
    format_whole,
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0.0, "0.00000000"),
        (1.5, "1.50000000"),
        (-2.25, "-2.25000000"),
        (65120.3835350434, "65120.38353504"),
    ],
)
def test_format_price_eight_decimals(value, expected):
    assert format_price(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [(0.0, "0.00"), (1.85, "1.85"), (-0.42, "-0.42")],
)
def test_format_ratio_two_decimals(value, expected):
    assert format_ratio(value) == expected


def test_format_one_decimal():
    assert format_one_decimal(0.0) == "0.0"
    assert format_one_decimal(65.0) == "65.0"
    assert format_one_decimal(-1.25) == "-1.2"


def test_format_four_decimals():
    assert format_four_decimals(0.0) == "0.0000"
    assert format_four_decimals(0.15) == "0.1500"
    assert format_four_decimals(-0.15) == "-0.1500"


def test_format_six_decimals():
    assert format_six_decimals(0.0) == "0.000000"
    assert format_six_decimals(0.000123) == "0.000123"
    assert format_six_decimals(-0.000123) == "-0.000123"


def test_format_whole():
    assert format_whole(0.0) == "0"
    assert format_whole(3.6) == "4"
    assert format_whole(-2.4) == "-2"


def test_format_grouped_whole():
    assert format_grouped_whole(0.0) == "0"
    assert format_grouped_whole(1234567.0) == "1,234,567"
    assert format_grouped_whole(-1234.0) == "-1,234"


def test_format_grouped_ratio():
    assert format_grouped_ratio(0.0) == "0.00"
    assert format_grouped_ratio(1234.5) == "1,234.50"
    assert format_grouped_ratio(-1234.5) == "-1,234.50"


def test_format_percent_unsigned():
    assert format_percent(0.0) == "0.00%"
    assert format_percent(10.5) == "10.50%"
    assert format_percent(-7.5) == "-7.50%"


def test_format_percent_signed():
    assert format_percent(0.0, signed=True) == "+0.00%"
    assert format_percent(7.69, True) == "+7.69%"
    assert format_percent(-4.62, signed=True) == "-4.62%"


def test_format_optional_missing():
    assert format_optional(None, format_ratio) == "n/a"
    assert format_optional(None, format_price, missing="N/A") == "N/A"


def test_format_optional_present():
    assert format_optional(0.0, format_ratio) == "0.00"
    assert format_optional(1.85, format_ratio) == "1.85"
    assert format_optional(-1.0, format_price) == "-1.00000000"
    assert format_optional(10.5, lambda value: format_percent(value)) == "10.50%"
