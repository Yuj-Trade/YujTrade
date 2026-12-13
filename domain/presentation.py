from collections.abc import Callable


def format_price(value: float) -> str:
    return f"{value:.8f}"


def format_ratio(value: float) -> str:
    return f"{value:.2f}"


def format_one_decimal(value: float) -> str:
    return f"{value:.1f}"


def format_four_decimals(value: float) -> str:
    return f"{value:.4f}"


def format_six_decimals(value: float) -> str:
    return f"{value:.6f}"


def format_whole(value: float) -> str:
    return f"{value:.0f}"


def format_grouped_whole(value: float) -> str:
    return f"{value:,.0f}"


def format_grouped_ratio(value: float) -> str:
    return f"{value:,.2f}"


def format_percent(value: float, signed: bool = False) -> str:
    if signed:
        return f"{value:+.2f}%"
    return f"{value:.2f}%"


def format_optional(
    value: float | None,
    formatter: Callable[[float], str],
    missing: str = "n/a",
) -> str:
    if value is None:
        return missing
    return formatter(value)
