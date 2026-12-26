# Getting started: first run

This tutorial takes you from an empty checkout to a running bot that
answers Telegram commands. It assumes Python 3.13. Paper trading is
the default. Nothing in these steps places a live order.

## What you will have at the end

- Dependencies installed in `.venv`.
- A `.env` file with the two required keys.
- The default test gate passing locally.
- `python main.py` running, with the bot answering the
  administrator chat.

## Step 1: Create the environment and install dependencies

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Linux (bash):

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

On Windows, every new entrypoint must keep the event loop policy set
in `main.py`. Do not copy the run command into a new script without
that line.

## Step 2: Create the `.env` file

Create `.env` in the repository root. It is gitignored. Never commit
it.

Required keys:

| Key | Where to get it |
|---|---|
| `TELEGRAM_BOT_TOKEN` | The bot token issued by BotFather |
| `ADMIN_CHAT_ID` | Your Telegram chat id; only this chat may run control commands such as `/paper` |

Optional keys (provider keys, Redis, Sentry) are listed in the
Configuration table in [README](../README.md). The bot runs without
them; the matching feature stays off.

If you store values encrypted, the file holds `ENCRYPTED_<KEY>`
instead of the plain value. `SecretsManager` decrypts it with
`SECRET_ENCRYPTION_PASSWORD`, read from
`/run/secrets/SECRET_ENCRYPTION_PASSWORD` first, then from the
environment. Run `python scripts/encrypt_keys.py` to encrypt. See
section 2 of the [runbook](runbook.md) before rotating a password.

## Step 3: Run the default gate

```bash
python -m pytest -m "not slow and not ml" -q
ruff check .
ruff format --check .
mypy domain
```

If this fails on a fresh checkout, stop and fix the environment
first. Do not start the bot on a red gate and debug from the logs.

## Step 4: Start the bot

```bash
python main.py
```

What a clean start looks like:

- The log shows `Initializing application components...` followed
  by `YujTrade v<app_version> initialized.`
- The Telegram handler initializes. The bot is bound to the single
  instance lock in `runs/bot_instance.lock`; a second instance
  refuses to start with exit code 2 instead of fighting over
  polling.

Two failure shapes are by design, not bugs:

- Missing `TELEGRAM_BOT_TOKEN` or `ADMIN_CHAT_ID`: the run ends
  with exit code 2 after cleanup. The bot never idles with Telegram
  off. Add the keys from Step 2 and start again.
- Missing `REDIS_TOKEN`: caching disables itself and the bot keeps
  running. No action is needed unless you want the cache.

## Step 5: Check the bot from Telegram

Send `/start` to the bot from the administrator chat.

- `/signals` is report-only. It shows what the pipeline would emit
  and places nothing.
- `/paper` is the explicit paper-execution command and is
  restricted to the administrator chat. It runs the same candidate
  selection as full analysis, then executes every selected
  candidate on paper.
- `/health` shows per-source status. A source that has never been
  probed reads `untested`, not healthy.

If `/signals` returns nothing, that is not automatically a fault.
Thin data produces `mtf_data_missing` rejections by design. Check
`last_errors` in `/health` first. The Troubleshooting table in
[README](../README.md) covers the common cases.

## Step 6: Stop the bot cleanly

Stop with Ctrl+C or SIGTERM. Shutdown stops Telegram polling,
cancels background tasks, closes the scheduler store, cleans the
trading service, closes the market data provider, and cleans
resources. Do not kill the process in a way that skips cleanup if
paper positions are open; they persist in the ledger and are
rehydrated on the next start.

## What you have learned

- Where secrets live (`.env`, encrypted values, the profile key
  store) and which two keys the bot cannot start without.
- The default gate commands and what a clean start logs.
- The difference between `/signals` (report-only) and `/paper`
  (explicit paper execution).

## Next steps

- Configuration defaults and the full key table:
  [README](../README.md) and the Configuration keys section of the
  [Reference](reference.md).
- Daily operation, training, and troubleshooting:
  [Operations runbook](runbook.md).
- Why the layers are split the way they are:
  [Architecture](architecture.md).
