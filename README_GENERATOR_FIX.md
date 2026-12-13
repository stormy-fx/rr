# ARIYAN Glory — Generator Fix

`main.py` now uses `bot.py`'s working account generator instead of its broken
in-process copy.

## What was wrong

- `main.py` called `bot.create_one_fast()` inside its own event loop and then
  re-read `accounts.txt` by position (`accounts[-N:]`). Old accounts could be
  started instead of the new ones.
- It copied the bot JWT into main.py's account cache without the matching
  server URL, AES key or addresses, so the account loop could use wrong data.

## What changed

- `bot.py` has a new non-interactive mode:
  `python bot.py --generate N --region BD [--guild UID]`.
  It uses the same `create_one_fast()` pipeline as the normal bot, saves via
  `save_account()` (ff_account + accounts.txt/json) and waits for guild joins.
- `main.py`'s `auto_generate_accounts()` runs that mode as a child process and
  returns exactly the accounts that are new since it started. It never picks
  old accounts from the file order.
- `main.py` starts those accounts normally with `uid`/`password`, so its own
  login fills the correct server URL, keys and addresses.
- No credentials are passed on a command line.

## Name and bio

- Generated names use the **GLORY** prefix (no ZX): e.g. `GLORY⁷⁷⁷³`.
- Default bio is **FF GLORY PRO** with colour: `[b][c][ffcc00]FF GLORY PRO`
  (gold) or `[b][c][00ffcc]FF GLORY PRO` (cyan). Change the hex code to change
  the colour.
- The generated password prefix is `GLORY_PRO_`.
- `main.py` also auto-loads accounts from `ff_account/` and merges them with
  `accounts.txt` / `accounts.json` without duplicates.

## Files

- `main.py` — generator calls the bot subprocess (only that part changed)
- `bot.py` — adds `--generate` and `generate_batch()`
- `join.py`, `account_store.py` — guild joining and shared account saving
- `requirements.txt`

Your `ff_account/`, `accounts.txt`, `accounts.json`, `token_cache.json` and
`clan_state.json` are **not** included: they contain real account data. Keep
them beside these files.

## Usage

```sh
python main.py        # normal menu; choose Create 4 new accounts
python bot.py --generate 4 --region BD --guild YOUR_GUILD_UID
```

Run `python -m py_compile main.py bot.py` after editing.
