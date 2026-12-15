from app.bot_i18n import BOT_STRINGS, t


def test_bot_strings_have_identical_en_and_fa_key_sets():
    assert set(BOT_STRINGS) == {"en", "fa"}
    assert set(BOT_STRINGS["en"]) == set(BOT_STRINGS["fa"])


def test_t_formats_in_requested_language():
    assert t("en", "no_models") == "No models registered."
    assert t("fa", "no_models") == BOT_STRINGS["fa"]["no_models"]
    rendered = t(
        "en",
        "outcome_line",
        timestamp="2026-01-01",
        symbol="BTC/USDT",
        timeframe="1d",
        side="BUY",
        kind="target",
        move="+1.00%",
    )
    assert rendered == BOT_STRINGS["en"]["outcome_line"].format(
        timestamp="2026-01-01",
        symbol="BTC/USDT",
        timeframe="1d",
        side="BUY",
        kind="target",
        move="+1.00%",
    )


def test_t_falls_back_to_english_for_unknown_language():
    assert t("de", "no_models") == BOT_STRINGS["en"]["no_models"]


def test_t_returns_key_for_missing_key():
    assert t("en", "no_such_key") == "no_such_key"
    assert t("fa", "no_such_key") == "no_such_key"
