BOT_STRINGS = {
    "en": {
        "unavailable": "Service unavailable.",
        "no_models": "No models registered.",
        "models_line": (
            "{symbol} {timeframe} {model_type}: {version} ({versions} versions, {verification})"
        ),
        "no_outcomes": "No outcomes recorded.",
        "outcome_line": "{timestamp} {symbol} {timeframe} {side} {kind} {move}",
        "usage_outcomes": "Usage: /outcomes [1-20]",
        "no_trials": "No trials recorded.",
        "validation_line": "Study {study}: {trials} trials, best {best}",
        "validation_stats_line": "DSR {dsr}, PBO {pbo}",
        "no_events": "No events recorded.",
        "events_line": "{severity} {symbol} {event_type} {direction}",
        "veto_header": "Veto map:",
        "veto_line": "{symbol}: {reason}",
        "events_disabled": "Event feed disabled (llm_enabled is false).",
        "usage_events": "Usage: /events [severity]",
        "invalid_severity": "Invalid severity: use an integer from 1 to 5.",
    },
    "fa": {
        "unavailable": "سرویس در دسترس نیست.",
        "no_models": "مدلی ثبت نشده است.",
        "models_line": (
            "{symbol} {timeframe} {model_type}: {version} ({versions} نسخه، {verification})"
        ),
        "no_outcomes": "نتیجه‌ای ثبت نشده است.",
        "outcome_line": "{timestamp} {symbol} {timeframe} {side} {kind} {move}",
        "usage_outcomes": "راهنما: /outcomes [1-20]",
        "no_trials": "آزمونه‌ای ثبت نشده است.",
        "validation_line": "مطالعه {study}: {trials} آزمون، بهترین {best}",
        "validation_stats_line": "DSR {dsr}، PBO {pbo}",
        "no_events": "رویدادی ثبت نشده است.",
        "events_line": "{severity} {symbol} {event_type} {direction}",
        "veto_header": "نقشه وتو:",
        "veto_line": "{symbol}: {reason}",
        "events_disabled": "خوراک رویداد غیرفعال است (llm_enabled برابر false است).",
        "usage_events": "راهنما: /events [severity]",
        "invalid_severity": "شدت نامعتبر: یک عدد صحیح از ۱ تا ۵ وارد کنید.",
    },
}


def t(lang, key, **kwargs):
    catalog = BOT_STRINGS.get(lang) or BOT_STRINGS["en"]
    template = catalog.get(key, key)
    return template.format(**kwargs)
