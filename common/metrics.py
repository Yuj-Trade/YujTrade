try:
    from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

    _signals_total = Counter(
        "yujtrade_signals_total", "Signals generated", ["symbol", "timeframe", "side"]
    )
    _orders_total = Counter(
        "yujtrade_orders_total", "Orders executed", ["symbol", "mode", "status"]
    )
    _candidates_total = Counter(
        "yujtrade_candidates_total",
        "Candidate signals produced by the generator",
        ["symbol", "timeframe"],
    )
    _gate_rejections_total = Counter(
        "yujtrade_gate_rejections_total", "Signals rejected by a pipeline gate", ["gate"]
    )
    _resolutions_total = Counter(
        "yujtrade_resolutions_total", "Expired signal resolutions", ["outcome"]
    )
    _artifact_mismatches_total = Counter(
        "yujtrade_artifact_mismatches_total", "Artifact integrity mismatches on load"
    )
    _outcome_events_total = Counter(
        "yujtrade_outcome_events_total", "Signal outcome events detected", ["kind"]
    )
    _outcome_notifications_total = Counter(
        "yujtrade_outcome_notifications_total", "Outcome notification results", ["state"]
    )
    _exchange_unknown_total = Counter(
        "yujtrade_exchange_unknown_total", "Exchange orders left in unknown state", ["exchange"]
    )
    _portfolio_decisions_total = Counter(
        "yujtrade_portfolio_decisions_total", "Portfolio risk sizing decisions", ["decision"]
    )
    _portfolio_view_builds_total = Counter(
        "yujtrade_portfolio_view_builds_total", "Portfolio risk view builds", ["status"]
    )
    _equity = Gauge("yujtrade_equity", "Portfolio equity")
    _exposure = Gauge("yujtrade_exposure_pct", "Portfolio exposure pct")
    _signal_latency = Histogram("yujtrade_signal_latency_seconds", "Signal pipeline latency")
    _PROM = True
except Exception:
    _PROM = False

_PORTFOLIO_METRICS_ENABLED = False


def start_metrics_server(enabled: bool = False, port: int = 9108) -> bool:
    global _PORTFOLIO_METRICS_ENABLED
    _PORTFOLIO_METRICS_ENABLED = bool(enabled and _PROM)
    if not enabled or not _PROM:
        return False
    from prometheus_client import start_http_server

    start_http_server(int(port), addr="127.0.0.1")
    return True


def init_sentry(dsn: str = "") -> bool:
    if not dsn:
        return False
    import sentry_sdk

    sentry_sdk.init(dsn=dsn)
    return True


def record_signal(symbol: str, timeframe: str, side: str):
    if _PROM:
        _signals_total.labels(symbol, timeframe, side).inc()


def record_candidate(symbol: str, timeframe: str):
    if _PROM:
        _candidates_total.labels(symbol, timeframe).inc()


def record_gate_rejection(gate: str):
    if _PROM:
        _gate_rejections_total.labels(gate).inc()


def record_resolution(outcome: bool):
    if _PROM:
        _resolutions_total.labels("success" if outcome else "failure").inc()


def record_artifact_mismatch():
    if _PROM:
        _artifact_mismatches_total.inc()


def record_outcome_event(kind: str):
    if _PROM:
        _outcome_events_total.labels(kind).inc()


def record_outcome_notification(state: str):
    if _PROM:
        _outcome_notifications_total.labels(state).inc()


def record_order(symbol: str, mode: str, status: str):
    if _PROM:
        _orders_total.labels(symbol, mode, status).inc()


def record_exchange_order(exchange_id: str, mode: str, status: str):
    if _PROM:
        _orders_total.labels(exchange_id, mode, status).inc()


def record_exchange_unknown(exchange_id: str):
    if _PROM:
        _exchange_unknown_total.labels(exchange_id).inc()


def record_portfolio_decision(decision: str):
    if _PROM and _PORTFOLIO_METRICS_ENABLED:
        _portfolio_decisions_total.labels(decision).inc()


def record_portfolio_view_build(status: str):
    if _PROM and _PORTFOLIO_METRICS_ENABLED:
        _portfolio_view_builds_total.labels(status).inc()


def set_equity(value: float):
    if _PROM:
        _equity.set(float(value))


def set_exposure(value: float):
    if _PROM:
        _exposure.set(float(value))


def observe_latency(seconds: float):
    if _PROM:
        _signal_latency.observe(float(seconds))


def metrics_payload():
    if _PROM:
        return generate_latest(), CONTENT_TYPE_LATEST
    return b"yujtrade_metrics_disabled", "text/plain"
