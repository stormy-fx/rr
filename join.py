"""Join accounts to a Free Fire guild using main.py's own login and clan code.

main.py already contains the login flow (`process_account_uid_pass`) and the
guild request (`join_clan`). This module reuses those functions instead of
duplicating the protocol:

    python join.py --guild 123456789

Options:
    --region BD|IND   Region for the first login (default: account region or BD)
    --limit N         Join at most N accounts
    --reuse-token     Try an account's saved JWT before logging in again
    --accounts FILE   accounts.txt / accounts.json to read (default: main.py's)
    --dry-run         Show which UIDs would be processed, join nothing

Joined UIDs are written to main.py's clan state file, so main.py will not try
to join them again. Passwords are never printed.
"""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

ALREADY_IN = "ALREADY_IN"


def _app_main():
    """Import main.py lazily; importing it does not start its bot loop."""
    import main as app_main

    return app_main


def _load_accounts(source=None):
    app_main = _app_main()
    if source:
        path = Path(source)
        if not path.is_file():
            raise FileNotFoundError(path)
        if path.suffix.lower() == ".json":
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        return app_main._parse_accounts_txt(str(path))
    return app_main.load_accounts()


def _mark_joined(uid):
    """Record a successful join in main.py's clan state file."""
    app_main = _app_main()
    uid = str(uid or "").strip()
    if not uid:
        return
    lock = getattr(app_main, "_clan_file_lock", None)
    if lock:
        lock.acquire()
    try:
        path = Path(app_main.CLAN_STATE_FILE)
        done = set()
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                done = set(data) if isinstance(data, list) else set()
            except (OSError, ValueError):
                done = set()
        done.add(uid)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(sorted(done)), encoding="utf-8")
        os.replace(tmp, path)
    finally:
        if lock:
            lock.release()


async def join_account(account, clan_id, region=None, reuse_token=False):
    """Log in (or reuse a token) and send main.py's JoinClan request.

    Returns (ok, message). No credentials are included in the message.
    """
    app_main = _app_main()
    clan_id = str(clan_id or "").strip()
    if not clan_id.isdigit():
        return False, "Guild UID must be numeric"
    uid = str(account.get("uid") or account.get("login_uid") or "").strip()
    password = str(account.get("password") or "")
    region = str(region or account.get("region") or "BD").upper()
    if not uid or not password:
        return False, "Missing uid or password"

    client = app_main._make_ipv4_http_client()
    previous = getattr(app_main, "client", None)
    app_main.client = client
    try:
        jwt = str(account.get("jwt_token") or account.get("token") or "")
        if reuse_token and jwt:
            base = app_main._normalize_server_url(str(account.get("server_url") or ""), region)
            ok, error = await app_main.join_clan(jwt, clan_id, region_hint=region, server_url=base)
            if ok:
                _mark_joined(uid)
                return True, "joined"
            if ALREADY_IN in str(error).upper():
                _mark_joined(uid)
                return True, "already in guild"
        profile = await app_main.process_account_uid_pass(uid, password, region_hint=region)
        if not profile or isinstance(profile, str):
            return False, "Login failed"
        auth_uid = str(profile.get("auth_uid") or uid)
        ok, error = await app_main.join_clan(
            profile["token"],
            clan_id,
            region_hint=profile.get("region") or region,
            server_url=profile.get("server_url"),
        )
        if ok:
            _mark_joined(auth_uid)
            return True, "joined"
        if ALREADY_IN in str(error).upper():
            _mark_joined(auth_uid)
            return True, "already in guild"
        return False, str(error or "Join failed")[:120]
    except Exception as error:
        return False, f"{type(error).__name__}: {str(error)[:100]}"
    finally:
        try:
            await client.aclose()
        except Exception:
            pass
        app_main.client = previous


async def join_all(accounts, clan_id, region=None, reuse_token=False, limit=0):
    results = []
    for account in accounts[:limit] if limit else accounts:
        uid = str(account.get("uid") or account.get("login_uid") or "?")
        ok, message = await join_account(account, clan_id, region=region, reuse_token=reuse_token)
        results.append({"uid": uid, "ok": ok, "message": message})
        print(f"[{'JOINED' if ok else 'FAILED'}] {uid} - {message}", flush=True)
    return results


def join_one_sync(account, clan_id, region=None, reuse_token=False):
    """Thread-friendly wrapper used by bot.py."""
    return asyncio.run(join_account(account, clan_id, region=region, reuse_token=reuse_token))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Join accounts to a guild with main.py's clan code.")
    parser.add_argument("--guild", required=True, help="Guild (clan) UID")
    parser.add_argument("--region", choices=("BD", "IND"), help="Login region")
    parser.add_argument("--limit", type=int, default=0, help="Maximum accounts (0 = all)")
    parser.add_argument("--reuse-token", action="store_true", help="Try saved JWT before a fresh login")
    parser.add_argument("--accounts", help="accounts.txt or accounts.json path")
    parser.add_argument("--dry-run", action="store_true", help="List accounts without joining")
    args = parser.parse_args(argv)

    if not args.guild.isdigit():
        parser.error("--guild must be numeric")
    accounts = _load_accounts(args.accounts)
    if not accounts:
        print("No accounts found. Generate some with bot.py first.", flush=True)
        return 1
    if args.dry_run:
        for account in accounts[: args.limit] if args.limit else accounts:
            print(str(account.get("uid") or account.get("login_uid") or "?"), flush=True)
        return 0
    results = asyncio.run(join_all(accounts, args.guild, region=args.region, reuse_token=args.reuse_token, limit=args.limit))
    joined = sum(1 for item in results if item["ok"])
    print(f"Completed: {joined}/{len(results)}", flush=True)
    return 0 if joined == len(results) else 2


if __name__ == "__main__":
    raise SystemExit(main())
