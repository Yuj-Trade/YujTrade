from typing import Any

STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "profile_root": "Profile",
        "breadcrumb": "Profile › {path}",
        "menu_title": "Profile menu. Pick a section.",
        "choose_setting": "Choose a setting.",
        "not_personalizable": "That setting is not personalizable.",
        "unknown_setting": "Unknown setting.",
        "no_help": "No help for this setting.",
        "cancelled": "Cancelled.",
        "expired": "Expired.",
        "input_expired": "Input expired. Open the profile menu and try again.",
        "already_at_limit": "Already at the limit.",
        "keep_one": "Keep at least one option.",
        "not_steppable": "Not steppable.",
        "not_list": "Not a list setting.",
        "not_map": "Not a map setting.",
        "stop_percent_preview": "Stop ≈ {stop}%, target ≈ {target}% (fixed percent)",
        "stop_atr_preview": "Stop ≈ {stop}%",
        "stop_unavailable": "Stop ≈ not available",
        "ratio_known": "Target to stop ratio ≈ {ratio}",
        "ratio_unknown": "Target to stop ratio ≈ not available",
        "invalid_value": "Invalid value.",
        "saved": "Saved.",
        "saved_applied": "Saved (applied).",
        "saved_restart": "Saved (applies after restart).",
        "saved_value": "{label} = {display} ({note})",
        "reset_all_question": "Reset every profile value to its default?",
        "reset_all_confirm": "Reset everything to defaults",
        "defaults_restored": "Defaults restored.",
        "defaults_restored_restart": "Defaults restored. Some values apply after restart.",
        "reset_section_question": "Reset every value in this section?",
        "section_restored": "Section restored.",
        "section_restored_restart": "Section restored. Some values apply after restart.",
        "keys_managed": "Keys are managed per venue.",
        "no_changes": "No changes recorded yet.",
        "undo_question": "Undo the last change?",
        "undone": "Undone ({note}).",
        "too_long": "Too long to export in one message.",
        "backup_intro": "Profile backup. Send it back with Profile > Backup > Import.",
        "import_ask": "Send the backup JSON.",
        "import_ask_timed": (
            "Send the backup JSON within {seconds} seconds. "
            "Secrets and operator keys are never imported."
        ),
        "expires_in": "Expires in {seconds} seconds.",
        "import_too_long": "Backup is too long.",
        "import_bad_json": "Backup is not valid JSON.",
        "import_not_object": "Backup is not an object.",
        "import_result": "Imported {count}. Skipped {skipped}: {reasons}.",
        "import_errors": " Errors: {errors}.",
        "import_none": "none",
        "skip_runtime": "{key} is runtime state",
        "skip_unknown": "{key} is unknown",
        "skip_operator": "{key} is operator-only",
        "skip_confirm": "needs confirmation: {keys}",
        "ask_value": "Send the new value.",
        "ask_key": "Send the key now.",
        "ask_value_for": "Send the new value for {label} within {seconds} seconds.",
        "secret_prompt": "Send the {field} now. The message is deleted after it is stored.",
        "credential_warning": (
            "That looks like an API key and was not stored, because no key was "
            "requested. The message was deleted. Use Profile > Exchange keys "
            "to store a key."
        ),
        "no_encryption": (
            "No encryption password is available; the key cannot be stored."
        ),
        "reason_no_encryption_host": (
            "encryption is not configured on the host; ask the operator"
        ),
        "reason_store_failed": (
            "the key store could not be updated; check the host logs"
        ),
        "reason_unexpected": "unexpected error; check the host logs",
        "delete_failed": "Delete the message manually. The key stays saved.",
        "not_saved": "{label}: not saved. {reason}.",
        "secret_status": "{label} status: {state}",
        "attestation_note": (
            "Attestation for {id} was reset. "
            "Live stays blocked until the operator attests it again."
        ),
        "venues_page": (
            "Exchange keys. Access profile: {profile}. Hidden by profile: {count}."
        ),
        "venue_page": "{name}. Pick the environment.",
        "unknown_venue": "Unknown venue.",
        "unknown_env": "Unknown venue or environment.",
        "unknown_field": "Unknown key field.",
        "no_sandbox": "This venue has no sandbox account.",
        "env_screen": "{name} {environment} keys.",
        "field_screen": "{name} {environment} {field}\nStatus: {status}\n{safety}",
        "live_safety": (
            "Storing live keys does not enable live trading. The operator controls "
            "live trading. Create keys with trading permission only and never enable "
            "withdrawal."
        ),
        "sandbox_safety": "Sandbox keys are used only for sandbox testing.",
        "delete_key_question": "Delete {field} for {exchange_id} {environment}?",
        "key_deleted": "Key deleted.",
        "keys_saved": "Keys saved: {fields}",
        "keys_missing": "Keys missing: {fields}",
        "keys_none": "none",
        "service_keys_title": "Service keys. All are optional.",
        "unknown_service_key": "Unknown service key.",
        "service_status": "{name}\nStatus: {status} (optional)",
        "delete_provider_question": "Delete {name} from the profile store?",
        "verify_ok": "Verified",
        "verify_failed": (
            "Not verified. Check the key permissions and the access profile."
        ),
        "verify_timeout": "Verification timed out.",
        "verify_unavailable": "Verification is not available right now.",
        "verify_no_endpoint": "Automatic check is not available for this venue.",
        "dash_risk_preset": "Risk preset: {value}",
        "dash_strictness": "Strictness preset: {value}",
        "dash_quiet_on": "Quiet hours: on, {start}:00 to {end}:00 ({zone})",
        "dash_quiet_off": "Quiet hours: off",
        "mute_not": "Muted until: not muted",
        "mute_until": "Muted until: {value}",
        "dash_digest": "Digest hour: {value}",
        "dash_digest_off": "Digest hour: off",
        "dash_scheduled": "Scheduled analysis: {state}",
        "dash_warning": (
            "Warning: the digest is on but the scheduled analysis loop is off."
        ),
        "dash_venues": "Venues with complete live keys: {complete} of {total}",
        "dash_attested": "Attested venues: {names}",
        "dash_attested_none": "Attested venues: none",
        "dash_service_keys": "Service keys set: {set} of {total}",
        "dash_pending_restart": "Applies after restart: {labels}",
        "dash_last_change": "Last change: {value}",
        "value_current": "Current: {value} ({state})",
        "default_state": "default",
        "changed_state": "changed",
        "all_values": "all",
        "allowed": "Allowed: {values}",
        "allowed_bool": "Allowed: on, off",
        "allowed_list": "Allowed: {values}, comma separated",
        "allowed_map": "Allowed keys: {values}. Send {{timeframe: number}}",
        "range_text": "Range {min} to {max}",
        "minimum_text": "Minimum {min}",
        "maximum_text": "Maximum {max}",
        "send_new_value": "Send the new value",
        "check_before_saving": "Check before saving.",
        "reason_bullet": "• {reason}",
        "above_safe_limit": "{label} above the safe limit",
        "preset_line": "Preset: {name}",
        "strictness_line": "Strictness: {name}",
        "note_applied": "applied",
        "note_restart": "applies after restart",
        "error_unknown_setting": "Unknown profile setting.",
        "error_not_runtime": "That setting is not runtime state.",
        "error_unknown_group": "Unknown preset group.",
        "error_unknown_preset": "Unknown preset.",
        "error_nothing_to_undo": "Nothing to undo.",
        "error_operator_only": (
            "That setting is operator-only and cannot be changed here."
        ),
        "error_expected_bool": "{label}: expected a boolean value",
        "error_expected_number": "{label}: expected a number",
        "error_expected_whole_number": "{label}: expected a whole number",
        "error_expected_range": "{label}: expected {range}",
        "error_choose_one": "{label}: choose one of {allowed}",
        "error_expected_text": "{label}: expected text",
        "error_schedule_hour": "{label}: use a positive number or */N",
        "error_timezone_unknown": "Time zone: unknown name",
        "error_choose_from": "{label}: choose from {allowed}",
        "error_map_value": "{label}: send {{timeframe: number}} from {allowed}",
        "source_text": "text",
        "source_reset": "reset",
        "source_preset": "preset",
        "source_import": "import",
        "source_mute": "mute",
        "source_step": "step",
        "source_toggle": "toggle",
        "source_listall": "listall",
        "source_mapstep": "mapstep",
        "source_choice": "choice",
        "warn_single_above_portfolio": (
            "Max single position % is above max portfolio exposure %."
        ),
        "warn_signal_rr": (
            "Signal minimum risk reward is below the minimum risk reward."
        ),
        "warn_daily_above_weekly": (
            "Max daily loss % is above max weekly loss %."
        ),
        "warn_weekly_above_drawdown": (
            "Max weekly loss % is above max drawdown %."
        ),
        "warn_quiet_equal": "Quiet hours start and end are the same.",
        "warn_stop_target_rr": (
            "Profit target % gives a risk reward below the minimum risk reward."
        ),
        "env_live": "Live",
        "env_sandbox": "Sandbox",
        "button_back": "Back",
        "button_home": "Home",
        "button_cancel": "Cancel",
        "button_next": "Next",
        "button_skip": "Skip",
        "button_done": "Done",
        "button_save_anyway": "Save anyway",
        "button_on": "On",
        "button_off": "Off",
        "button_minus": "−",
        "button_plus": "+",
        "button_reset_default": "Reset to default",
        "button_help": "Help",
        "button_reset_section": "Reset this section",
        "button_send_exact": "Send exact value",
        "button_send_value": "Send the value",
        "button_send_custom": "Send custom",
        "button_send_all": "Send all values",
        "button_all_timeframes": "All timeframes",
        "button_send_key_now": "Send the key now",
        "button_delete_key": "Delete this key",
        "button_verify_keys": "Verify keys",
        "button_next_page": "Next page",
        "button_previous_page": "Previous page",
        "button_undo_last": "Undo last change",
        "button_exchange_keys": "Exchange keys",
        "button_mute_1": "Mute 1 hour",
        "button_mute_6": "Mute 6 hours",
        "button_mute_24": "Mute 24 hours",
        "button_unmute": "Unmute",
        "button_digest_off": "Digest off",
        "button_digest_at": "Digest {hour}:00",
        "button_quiet_on": "Quiet hours on",
        "button_quiet_off": "Quiet hours off",
        "button_language_en": "English",
        "button_language_fa": "فارسی",
        "preset_conservative": "Conservative",
        "preset_balanced": "Balanced",
        "preset_aggressive": "Aggressive",
        "preset_relaxed": "Relaxed",
        "preset_standard": "Standard",
        "preset_strict": "Strict",
        "state_set": "set",
        "state_missing": "missing",
        "state_on": "on",
        "state_off": "off",
        "menu_general": "General",
        "menu_exchange_keys": "Exchange keys",
        "menu_service_keys": "Service keys",
        "menu_risk": "Risk",
        "menu_stop_target": "Stop and target",
        "menu_analysis": "Analysis",
        "menu_notifications": "Notifications and schedule",
        "menu_paper": "Paper and costs",
        "menu_reporting": "Reporting",
        "menu_dashboard": "Dashboard",
        "menu_wizard": "Setup wizard",
        "menu_history": "History",
        "menu_backup": "Backup",
        "menu_reset_all": "Reset to defaults",
        "status_language": "Language: {value}",
        "status_ready": "ready",
        "status_changes": "{count} changes",
        "status_set": "{set} of {total} set",
        "wizard_step_1": "Step 1 of 7. Language.",
        "wizard_step_2": "Step 2 of 7. Risk preset.",
        "wizard_step_3": "Step 3 of 7. Signal strictness.",
        "wizard_step_4": "Step 4 of 7. Full analysis timeframes.",
        "wizard_step_5": "Step 5 of 7. Quiet hours and digest.",
        "wizard_step_6": "Step 6 of 7. Exchange keys are optional.",
        "wizard_step_7": "Step 7 of 7. Review.",
        "wizard_finished": "Setup finished.",
        "wizard_complete": "Setup complete.",
        "history_line": "{time} · {label}: {old} → {new} ({source})",
        "digest_text": (
            "Daily digest. Open positions: {open_positions}. "
            "Last 24 hours: targets {targets}, stops {stops}, expired {expired}."
        ),
    },
    "fa": {
        "profile_root": "پروفایل",
        "breadcrumb": "پروفایل › {path}",
        "menu_title": "منوی پروفایل. یک بخش را انتخاب کنید.",
        "choose_setting": "یک تنظیم را انتخاب کنید.",
        "not_personalizable": "این تنظیم اختصاصی نیست.",
        "unknown_setting": "تنظیم ناشناس.",
        "no_help": "برای این تنظیم راهنما نیست.",
        "cancelled": "لغو شد.",
        "expired": "زمان تمام شد.",
        "input_expired": "زمان وارد کردن تمام شد. منوی پروفایل را باز کنید و دوباره تلاش کنید.",
        "already_at_limit": "همین حالا روی حد است.",
        "keep_one": "حداقل یک گزینه را نگه دارید.",
        "not_steppable": "گام‌دار نیست.",
        "not_list": "تنظیم فهرستی نیست.",
        "not_map": "تنظیم نگاشتی نیست.",
        "stop_percent_preview": "حد ضرر ≈ {stop}٪، هدف ≈ {target}٪ (درصد ثابت)",
        "stop_atr_preview": "حد ضرر ≈ {stop}٪",
        "stop_unavailable": "حد ضرر ≈ در دسترس نیست",
        "ratio_known": "نسبت هدف به حد ضرر ≈ {ratio}",
        "ratio_unknown": "نسبت هدف به حد ضرر ≈ در دسترس نیست",
        "invalid_value": "مقدار نامعتبر.",
        "saved": "ذخیره شد.",
        "saved_applied": "ذخیره شد (اعمال شد).",
        "saved_restart": "ذخیره شد (پس از راه‌اندازی مجدد اعمال می‌شود).",
        "saved_value": "{label} = {display} ({note})",
        "reset_all_question": "همه مقادیر پروفایل به پیش‌فرض بازگردانده شوند؟",
        "reset_all_confirm": "بازگرداندن همه به پیش‌فرض",
        "defaults_restored": "پیش‌فرض‌ها بازگردانده شدند.",
        "defaults_restored_restart": (
            "پیش‌فرض‌ها بازگردانده شدند. برخی مقادیر پس از راه‌اندازی مجدد اعمال می‌شوند."
        ),
        "reset_section_question": "همه مقادیر این بخش بازگردانده شود؟",
        "section_restored": "بخش بازگردانده شد.",
        "section_restored_restart": (
            "بخش بازگردانده شد. برخی مقادیر پس از راه‌اندازی مجدد اعمال می‌شوند."
        ),
        "keys_managed": "کلیدها به تفکیک صرافی مدیریت می‌شوند.",
        "no_changes": "هنوز تغییری ثبت نشده است.",
        "undo_question": "آخرین تغییر برگردانده شود؟",
        "undone": "برگردانده شد ({note}).",
        "too_long": "برای ارسال در یک پیام طولانی است.",
        "backup_intro": "پشتیبان پروفایل. با پروفایل > پشتیبان > وارد کردن آن را برگردانید.",
        "import_ask": "JSON پشتیبان را ارسال کنید.",
        "import_ask_timed": (
            "JSON پشتیبان را ظرف {seconds} ثانیه ارسال کنید. "
            "رمزها و کلیدهای اپراتور هرگز وارد نمی‌شوند."
        ),
        "expires_in": "تا {seconds} ثانیه دیگر اعتبار دارد.",
        "import_too_long": "پشتیبان طولانی است.",
        "import_bad_json": "پشتیبان JSON معتبر نیست.",
        "import_not_object": "پشتیبان یک object نیست.",
        "import_result": "{count} مورد وارد شد. {skipped} مورد رد شد: {reasons}.",
        "import_errors": " خطاها: {errors}.",
        "import_none": "هیچ",
        "skip_runtime": "{key} حالت زمان اجرا است",
        "skip_unknown": "{key} ناشناس است",
        "skip_operator": "{key} فقط اپراتوری است",
        "skip_confirm": "نیازمند تأیید: {keys}",
        "ask_value": "مقدار جدید را ارسال کنید.",
        "ask_key": "همین حالا کلید را ارسال کنید.",
        "ask_value_for": "مقدار جدید {label} را ظرف {seconds} ثانیه ارسال کنید.",
        "secret_prompt": "همین حالا {field} را ارسال کنید. پیام پس از ذخیره حذف می‌شود.",
        "credential_warning": (
            "این پیام شبیه کلید ای‌پی‌آی است و ذخیره نشد، چون کلیدی درخواست نشده بود. "
            "پیام حذف شد. برای ذخیره کلید از پروفایل > کلیدهای صرافی استفاده کنید."
        ),
        "no_encryption": "رمزگذاری در دسترس نیست؛ کلید ذخیره نمی‌شود.",
        "reason_no_encryption_host": (
            "رمزگذاری روی میزبان تنظیم نشده است؛ از اپراتور بپرسید"
        ),
        "reason_store_failed": (
            "مخزن کلید به‌روزرسانی نشد؛ لاگ میزبان را بررسی کنید"
        ),
        "reason_unexpected": "خطای غیرمنتظره؛ لاگ میزبان را بررسی کنید",
        "delete_failed": "پیام را دستی حذف کنید. کلید ذخیره باقی می‌ماند.",
        "not_saved": "{label}: ذخیره نشد. {reason}.",
        "secret_status": "{label} وضعیت: {state}",
        "attestation_note": (
            "تأیید {id} بازنشانی شد. "
            "معامله زنده تا تأیید دوباره اپراتور مسدود می‌ماند."
        ),
        "venues_page": (
            "کلیدهای صرافی. سطح دسترسی: {profile}. پنهان‌شده به دلیل سطح دسترسی: {count}."
        ),
        "venue_page": "{name}. محیط را انتخاب کنید.",
        "unknown_venue": "صرافی ناشناس.",
        "unknown_env": "صرافی یا محیط ناشناس.",
        "unknown_field": "فیلد کلید ناشناس.",
        "no_sandbox": "این صرافی حساب سندباکس ندارد.",
        "env_screen": "کلیدهای {name} {environment}.",
        "field_screen": "{name} {environment} {field}\nوضعیت: {status}\n{safety}",
        "live_safety": (
            "ذخیره کلید زنده، معامله زنده را فعال نمی‌کند. اپراتور معامله زنده را کنترل می‌کند. "
            "کلید را فقط با مجوز معامله بسازید و هرگز برداشت را فعال نکنید."
        ),
        "sandbox_safety": "کلیدهای سندباکس فقط برای آزمایش سندباکس استفاده می‌شوند.",
        "delete_key_question": "{field} برای {exchange_id} {environment} حذف شود؟",
        "key_deleted": "کلید حذف شد.",
        "keys_saved": "کلیدهای ذخیره‌شده: {fields}",
        "keys_missing": "کلیدهای ناقص: {fields}",
        "keys_none": "هیچ",
        "service_keys_title": "کلیدهای سرویس. همه اختیاری هستند.",
        "unknown_service_key": "کلید سرویس ناشناس.",
        "service_status": "{name}\nوضعیت: {status} (اختیاری)",
        "delete_provider_question": "{name} از مخزن پروفایل حذف شود؟",
        "verify_ok": "تأیید شد",
        "verify_failed": "تأیید نشد. مجوزهای کلید و سطح دسترسی را بررسی کنید.",
        "verify_timeout": "زمان بررسی تمام شد.",
        "verify_unavailable": "بررسی در حال حاضر در دسترس نیست.",
        "verify_no_endpoint": "بررسی خودکار برای این صرافی در دسترس نیست.",
        "dash_risk_preset": "پیش‌تنظیم ریسک: {value}",
        "dash_strictness": "پیش‌تنظیم سخت‌گیری: {value}",
        "dash_quiet_on": "ساعت‌های سکوت: روشن، {start}:00 تا {end}:00 ({zone})",
        "dash_quiet_off": "ساعت‌های سکوت: خاموش",
        "mute_not": "بی‌صدا تا: بی‌صدا نیست",
        "mute_until": "بی‌صدا تا: {value}",
        "dash_digest": "ساعت خلاصه روزانه: {value}",
        "dash_digest_off": "ساعت خلاصه روزانه: خاموش",
        "dash_scheduled": "تحلیل زمان‌بندی‌شده: {state}",
        "dash_warning": "هشدار: خلاصه روزانه روشن است اما حلقه تحلیل زمان‌بندی‌شده خاموش است.",
        "dash_venues": "صرافی‌های دارای کلید زنده کامل: {complete} از {total}",
        "dash_attested": "صرافی‌های تأییدشده: {names}",
        "dash_attested_none": "صرافی‌های تأییدشده: هیچ",
        "dash_service_keys": "کلیدهای سرویس تنظیم‌شده: {set} از {total}",
        "dash_pending_restart": "پس از راه‌اندازی مجدد اعمال می‌شود: {labels}",
        "dash_last_change": "آخرین تغییر: {value}",
        "value_current": "مقدار فعلی: {value} ({state})",
        "default_state": "پیش‌فرض",
        "changed_state": "تغییرکرده",
        "all_values": "همه",
        "allowed": "مجاز: {values}",
        "allowed_bool": "مجاز: روشن، خاموش",
        "allowed_list": "مجاز: {values}، با کاما جدا شود",
        "allowed_map": "کلیدهای مجاز: {values}. {{timeframe: number}} ارسال کنید",
        "range_text": "بازه {min} تا {max}",
        "minimum_text": "کمینه {min}",
        "maximum_text": "بیشینه {max}",
        "send_new_value": "مقدار جدید را ارسال کنید",
        "check_before_saving": "پیش از ذخیره بررسی کنید.",
        "reason_bullet": "• {reason}",
        "above_safe_limit": "{label} از حد امن بالاتر است",
        "preset_line": "پیش‌تنظیم: {name}",
        "strictness_line": "سخت‌گیری: {name}",
        "note_applied": "اعمال شد",
        "note_restart": "پس از راه‌اندازی مجدد اعمال می‌شود",
        "error_unknown_setting": "تنظیم پروفایل ناشناس.",
        "error_not_runtime": "این تنظیم حالت زمان اجرا نیست.",
        "error_unknown_group": "گروه پیش‌تنظیم ناشناس.",
        "error_unknown_preset": "پیش‌تنظیم ناشناس.",
        "error_nothing_to_undo": "چیزی برای برگرداندن نیست.",
        "error_operator_only": "این تنظیم فقط اپراتوری است و اینجا تغییر نمی‌کند.",
        "error_expected_bool": "{label}: مقدار بولی انتظار می‌رود",
        "error_expected_number": "{label}: عدد انتظار می‌رود",
        "error_expected_whole_number": "{label}: عدد صحیح انتظار می‌رود",
        "error_expected_range": "{label}: مقدار {range} انتظار می‌رود",
        "error_choose_one": "{label}: یکی از {allowed} را انتخاب کنید",
        "error_expected_text": "{label}: متن انتظار می‌رود",
        "error_schedule_hour": "{label}: عددی مثبت یا */N وارد کنید",
        "error_timezone_unknown": "منطقه زمانی: نام ناشناس",
        "error_choose_from": "{label}: یکی از {allowed} را انتخاب کنید",
        "error_map_value": "{label}: {{timeframe: number}} را از {allowed} ارسال کنید",
        "source_text": "متن",
        "source_reset": "بازنشانی",
        "source_preset": "پیش‌تنظیم",
        "source_import": "ورود",
        "source_mute": "بی‌صدا",
        "source_step": "گام",
        "source_toggle": "تغییر وضعیت",
        "source_listall": "همه",
        "source_mapstep": "گام نگاشت",
        "source_choice": "انتخاب",
        "warn_single_above_portfolio": (
            "بیشترین پوزیشن واحد ٪ از بیشترین مواجهه سبد ٪ بالاتر است."
        ),
        "warn_signal_rr": "کمینه سود به ریسک سیگنال از کمینه سود به ریسک پایین‌تر است.",
        "warn_daily_above_weekly": (
            "بیشترین زیان روزانه ٪ از بیشترین زیان هفتگی ٪ بالاتر است."
        ),
        "warn_weekly_above_drawdown": (
            "بیشترین زیان هفتگی ٪ از بیشترین افت سرمایه ٪ بالاتر است."
        ),
        "warn_quiet_equal": "شروع و پایان ساعت‌های سکوت یکسان است.",
        "warn_stop_target_rr": (
            "هدف سود ٪ نسبت سود به ریسک کمتری از کمینه می‌دهد."
        ),
        "env_live": "زنده",
        "env_sandbox": "سندباکس",
        "button_back": "بازگشت",
        "button_home": "خانه",
        "button_cancel": "لغو",
        "button_next": "بعدی",
        "button_skip": "رد کردن",
        "button_done": "تمام",
        "button_save_anyway": "به هر حال ذخیره کن",
        "button_on": "روشن",
        "button_off": "خاموش",
        "button_minus": "−",
        "button_plus": "+",
        "button_reset_default": "بازگردانی به پیش‌فرض",
        "button_help": "راهنما",
        "button_reset_section": "بازگردانی این بخش",
        "button_send_exact": "ارسال مقدار دقیق",
        "button_send_value": "ارسال مقدار",
        "button_send_custom": "ارسال سفارشی",
        "button_send_all": "ارسال همه مقادیر",
        "button_all_timeframes": "همه تایم‌فریم‌ها",
        "button_send_key_now": "همین حالا کلید را ارسال کنید",
        "button_delete_key": "حذف این کلید",
        "button_verify_keys": "بررسی کلیدها",
        "button_next_page": "صفحه بعد",
        "button_previous_page": "صفحه قبل",
        "button_undo_last": "برگرداندن آخرین تغییر",
        "button_exchange_keys": "کلیدهای صرافی",
        "button_mute_1": "بی‌صدا ۱ ساعت",
        "button_mute_6": "بی‌صدا ۶ ساعت",
        "button_mute_24": "بی‌صدا ۲۴ ساعت",
        "button_unmute": "پایان بی‌صدایی",
        "button_digest_off": "خلاصه خاموش",
        "button_digest_at": "خلاصه {hour}:00",
        "button_quiet_on": "ساعت‌های سکوت روشن",
        "button_quiet_off": "ساعت‌های سکوت خاموش",
        "button_language_en": "English",
        "button_language_fa": "فارسی",
        "preset_conservative": "محافظه‌کار",
        "preset_balanced": "متعادل",
        "preset_aggressive": "تهاجمی",
        "preset_relaxed": "سخت‌گیر کم",
        "preset_standard": "استاندارد",
        "preset_strict": "سخت‌گیر",
        "state_set": "تنظیم‌شده",
        "state_missing": "ناقص",
        "state_on": "روشن",
        "state_off": "خاموش",
        "menu_general": "عمومی",
        "menu_exchange_keys": "کلیدهای صرافی",
        "menu_service_keys": "کلیدهای سرویس",
        "menu_risk": "ریسک",
        "menu_stop_target": "حد ضرر و هدف",
        "menu_analysis": "تحلیل",
        "menu_notifications": "اعلان‌ها و زمان‌بندی",
        "menu_paper": "آزمایشی و هزینه‌ها",
        "menu_reporting": "گزارش‌دهی",
        "menu_dashboard": "داشبورد",
        "menu_wizard": "راه‌اندازی اولیه",
        "menu_history": "تاریخچه",
        "menu_backup": "پشتیبان",
        "menu_reset_all": "بازگردانی پیش‌فرض‌ها",
        "status_language": "زبان: {value}",
        "status_ready": "آماده",
        "status_changes": "{count} تغییر",
        "status_set": "{set} از {total} تنظیم‌شده",
        "wizard_step_1": "گام ۱ از ۷. زبان.",
        "wizard_step_2": "گام ۲ از ۷. پیش‌تنظیم ریسک.",
        "wizard_step_3": "گام ۳ از ۷. سخت‌گیری سیگنال.",
        "wizard_step_4": "گام ۴ از ۷. تایم‌فریم‌های تحلیل کامل.",
        "wizard_step_5": "گام ۵ از ۷. ساعت‌های سکوت و خلاصه روزانه.",
        "wizard_step_6": "گام ۶ از ۷. کلیدهای صرافی اختیاری هستند.",
        "wizard_step_7": "گام ۷ از ۷. مرور.",
        "wizard_finished": "راه‌اندازی تمام شد.",
        "wizard_complete": "راه‌اندازی کامل شد.",
        "history_line": "{time} · {label}: {old} → {new} ({source})",
        "digest_text": (
            "خلاصه روزانه. پوزیشن‌های باز: {open_positions}. "
            "۲۴ ساعت گذشته: هدف‌ها {targets}، حد ضررها {stops}، انقضاها {expired}."
        ),
    },
}

ENTRY_LABELS: dict[str, dict[str, str]] = {
    "ui_language": {"en": "Language", "fa": "زبان"},
    "coingecko_api_tier": {"en": "CoinGecko tier", "fa": "سطح CoinGecko"},
    "coindesk_news_enabled": {"en": "CoinDesk news", "fa": "خبر CoinDesk"},
    "messari_enabled": {"en": "Messari feed", "fa": "فید Messari"},
    "risk_per_trade_pct": {"en": "Risk per trade %", "fa": "ریسک هر معامله ٪"},
    "max_portfolio_exposure_pct": {
        "en": "Max portfolio exposure %",
        "fa": "بیشترین مواجهه سبد ٪",
    },
    "max_single_position_pct": {
        "en": "Max single position %",
        "fa": "بیشترین پوزیشن واحد ٪",
    },
    "max_concurrent_positions": {
        "en": "Max concurrent positions",
        "fa": "بیشترین پوزیشن همزمان",
    },
    "max_daily_loss_pct": {"en": "Max daily loss %", "fa": "بیشترین زیان روزانه ٪"},
    "max_weekly_loss_pct": {"en": "Max weekly loss %", "fa": "بیشترین زیان هفتگی ٪"},
    "max_drawdown_pct": {"en": "Max drawdown %", "fa": "بیشترین افت سرمایه ٪"},
    "max_leverage": {"en": "Max leverage", "fa": "بیشترین اهرم"},
    "min_risk_reward": {"en": "Minimum risk reward", "fa": "کمینه نسبت سود به ریسک"},
    "volatility_target_pct": {"en": "Volatility target %", "fa": "هدف نوسان ٪"},
    "kelly_fraction": {"en": "Kelly fraction", "fa": "کسر کلی"},
    "loss_streak_threshold": {"en": "Loss streak threshold", "fa": "آستانه زنجیره زیان"},
    "loss_streak_size_multiplier": {
        "en": "Loss streak size multiplier",
        "fa": "ضریب حجم پس از زنجیره زیان",
    },
    "weekly_loss_reduction_ratio": {
        "en": "Weekly loss reduction ratio",
        "fa": "ضریب کاهش حجم هفتگی",
    },
    "initial_cash": {"en": "Initial cash", "fa": "سرمایه اولیه"},
    "stop_atr_multiplier_base": {
        "en": "Stop ATR multiplier base",
        "fa": "ضریب ATR حد ضرر پایه",
    },
    "stop_atr_multiplier_high_adx": {
        "en": "Stop ATR multiplier high ADX",
        "fa": "ضریب ATR حد ضرر در روند قوی",
    },
    "stop_adx_threshold": {"en": "Stop ADX threshold", "fa": "آستانه ADX حد ضرر"},
    "target_min_rr_base": {"en": "Target min RR base", "fa": "کمینه نسبت سود به ریسک هدف"},
    "target_min_rr_high_adx": {
        "en": "Target min RR high ADX",
        "fa": "کمینه نسبت هدف در روند قوی",
    },
    "target_adx_threshold": {"en": "Target ADX threshold", "fa": "آستانه ADX هدف"},
    "stop_mode": {"en": "Stop and target mode", "fa": "حالت حد ضرر و هدف"},
    "stop_percent": {"en": "Stop loss %", "fa": "حد ضرر ٪"},
    "target_percent": {"en": "Profit target %", "fa": "هدف سود ٪"},
    "stop_use_structure_levels": {
        "en": "Stop uses structure levels",
        "fa": "حد ضرر از سطوح ساختار استفاده کند",
    },
    "target_use_structure_levels": {
        "en": "Target uses structure levels",
        "fa": "هدف از سطوح ساختار استفاده کند",
    },
    "full_analyze_timeframes": {
        "en": "Full analyze timeframes",
        "fa": "تایم‌فریم‌های تحلیل کامل",
    },
    "quick_analyze_timeframe": {
        "en": "Quick analyze timeframe",
        "fa": "تایم‌فریم تحلیل سریع",
    },
    "signal_threshold": {"en": "Signal threshold", "fa": "آستانه سیگنال"},
    "max_signals_per_timeframe": {
        "en": "Max signals per timeframe",
        "fa": "بیشترین سیگنال به ازای تایم‌فریم",
    },
    "min_confidence_by_timeframe": {
        "en": "Minimum confidence by timeframe",
        "fa": "کمینه اطمینان به تفکیک تایم‌فریم",
    },
    "min_volume_surge": {"en": "Minimum volume surge", "fa": "کمینه جهش حجم"},
    "min_trend_strength": {"en": "Minimum trend strength", "fa": "کمینه قدرت روند"},
    "require_higher_tf_confirmation": {
        "en": "Require higher timeframe confirmation",
        "fa": "نیاز به تأیید تایم‌فریم بالاتر",
    },
    "max_signals_per_run": {"en": "Max signals per run", "fa": "بیشترین سیگنال در هر اجرا"},
    "signal_min_risk_reward_ratio": {
        "en": "Signal minimum risk reward",
        "fa": "کمینه سود به ریسک سیگنال",
    },
    "outcome_notifications_mode": {
        "en": "Outcome notifications mode",
        "fa": "حالت اعلان نتیجه",
    },
    "outcome_notification_kinds": {
        "en": "Outcome notification kinds",
        "fa": "انواع اعلان نتیجه",
    },
    "outcome_notification_timeframes": {
        "en": "Outcome notification timeframes",
        "fa": "تایم‌فریم‌های اعلان نتیجه",
    },
    "quiet_hours_enabled": {"en": "Quiet hours", "fa": "ساعت‌های سکوت"},
    "quiet_hours_start": {
        "en": "Quiet hours start (hour)",
        "fa": "شروع ساعت‌های سکوت (ساعت)",
    },
    "quiet_hours_end": {"en": "Quiet hours end (hour)", "fa": "پایان ساعت‌های سکوت (ساعت)"},
    "quiet_hours_timezone": {
        "en": "Time zone (quiet hours and digest)",
        "fa": "منطقه زمانی (ساعت‌های سکوت و خلاصه)",
    },
    "daily_digest_hour": {
        "en": "Daily digest hour (-1 = off)",
        "fa": "ساعت خلاصه روزانه (۱- = خاموش)",
    },
    "notifications_muted_until": {"en": "Muted until (UTC)", "fa": "بی‌صدا تا (UTC)"},
    "enable_scheduled_analysis": {
        "en": "Scheduled analysis",
        "fa": "تحلیل زمان‌بندی‌شده",
    },
    "schedule_hour": {"en": "Schedule hour", "fa": "ساعت زمان‌بندی"},
    "performance_periods_per_year": {
        "en": "Performance periods per year",
        "fa": "دوره‌های عملکرد در سال",
    },
    "performance_min_trades_for_ratios": {
        "en": "Minimum trades for ratios",
        "fa": "کمینه معامله برای نسبت‌ها",
    },
    "performance_rf_annual": {
        "en": "Performance risk free annual",
        "fa": "نرخ بدون ریسک سالانه عملکرد",
    },
    "maker_fee_rate": {"en": "Maker fee rate", "fa": "کارمزد میکر"},
    "taker_fee_rate": {"en": "Taker fee rate", "fa": "کارمزد تیکر"},
    "entry_slippage_rate": {"en": "Entry slippage rate", "fa": "لغزش ورود"},
    "market_exit_slippage_rate": {"en": "Market exit slippage rate", "fa": "لغزش خروج مارکتی"},
    "target_exit_slippage_rate": {
        "en": "Target exit slippage rate",
        "fa": "لغزش خروج در هدف",
    },
    "funding_rate_per_period": {"en": "Funding rate per period", "fa": "نرخ فاندینگ هر دوره"},
    "funding_period_hours": {"en": "Funding period hours", "fa": "ساعت هر دوره فاندینگ"},
    "max_volume_participation": {
        "en": "Max volume participation",
        "fa": "بیشترین سهم از حجم",
    },
    "entry_liquidity": {"en": "Entry liquidity", "fa": "نوع کارمزد ورود"},
    "target_exit_liquidity": {"en": "Target exit liquidity", "fa": "نوع کارمزد خروج هدف"},
    "stop_exit_liquidity": {"en": "Stop exit liquidity", "fa": "نوع کارمزد خروج حد ضرر"},
    "expiry_exit_liquidity": {"en": "Expiry exit liquidity", "fa": "نوع کارمزد خروج انقضا"},
}

ENTRY_HELP: dict[str, dict[str, str]] = {
    "ui_language": {
        "en": "Language of the profile menus and the daily digest.",
        "fa": "زبان منوهای پروفایل و خلاصه روزانه.",
    },
    "coingecko_api_tier": {
        "en": "CoinGecko plan that selects the host and the key header.",
        "fa": "طرح CoinGecko که میزبان و هدر کلید را انتخاب می‌کند.",
    },
    "coindesk_news_enabled": {
        "en": "CoinDesk news source. The host must resolve before it helps.",
        "fa": "منبع خبر CoinDesk. میزبان باید resolve شود تا اثر داشته باشد.",
    },
    "messari_enabled": {
        "en": "Messari on-chain metrics source. An Enterprise plan is required.",
        "fa": "منبع متریک‌های زنجیره‌ای Messari. طرح Enterprise لازم است.",
    },
    "risk_per_trade_pct": {
        "en": "Share of equity risked on one trade before any cap.",
        "fa": "سهم سرمایه در یک معامله پیش از هر سقفی.",
    },
    "max_portfolio_exposure_pct": {
        "en": "Total open notional allowed as a share of equity.",
        "fa": "مجموع نوشتن باز مجاز به نسبت سرمایه.",
    },
    "max_single_position_pct": {
        "en": "Notional allowed for one position as a share of equity.",
        "fa": "نوشتن مجاز یک پوزیشن به نسبت سرمایه.",
    },
    "max_concurrent_positions": {
        "en": "How many positions may be open at the same time.",
        "fa": "تعداد پوزیشن‌های همزمان مجاز.",
    },
    "max_daily_loss_pct": {
        "en": "Daily loss that stops new entries for the day.",
        "fa": "زیان روزانه که ورودهای جدید آن روز را متوقف می‌کند.",
    },
    "max_weekly_loss_pct": {
        "en": "Weekly loss that reduces size for the week.",
        "fa": "زیان هفتگی که حجم معامله هفته را کم می‌کند.",
    },
    "max_drawdown_pct": {
        "en": "Drawdown from the equity peak that stops new entries.",
        "fa": "افت از قله سرمایه که ورودهای جدید را متوقف می‌کند.",
    },
    "max_leverage": {
        "en": "Highest leverage an entry may reach.",
        "fa": "بیشترین اهرمی که ورود می‌تواند بگیرد.",
    },
    "min_risk_reward": {
        "en": "Lowest reward to risk ratio an entry must offer.",
        "fa": "کمینه نسبت سود به ریسکی که ورود باید ارائه دهد.",
    },
    "volatility_target_pct": {
        "en": "Volatility the size formula aims for.",
        "fa": "نوسانی که فرمول حجم به آن هدف‌گذاری می‌شود.",
    },
    "kelly_fraction": {
        "en": "Fraction of the Kelly size that may be used.",
        "fa": "کسر حجم کلی که قابل استفاده است.",
    },
    "loss_streak_threshold": {
        "en": "Losses in a row before size is reduced.",
        "fa": "تعداد زیان پیوسته پیش از کاهش حجم.",
    },
    "loss_streak_size_multiplier": {
        "en": "Size factor after the loss streak threshold.",
        "fa": "ضریب حجم پس از آستانه زنجیره زیان.",
    },
    "weekly_loss_reduction_ratio": {
        "en": "Size factor after the weekly loss floor.",
        "fa": "ضریب حجم پس از کف زیان هفتگی.",
    },
    "initial_cash": {
        "en": "Starting equity of a fresh paper portfolio.",
        "fa": "سرمایه اولیه پورتفوی آزمایشی جدید.",
    },
    "stop_atr_multiplier_base": {
        "en": "ATR multiplier for the stop in normal trend strength.",
        "fa": "ضریب ATR حد ضرر در قدرت روند عادی.",
    },
    "stop_atr_multiplier_high_adx": {
        "en": "ATR multiplier for the stop in a strong trend.",
        "fa": "ضریب ATR حد ضرر در روند قوی.",
    },
    "stop_adx_threshold": {
        "en": "ADX above which the high multiplier applies.",
        "fa": "ADX بالاتر از آن ضریب بالا اعمال می‌شود.",
    },
    "target_min_rr_base": {
        "en": "Minimum reward to risk ratio used for the target.",
        "fa": "کمینه نسبت سود به ریسک هدف.",
    },
    "target_min_rr_high_adx": {
        "en": "Minimum reward to risk ratio in a strong trend.",
        "fa": "کمینه نسبت هدف در روند قوی.",
    },
    "target_adx_threshold": {
        "en": "ADX above which the high target ratio applies.",
        "fa": "ADX بالاتر از آن نسبت هدف بالا اعمال می‌شود.",
    },
    "stop_mode": {
        "en": "ATR mode follows volatility; percent mode uses fixed percentages.",
        "fa": "حالت ATR از نوسان پیروی می‌کند؛ حالت درصد از درصد ثابت استفاده می‌کند.",
    },
    "stop_percent": {
        "en": "Stop distance from the entry in percent, used in percent mode.",
        "fa": "فاصله حد ضرر از ورود به درصد، در حالت درصد.",
    },
    "target_percent": {
        "en": "Target distance from the entry in percent, used in percent mode.",
        "fa": "فاصله هدف سود از ورود به درصد، در حالت درصد.",
    },
    "stop_use_structure_levels": {
        "en": "Allow support and resistance levels to refine the stop.",
        "fa": "اجازه به سطوح حمایت و مقاومت برای دقیق‌تر کردن حد ضرر.",
    },
    "target_use_structure_levels": {
        "en": "Allow support and resistance levels to refine the target.",
        "fa": "اجازه به سطوح حمایت و مقاومت برای دقیق‌تر کردن هدف.",
    },
    "full_analyze_timeframes": {
        "en": "Timeframes the full analysis runs on.",
        "fa": "تایم‌فریم‌هایی که تحلیل کامل روی آنها اجرا می‌شود.",
    },
    "quick_analyze_timeframe": {
        "en": "Timeframe the quick analysis runs on.",
        "fa": "تایم‌فریمی که تحلیل سریع روی آن اجرا می‌شود.",
    },
    "signal_threshold": {
        "en": "Score a symbol must reach before a signal is emitted.",
        "fa": "امتیازی که نماد باید بگیرد تا سیگنال صادر شود.",
    },
    "max_signals_per_timeframe": {
        "en": "Signals kept per timeframe in one run.",
        "fa": "سیگنال‌های نگه‌داشته‌شده به تفکیک تایم‌فریم در هر اجرا.",
    },
    "min_confidence_by_timeframe": {
        "en": "Minimum confidence for each timeframe.",
        "fa": "کمینه اطمینان برای هر تایم‌فریم.",
    },
    "min_volume_surge": {
        "en": "Volume ratio a signal needs.",
        "fa": "نسبت حجمی که سیگنال لازم دارد.",
    },
    "min_trend_strength": {
        "en": "Lowest trend strength a signal needs.",
        "fa": "کمینه قدرت روندی که سیگنال لازم دارد.",
    },
    "require_higher_tf_confirmation": {
        "en": "Require confirmation from a higher timeframe.",
        "fa": "نیاز به تأیید از تایم‌فریم بالاتر.",
    },
    "max_signals_per_run": {
        "en": "Signals kept in one run after the timeframe cap.",
        "fa": "سیگنال‌های نگه‌داشته‌شده در هر اجرا پس از سقف تایم‌فریم.",
    },
    "signal_min_risk_reward_ratio": {
        "en": "Lowest reward to risk ratio a signal needs.",
        "fa": "کمینه نسبت سود به ریسکی که سیگنال لازم دارد.",
    },
    "outcome_notifications_mode": {
        "en": "Off records nothing, shadow records only, live sends messages.",
        "fa": "خاموش چیزی ثبت نمی‌کند، سایه فقط ثبت می‌کند، زنده پیام می‌فرستد.",
    },
    "outcome_notification_kinds": {
        "en": "Outcome kinds that are notified.",
        "fa": "انواع نتیجه‌ای که اعلان می‌شوند.",
    },
    "outcome_notification_timeframes": {
        "en": "Timeframes that are notified. Empty means every one.",
        "fa": "تایم‌فریم‌هایی که اعلان می‌شوند. خالی یعنی همه.",
    },
    "quiet_hours_enabled": {
        "en": "Suppress scheduled broadcasts and the digest in a time window.",
        "fa": "خاموش کردن پیام زمان‌بندی‌شده و خلاصه در یک بازه زمانی.",
    },
    "quiet_hours_start": {
        "en": "First hour of the quiet window in the chosen time zone.",
        "fa": "نخستین ساعت پنجره سکوت در منطقه زمانی انتخابی.",
    },
    "quiet_hours_end": {
        "en": "Hour the quiet window ends in the chosen time zone.",
        "fa": "ساعت پایان پنجره سکوت در منطقه زمانی انتخابی.",
    },
    "quiet_hours_timezone": {
        "en": "Time zone name used by quiet hours and the daily digest.",
        "fa": "نام منطقه زمانی برای ساعت‌های سکوت و خلاصه روزانه.",
    },
    "daily_digest_hour": {
        "en": "Local hour the daily digest is sent. Minus one disables it.",
        "fa": "ساعت محلی ارسال خلاصه روزانه. منفی یک آن را خاموش می‌کند.",
    },
    "notifications_muted_until": {
        "en": "UTC instant until which scheduled messages stay muted.",
        "fa": "لحظه UTC که پیام‌های زمان‌بندی‌شده تا آن بی‌صدا می‌مانند.",
    },
    "enable_scheduled_analysis": {
        "en": "Run the analysis loop on the schedule.",
        "fa": "اجرای حلقه تحلیل بر پایه زمان‌بندی.",
    },
    "schedule_hour": {
        "en": "Every N hours as an asterisk form, or one plain hour.",
        "fa": "هر N ساعت به شکل ستاره‌دار، یا یک ساعت ساده.",
    },
    "performance_periods_per_year": {
        "en": "Annualisation factor of the report ratios.",
        "fa": "ضریب سالانه‌سازی نسبت‌های گزارش.",
    },
    "performance_min_trades_for_ratios": {
        "en": "Closed trades needed before ratios are reported.",
        "fa": "معامله بسته‌شده لازم پیش از گزارش نسبت‌ها.",
    },
    "performance_rf_annual": {
        "en": "Annual risk free rate of the Sharpe and Sortino ratios.",
        "fa": "نرخ بدون ریسک سالانه نسبت‌های شارپ و سورتینو.",
    },
    "maker_fee_rate": {
        "en": "Maker fee of the paper cost model.",
        "fa": "کارمزد میکر مدل هزینه آزمایشی.",
    },
    "taker_fee_rate": {
        "en": "Taker fee of the paper cost model.",
        "fa": "کارمزد تیکر مدل هزینه آزمایشی.",
    },
    "entry_slippage_rate": {
        "en": "Entry slippage of the paper cost model.",
        "fa": "لغزش ورود مدل هزینه آزمایشی.",
    },
    "market_exit_slippage_rate": {
        "en": "Market exit slippage of the paper cost model.",
        "fa": "لغزش خروج مارکتی مدل هزینه آزمایشی.",
    },
    "target_exit_slippage_rate": {
        "en": "Target exit slippage of the paper cost model.",
        "fa": "لغزش خروج در هدف مدل هزینه آزمایشی.",
    },
    "funding_rate_per_period": {
        "en": "Funding charged per funding period.",
        "fa": "فاندینگ به ازای هر دوره فاندینگ.",
    },
    "funding_period_hours": {
        "en": "Hours in one funding period.",
        "fa": "ساعت‌های یک دوره فاندینگ.",
    },
    "max_volume_participation": {
        "en": "Share of candle volume a fill may use.",
        "fa": "سهم حجم کندلی که یک پرکردن می‌تواند استفاده کند.",
    },
    "entry_liquidity": {
        "en": "Maker or taker fee applies to the entry.",
        "fa": "کارمزد میکر یا تیکر برای ورود اعمال می‌شود.",
    },
    "target_exit_liquidity": {
        "en": "Maker or taker fee applies to a target exit.",
        "fa": "کارمزد میکر یا تیکر برای خروج در هدف اعمال می‌شود.",
    },
    "stop_exit_liquidity": {
        "en": "Maker or taker fee applies to a stop exit.",
        "fa": "کارمزد میکر یا تیکر برای خروج در حد ضرر اعمال می‌شود.",
    },
    "expiry_exit_liquidity": {
        "en": "Maker or taker fee applies to an expiry exit.",
        "fa": "کارمزد میکر یا تیکر برای خروج با انقضا اعمال می‌شود.",
    },
}

CHOICE_LABELS: dict[str, dict[str, str]] = {
    "atr": {"en": "atr", "fa": "ای‌تی‌ار"},
    "percent": {"en": "percent", "fa": "درصد"},
    "en": {"en": "en", "fa": "en"},
    "fa": {"en": "fa", "fa": "fa"},
    "maker": {"en": "maker", "fa": "میکر"},
    "taker": {"en": "taker", "fa": "تیکر"},
    "WEAK": {"en": "WEAK", "fa": "ضعیف"},
    "MODERATE": {"en": "MODERATE", "fa": "متوسط"},
    "STRONG": {"en": "STRONG", "fa": "قوی"},
    "on": {"en": "on", "fa": "روشن"},
    "off": {"en": "off", "fa": "خاموش"},
}


def t(lang: str, key: str, **kwargs: Any) -> str:
    table = STRINGS.get(lang) or STRINGS["en"]
    text = table.get(key)
    if text is None:
        text = STRINGS["en"].get(key, key)
    return text.format(**kwargs) if kwargs else text


def entry_label(key: str, entry: Any, lang: str) -> str:
    table = ENTRY_LABELS.get(key)
    if table:
        label = table.get(lang) or table["en"]
        if label:
            return label
    return str(getattr(entry, "label", key) or key)


def entry_help(key: str, lang: str) -> str:
    table = ENTRY_HELP.get(key)
    if table:
        text = table.get(lang) or table["en"]
        if text:
            return text
    return ""


def choice_label(value: Any, lang: str) -> str:
    table = CHOICE_LABELS.get(str(value))
    if table:
        return table.get(lang) or table["en"]
    return str(value)


def profile_language(config_manager: Any) -> str:
    try:
        value = config_manager.get("ui_language", "en")
    except Exception:
        return "en"
    return "fa" if str(value or "") == "fa" else "en"
