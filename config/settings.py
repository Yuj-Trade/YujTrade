import json
from pathlib import Path
from typing import Any

from decouple import config as decouple_config

from common.constants import (
    SYMBOLS,
    TIME_FRAMES,
    AnalysisComponent,
)
from config.logger import logger
from utils.security import KeyEncryptor, build_secrets_encryptor, get_password_from_key_manager


class SecretsManager:
    ENCRYPTION_PASSWORD = get_password_from_key_manager()

    _encryptor = None
    ENCRYPTOR_SALT_REFUSED = False
    if ENCRYPTION_PASSWORD:
        _encryptor, ENCRYPTOR_SALT_REFUSED = build_secrets_encryptor(ENCRYPTION_PASSWORD)

    @staticmethod
    def get_secret(key: str, cast: type = str, default: Any = None) -> Any | None:
        encrypted_key = f"ENCRYPTED_{key}"
        value = decouple_config(encrypted_key, default=None)
        if value and SecretsManager._encryptor:
            decrypted = SecretsManager._encryptor.decrypt(value)
            if not decrypted:
                logger.error(f"Failed to decrypt {key}. Please re-encrypt your keys.")
                return default
            try:
                return cast(decrypted)
            except (ValueError, TypeError):
                logger.error(f"Failed to cast decrypted key {key} to {cast}.")
                return default

        return decouple_config(key, default=default, cast=cast)

    @staticmethod
    def active_encryptor() -> KeyEncryptor | None:
        return SecretsManager._encryptor

    @staticmethod
    def get_exchange_secret(name: str) -> str | None:
        encryptor = SecretsManager._encryptor
        if encryptor is None:
            return None
        value = decouple_config(f"ENCRYPTED_{name}", default="")
        if not value:
            return None
        decrypted = encryptor.decrypt(value)
        if not decrypted:
            logger.error(f"Failed to decrypt exchange secret {name}.")
            return None
        return decrypted

    TELEGRAM_BOT_TOKEN = get_secret("TELEGRAM_BOT_TOKEN", default="")
    ADMIN_CHAT_ID = get_secret("ADMIN_CHAT_ID", default="")
    CRYPTOPANIC_KEY = get_secret("CRYPTOPANIC_KEY", default="")
    ALPHA_VANTAGE_KEY = get_secret("ALPHA_VANTAGE_KEY", default="")
    COINGECKO_KEY = get_secret("COINGECKO_KEY", default="")
    COINDESK_API_KEY = get_secret("COINDESK_API_KEY", default="")
    MESSARI_API_KEY = get_secret("MESSARI_API_KEY", default="")
    SENTRY_DSN = get_secret("SENTRY_DSN", default="")

    TF_CPP_MIN_LOG_LEVEL = decouple_config("TF_CPP_MIN_LOG_LEVEL", default="3")
    TF_ENABLE_ONEDNN_OPTS = decouple_config("TF_ENABLE_ONEDNN_OPTS", default="0")

    REDIS_URL = decouple_config("REDIS_URL", default="")
    REDIS_HOST = decouple_config("REDIS_HOST", default="")
    REDIS_PORT = decouple_config("REDIS_PORT", default=6379, cast=int)
    REDIS_USERNAME = decouple_config("REDIS_USERNAME", default="default")
    REDIS_SSL = decouple_config("REDIS_SSL", default=False, cast=bool)
    REDIS_MAX_CONNECTIONS = decouple_config("REDIS_MAX_CONNECTIONS", default=10, cast=int)
    REDIS_POOL_TIMEOUT = decouple_config("REDIS_POOL_TIMEOUT", default=10.0, cast=float)
    REDIS_PASSWORD = get_secret("REDIS_TOKEN", default="")
    if not REDIS_PASSWORD:
        logger.warning(
            "REDIS_TOKEN is not set. Caching will be disabled; "
            "no default secret is embedded (قاعده ۲۷)."
        )


class ConfigManager:
    DEFAULT_CONFIG = {
        "symbols": SYMBOLS,
        "timeframes": TIME_FRAMES,
        "signal_threshold": 10,
        "max_signals_per_timeframe": 1,
        "enable_scheduled_analysis": False,
        "schedule_hour": "*/1",
        "app_version": "6.0.5",
        "timeframe_based_weights": True,
        "model_data_limits": {
            "1h": 2000,
            "4h": 1500,
            "1d": 1000,
            "1w": 500,
            "1M": 300,
        },
        "model_prediction_limit": 300,
        "model_auto_train_on_predict": False,
        "drift_alpha": 0.05,
        "drift_min_window": 100,
        "drift_live_window": 300,
        "drift_live_windows": {
            "1h": 600,
            "4h": 400,
            "1d": 250,
            "1w": 150,
            "1M": 100,
        },
        "promotion_max_directional_accuracy_drop": 0.10,
        "promotion_max_rmse_increase_ratio": 1.25,
        "prediction_trace_enabled": False,
        "prediction_trace_dir": "runs/feature_vectors",
        "ohlcv_store_enabled": True,
        "ohlcv_store_path": "runs/ohlcv.db",
        "ohlcv_store_max_rows_per_series": 5000,
        "ohlcv_store_max_staleness_candles": 2,
        "ohlcv_prewarm_enabled": False,
        "model_learning": {
            "enabled": False,
            "model_types": ["xgboost"],
            "min_interval_minutes": 360,
            "min_new_candles": 50,
            "max_concurrency": 1,
            "promote": True,
            "drift_gate": False,
            "max_interval_multiplier": 8,
            "live_window": 300,
            "training_source": "ohlcv",
            "alert_drift_cooldown_hours": 24,
        },
        "feature_store_enabled": False,
        "feature_store_path": "runs/feature_store.db",
        "feature_store_min_rows": 500,
        "metrics_enabled": False,
        "METRICS_PORT": 9108,
        "scheduler_db_path": "runs/scheduler.db",
        "signal_history_ttl_days": 30,
        "signal_history_max_entries": 5000,
        "performance_ledger_enabled": False,
        "paper_fee_rate": 0.001,
        "paper_slippage_rate": 0.0005,
        "paper_cost_model": {
            "version": "cost-model-v2",
            "maker_fee_rate": 0.001,
            "taker_fee_rate": 0.001,
            "entry_liquidity": "taker",
            "target_exit_liquidity": "maker",
            "stop_exit_liquidity": "taker",
            "expiry_exit_liquidity": "taker",
            "entry_slippage_rate": 0.0005,
            "market_exit_slippage_rate": 0.0005,
            "target_exit_slippage_rate": 0.0,
            "funding_rate_per_period": 0.0001,
            "funding_period_hours": 8,
            "max_volume_participation": 0.05,
        },
        "performance_rf_annual": 0,
        "coingecko_api_tier": "demo",
        "coindesk_news_enabled": False,
        "messari_enabled": False,
        "performance_periods_per_year": 365,
        "performance_min_trades_for_ratios": 30,
        "risk_per_trade_pct": 1.0,
        "max_portfolio_exposure_pct": 60.0,
        "max_single_position_pct": 10.0,
        "max_concurrent_positions": 6,
        "max_daily_loss_pct": 4.0,
        "max_weekly_loss_pct": 10.0,
        "max_drawdown_pct": 20.0,
        "max_leverage": 3.0,
        "min_risk_reward": 2.0,
        "volatility_target_pct": 2.0,
        "kelly_fraction": 0.5,
        "loss_streak_threshold": 3,
        "loss_streak_size_multiplier": 0.5,
        "weekly_loss_reduction_ratio": 0.5,
        "ui_language": "en",
        "stop_mode": "atr",
        "stop_percent": 2.0,
        "target_percent": 4.0,
        "quiet_hours_enabled": False,
        "quiet_hours_start": 23,
        "quiet_hours_end": 7,
        "quiet_hours_timezone": "UTC",
        "daily_digest_hour": -1,
        "notifications_muted_until": "",
        "llm_enabled": False,
        "llm_model": "claude-opus-5-5",
        "llm_prompt_version": "v1",
        "llm_timeout_seconds": 60,
        "llm_max_calls_per_hour": 20,
        "llm_daily_token_budget": 500000,
        "event_extraction_enabled": False,
        "event_extraction_interval_minutes": 60,
        "event_extraction_currencies": ["BTC", "ETH"],
        "event_veto_mode": "off",
        "event_veto_severity_min": 4,
        "event_veto_hours": 24,
        "event_veto_types": "hack,exploit,delisting,regulatory_ban",
        "source_health_alerts_enabled": False,
        "source_health_alert_min_interval_minutes": 30,
        "weekly_report_enabled": False,
        "weekly_report_state_path": "runs/weekly_report_sent.json",
        "regime_mode": "heuristic",
        "regime_states": 3,
        "regime_em_iterations": 100,
        "regime_unknown_percentile": 1.0,
        "regime_unknown_size_multiplier": 0.5,
        "regime_min_samples_per_state": 50,
        "regime_multiplier_min": 0.5,
        "regime_multiplier_max": 1.5,
        "regime_filter_window": 200,
        "artifact_refresh_seconds": 300,
        "execution_model_version": "v2",
        "orderbook_recorder_enabled": False,
        "orderbook_snapshot_interval_seconds": 300,
        "orderbook_depth_levels": 20,
        "orderbook_retention_days": 14,
        "impact_coefficient_k": 1.0,
        "funding_accrual_enabled": True,
        "validation_scheme": "walk_forward",
        "cpcv_groups": 6,
        "cpcv_test_groups": 2,
        "cpcv_embargo_pct": 0.01,
        "pbo_splits": 8,
        "dsr_min_confidence": 0.95,
        "validation_gate_mode": "off",
        "validation_gate_max_pbo": 0.5,
        "validation_gate_min_dsr": 0.95,
        "trial_registry_path": "runs/trial_registry.db",
        "meta_label_mode": "off",
        "meta_label_threshold": 0.55,
        "meta_label_min_samples": 300,
        "portfolio_risk_mode": "off",
        "portfolio_corr_lookback_days": 180,
        "portfolio_corr_min_overlap_days": 60,
        "portfolio_cluster_corr_threshold": 0.7,
        "max_cluster_exposure_pct": 25.0,
        "max_daily_portfolio_vol_pct": 2.5,
        "max_portfolio_cvar95_pct": 4.0,
        "min_effective_bets": 2.0,
        "correlation_penalty_weight": 0.5,
        "risk_budget_bonus_weight": 0.1,
        "min_portfolio_scale": 0.25,
        "stop_atr_multiplier_base": 1.2,
        "stop_atr_multiplier_high_adx": 1.5,
        "stop_adx_threshold": 40.0,
        "target_min_rr_base": 1.8,
        "target_min_rr_high_adx": 2.0,
        "target_adx_threshold": 35.0,
        "stop_use_structure_levels": True,
        "target_use_structure_levels": True,
        "full_analyze_timeframes": ["1d", "1w", "1M"],
        "quick_analyze_timeframe": "1h",
        "min_confidence_by_timeframe": {"1h": 82, "4h": 78, "1d": 72, "1w": 68, "1M": 65},
        "min_volume_surge": 1.4,
        "min_trend_strength": "MODERATE",
        "require_higher_tf_confirmation": True,
        "max_signals_per_run": 3,
        "signal_min_risk_reward_ratio": 2.8,
        "initial_cash": 10000.0,
        "outcome_notifications_mode": "off",
        "outcome_notifications_since": "",
        "outcome_notification_kinds": ["target", "stop", "expired"],
        "outcome_notification_timeframes": [],
        "outcome_watch_interval_minutes": 15,
        "outcome_notification_max_attempts": 3,
        "outcome_claim_ttl_seconds": 300,
        "outcome_watch_concurrency": 4,
        "execution_dry_run": True,
        "paper_execution_enabled": True,
        "exchange_enabled": [],
        "exchange_access_profile": "general",
        "exchange_sandbox": True,
        "exchange_shadow_mode": True,
        "exchange_live_enabled": False,
        "exchange_live_review_id": "",
        "exchange_attested_keys": [],
        "exchange_symbol_allowlist": [],
        "exchange_max_order_notional_usdt": 50.0,
        "exchange_max_daily_notional_usdt": 200.0,
        "exchange_max_price_deviation_pct": 2.0,
        "exchange_max_spread_pct": 0.5,
        "exchange_ledger_path": "runs/live_ledger.db",
        "exchange_reconcile_interval_seconds": 60,
        "exchange_unknown_after_seconds": 120,
        "exchange_request_timeout_ms": 15000,
        "exchange_permission_cache_seconds": 600,
    }

    DEFAULT_WEIGHTS_CONFIG = {
        "rate_limits": {
            "default": {"max_requests": 60, "time_window": 60, "scope": "endpoint"},
            "binance": {"max_requests": 1200, "time_window": 60, "scope": "endpoint"},
            "coingecko": {"max_requests": 8, "time_window": 60, "scope": "endpoint"},
            "coindesk": {"max_requests": 20, "time_window": 60, "scope": "endpoint"},
            "alphavantage": {"max_requests": 5, "time_window": 60, "scope": "provider"},
            "cryptopanic": {"max_requests": 20, "time_window": 60, "scope": "endpoint"},
            "defillama": {"max_requests": 30, "time_window": 60, "scope": "endpoint"},
            "messari": {"max_requests": 20, "time_window": 60, "scope": "endpoint"},
            "alternativeme": {"max_requests": 20, "time_window": 60, "scope": "endpoint"},
        },
        "cache_config": {
            "default_ttl": 3600,
            "ohlcv": {"1h": 300, "4h": 900, "1d": 1800, "1w": 3600, "1M": 7200},
            "derivatives": 300,
            "macro": 86400,
            "indices": 600,
            "news": 600,
            "fundamental": 43200,
            "trending": 3600,
            "generic": 86400,
            "asset_profile": 604800,
            "fear_greed": 3600,
            "defillama": 3600,
            "onchain": 3600,
            "sentiment": 1800,
        },
    }

    def __init__(
        self,
        config_path: str = "config.json",
        weights_path: str = "indicator_weights.json",
    ):
        self.config_path = Path(config_path)
        self.weights_path = Path(weights_path)
        self.config = self._load_config()
        self.weights_config = self._load_weights_config()

    def _load_json_file(self, path: Path, default: dict = None) -> dict:
        if path.exists():
            try:
                with open(path, encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                logger.warning(f"Error loading {path}: {e}. Using defaults.")
        return default or {}

    def _load_config(self) -> dict[str, Any]:
        loaded_config = self._load_json_file(self.config_path)
        return {**self.DEFAULT_CONFIG, **loaded_config}

    def _load_weights_config(self) -> dict[str, Any]:
        loaded_weights = self._load_json_file(self.weights_path)
        if "cache_config" in loaded_weights:
            for key, value in self.DEFAULT_WEIGHTS_CONFIG["cache_config"].items():
                if key not in loaded_weights["cache_config"]:
                    loaded_weights["cache_config"][key] = value
        else:
            loaded_weights["cache_config"] = self.DEFAULT_WEIGHTS_CONFIG["cache_config"]
        return loaded_weights

    def save_config(self):
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.config, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(f"Error saving config: {e}")

    def get(self, key: str, default=None):
        return self.config.get(key, default)

    def set(self, key: str, value):
        self.config[key] = value
        self.save_config()

    def get_component_weights(self, timeframe: str) -> dict[str, float]:
        if self.get("timeframe_based_weights", True):
            timeframe_weights = self.weights_config.get("timeframe_based_settings", {}).get(
                timeframe, {}
            )
            if "component_weights" in timeframe_weights:
                return timeframe_weights["component_weights"]

        return self.weights_config.get("default_settings", {}).get(
            "component_weights",
            {
                AnalysisComponent.TECHNICAL_ANALYSIS.value: 40,
                AnalysisComponent.MARKET_CONTEXT.value: 25,
                AnalysisComponent.EXTERNAL_DATA.value: 15,
                AnalysisComponent.ML_MODELS.value: 20,
            },
        )

    def get_indicator_weights(self, timeframe: str) -> dict[str, float]:
        if self.get("timeframe_based_weights", True):
            timeframe_weights = self.weights_config.get("timeframe_based_settings", {}).get(
                timeframe, {}
            )
            if "indicator_weights" in timeframe_weights:
                return timeframe_weights["indicator_weights"]

        return self.weights_config.get("default_settings", {}).get("indicator_weights", {})

    def get_cache_config(self) -> dict[str, Any]:
        return self.weights_config.get("cache_config", self.DEFAULT_WEIGHTS_CONFIG["cache_config"])

    def get_rate_limits(self) -> dict[str, dict[str, Any]]:
        return self.weights_config.get("rate_limits", self.DEFAULT_WEIGHTS_CONFIG["rate_limits"])

    def get_cache_ttl(self, category: str, sub_category: str | None = None) -> int:
        cache_config = self.get_cache_config()
        category_config = cache_config.get(category)

        if isinstance(category_config, dict) and sub_category:
            return category_config.get(sub_category, cache_config.get("default_ttl", 3600))
        elif isinstance(category_config, int):
            return category_config
        else:
            return cache_config.get("default_ttl", 3600)
