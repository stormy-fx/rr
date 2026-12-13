"""Save bot.py accounts in the exact format main.py already loads.

main.py reads `accounts.txt` first (`uid:password` per line) and then
`accounts.json` (a list of account objects). bot.py generates accounts with
`login_uid`, `game_uid`, `password`, `nickname`, `server` and `jwt_token`, so
this module maps those fields and appends them to both files.

Set ARIYAN_ACCOUNTS_DIR to use another folder (tests or a custom install).
"""

import json
import os
import threading
import time
from pathlib import Path

BASE_DIR = Path(os.environ.get("ARIYAN_ACCOUNTS_DIR") or Path(__file__).resolve().parent)
ACCOUNTS_TXT = BASE_DIR / "accounts.txt"
ACCOUNTS_JSON = BASE_DIR / "accounts.json"
_LOCK = threading.Lock()


def account_uid(acc):
    """Return the Garena login UID used as main.py's account key."""
    return str(acc.get("login_uid") or acc.get("uid") or "").strip()


def _account_id(acc, uid):
    value = str(acc.get("game_uid") or acc.get("account_id") or "").strip()
    if value.isdigit():
        return int(value)
    return int(uid) if uid.isdigit() else uid


def to_main_format(acc):
    """Convert a bot.py account record into a main.py accounts.json entry."""
    uid = account_uid(acc)
    entry = {
        "uid": uid,
        "password": str(acc.get("password") or ""),
        "account_id": _account_id(acc, uid),
        "nickname": str(acc.get("nickname") or f"Player_{uid}"),
        "region": str(acc.get("server") or "BD").upper(),
        "jwt_token": str(acc.get("jwt_token") or acc.get("token") or ""),
        "level": int(acc.get("level") or 1),
        "exp": int(acc.get("exp") or 0),
        "likes": int(acc.get("likes") or 0),
        "created_at": str(acc.get("created_at") or time.strftime("%Y-%m-%d %H:%M:%S")),
    }
    game_uid = str(acc.get("game_uid") or "").strip()
    if game_uid:
        entry["game_uid"] = game_uid
    return entry


def _read_json_list():
    if not ACCOUNTS_JSON.exists():
        return []
    try:
        data = json.loads(ACCOUNTS_JSON.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return data if isinstance(data, list) else []


def _write_json_list(entries):
    tmp = ACCOUNTS_JSON.with_name(ACCOUNTS_JSON.name + ".tmp")
    tmp.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, ACCOUNTS_JSON)


def _txt_has_uid(uid):
    if not ACCOUNTS_TXT.exists():
        return False
    try:
        for line in ACCOUNTS_TXT.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.strip() and line.split(":", 1)[0].strip() == uid:
                return True
    except OSError:
        return False
    return False


def append_account(acc):
    """Append one account to accounts.txt and accounts.json, de-duplicated by UID.

    Returns True when written. Credentials are never printed.
    """
    uid = account_uid(acc)
    if not uid or not acc.get("password"):
        return False
    entry = to_main_format(acc)
    with _LOCK:
        try:
            BASE_DIR.mkdir(parents=True, exist_ok=True)
            if not _txt_has_uid(uid):
                with open(ACCOUNTS_TXT, "a", encoding="utf-8") as handle:
                    handle.write(f"{uid}:{entry['password']}\n")
                os.chmod(ACCOUNTS_TXT, 0o600)
            entries = [item for item in _read_json_list() if str(item.get("uid")) != uid]
            entries.append(entry)
            _write_json_list(entries)
            return True
        except OSError:
            return False


def load_accounts():
    """Load uid/password pairs the same way main.py does."""
    accounts, seen = [], set()
    if ACCOUNTS_TXT.exists():
        for line in ACCOUNTS_TXT.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or ":" not in line:
                continue
            uid, password = (part.strip() for part in line.split(":", 1))
            if uid and password and uid not in seen:
                seen.add(uid)
                accounts.append({"uid": uid, "password": password})
    if accounts:
        return accounts
    for entry in _read_json_list():
        uid, password = str(entry.get("uid") or ""), str(entry.get("password") or "")
        if uid and password and uid not in seen:
            seen.add(uid)
            accounts.append({"uid": uid, "password": password})
    return accounts
