from application.performance_report import PerformanceReport
from domain.presentation import format_optional, format_percent, format_ratio


def build_weekly_report_text(report: PerformanceReport, enabled: bool) -> str | None:
    if not enabled:
        return None
    win_rate = format_optional(report.win_rate, lambda value: format_percent(value * 100))
    return (
        f"Weekly report: {report.status}\n"
        f"Trades: {report.total_resolved} | "
        f"Win rate: {win_rate} | "
        f"Profit factor: {format_optional(report.profit_factor, format_ratio)}\n"
        f"Return: {format_percent(report.total_return * 100)} | "
        f"MDD: {format_percent(-report.max_drawdown.depth * 100)}\n"
        f"Sharpe: {format_optional(report.sharpe, format_ratio)} | "
        f"Sortino: {format_optional(report.sortino, format_ratio)}"
    )
