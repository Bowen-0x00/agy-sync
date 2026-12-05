"""Command-line interface for agy-sync."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

from . import __version__
from .local import (
    export_local_credential_str,
    fetch_local_accounts,
    format_account_label,
    format_quota_brief,
    get_real_home,
    import_local_credential,
    list_ssh_hosts,
    parse_multi_selection,
    resolve_queries,
    summarize_import_outcome,
)
from .remote import (
    REMOTE_EXPORT_PY,
    REMOTE_IMPORT_PY,
    fetch_remote_accounts,
    run_remote_python,
)


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr, sys.stdin):
        try:
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def print_accounts_table(
    accounts: List[Dict[str, Any]], show_usage: bool = False, stream=None
) -> None:
    out = stream or sys.stdout
    header = f" {'#':>2}  {'LIVE':<4} {'ID':<16} {'ACCOUNT':<42}"
    if show_usage:
        header += "  QUOTA"
    out.write(header + "\n")
    out.write("-" * (len(header) + (18 if show_usage else 0)) + "\n")
    for a in accounts:
        num = a.get("number", 0)
        live = "*" if a.get("active") else ""
        aid = str(a.get("id") or "")[:16]
        label = format_account_label(a)
        if len(label) > 42:
            label = label[:39] + "..."
        line = f" {num:02d}  {live:<4} {aid:<16} {label:<42}"
        if show_usage:
            line += f"  {format_quota_brief(a)}"
        out.write(line + "\n")


def compute_missing_accounts(
    local_accounts: List[Dict[str, Any]], remote_accounts: List[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    remote_ids = {str(a.get("id", "")).lower() for a in remote_accounts if a.get("id")}
    remote_keys = {
        (
            str(a.get("email", "")).lower(),
            str(a.get("auth_method", "consumer")).lower(),
            str(a.get("project_id", "")).lower(),
        )
        for a in remote_accounts
        if a.get("email")
    }
    return [
        a
        for a in local_accounts
        if str(a.get("id", "")).lower() not in remote_ids
        and (
            str(a.get("email", "")).lower(),
            str(a.get("auth_method", "consumer")).lower(),
            str(a.get("project_id", "")).lower(),
        )
        not in remote_keys
    ]


def cmd_push(
    real_home: Path,
    host: str,
    queries: List[str],
    sync_all: bool,
    sync_missing: bool,
    alias_override: str,
    no_alias: bool,
    activate: bool,
    dry_run: bool,
) -> int:
    local_accounts, _ = fetch_local_accounts(real_home, with_usage=False)
    if not local_accounts:
        raise RuntimeError("No local accounts found in agy-auth.")

    if sync_all and sync_missing:
        raise RuntimeError("Cannot combine --all and --missing.")

    if sync_missing:
        remote_accounts, _ = fetch_remote_accounts(host, with_usage=False)
        selected = compute_missing_accounts(local_accounts, remote_accounts)
        if not selected:
            print(f"All {len(local_accounts)} local account(s) are already present on {host}.")
            return 0
    elif sync_all:
        selected = list(local_accounts)
    elif queries:
        selected = resolve_queries(local_accounts, queries)
    else:
        if not sys.stdin.isatty():
            raise RuntimeError(
                "Specify account(s), --all, or --missing (non-interactive stdin)."
            )
        print(f"\nSelect local account(s) to sync to '{host}':\n")
        print_accounts_table(local_accounts, show_usage=False)
        print(
            "\nEnter # / alias / email (space or comma separated, 'all', or q to cancel): ",
            end="",
            flush=True,
        )
        try:
            choice = input().strip()
        except (EOFError, KeyboardInterrupt):
            print("\nCancelled.")
            return 1
        if not choice or choice.lower() in ("q", "quit", "exit"):
            print("Cancelled.")
            return 1
        selected = parse_multi_selection(choice, local_accounts)

    if not selected:
        print("No accounts selected.")
        return 0

    if alias_override and len(selected) > 1:
        raise RuntimeError("--alias can only be used when syncing a single account.")
    if activate and len(selected) > 1:
        raise RuntimeError("--activate can only be used when syncing a single account.")

    if dry_run:
        print(f"[dry-run] Would sync {len(selected)} account(s) to {host}:")
        for a in selected:
            eff_alias = "" if no_alias else (alias_override or str(a.get("alias") or ""))
            extra = f" alias={eff_alias}" if eff_alias else ""
            act = " [--activate]" if activate else ""
            print(f"  - {format_account_label(a)} [{a.get('id')}]{extra}{act}")
        return 0

    items = []
    for a in selected:
        aid = str(a["id"])
        cred_json = export_local_credential_str(aid, real_home)
        eff_alias = "" if no_alias else (alias_override or str(a.get("alias") or ""))
        items.append(
            {
                "id": aid,
                "email": a.get("email") or "",
                "alias": eff_alias,
                "auth_method": a.get("auth_method") or "consumer",
                "project_id": a.get("project_id") or "",
                "region": a.get("region") or "",
                "activate": activate,
                "credential_json": cred_json,
            }
        )

    print(f"Syncing {len(items)} account(s) -> {host}...")
    resp = run_remote_python(host, REMOTE_IMPORT_PY, {"items": items})
    results = resp.get("results", [])

    failed = 0
    for r in results:
        rc = int(r.get("returncode", 1))
        outcome = summarize_import_outcome(
            r.get("parsed"), r.get("stdout", ""), r.get("stderr", ""), rc
        )
        email = r.get("email") or r.get("id")
        alias = r.get("alias") or ""
        label = (
            f"{alias} ({email})"
            if alias and alias.lower() != str(email).lower()
            else str(email)
        )
        tag = "OK" if rc == 0 else "ERR"
        if rc != 0:
            failed += 1
        print(f"  [{tag}] {outcome:<10} {label} [{r.get('id')}]")

    if activate and failed == 0:
        print(
            f"Activated on {host}. Note: existing agy sessions on {host} "
            "keep their old credential until restarted."
        )
    elif failed == 0:
        print(
            f"Done. Synced {len(results)} account(s) to {host} "
            "(active account & running agy untouched)."
        )
    return 1 if failed else 0


def cmd_pull(
    real_home: Path,
    host: str,
    queries: List[str],
    pull_all: bool,
    alias_override: str,
    no_alias: bool,
    activate: bool,
    dry_run: bool,
) -> int:
    remote_accounts, _ = fetch_remote_accounts(host, with_usage=False)
    if not remote_accounts:
        raise RuntimeError(f"No accounts found in agy-auth on '{host}'.")

    if pull_all:
        selected = list(remote_accounts)
    elif queries:
        selected = resolve_queries(remote_accounts, queries)
    else:
        if not sys.stdin.isatty():
            raise RuntimeError("Specify account(s) or --all for pull.")
        print(f"\nSelect remote account(s) on '{host}' to pull locally:\n")
        print_accounts_table(remote_accounts, show_usage=False)
        print(
            "\nEnter # / alias / email (space or comma separated, 'all', or q to cancel): ",
            end="",
            flush=True,
        )
        try:
            choice = input().strip()
        except (EOFError, KeyboardInterrupt):
            print("\nCancelled.")
            return 1
        if not choice or choice.lower() in ("q", "quit", "exit"):
            print("Cancelled.")
            return 1
        selected = parse_multi_selection(choice, remote_accounts)

    if alias_override and len(selected) > 1:
        raise RuntimeError("--alias can only be used when pulling a single account.")
    if activate and len(selected) > 1:
        raise RuntimeError("--activate can only be used when pulling a single account.")

    if dry_run:
        print(f"[dry-run] Would pull {len(selected)} account(s) from {host}:")
        for a in selected:
            print(f"  - {format_account_label(a)} [{a.get('id')}]")
        return 0

    print(f"Pulling {len(selected)} account(s) <- {host}...")
    resp = run_remote_python(
        host, REMOTE_EXPORT_PY, {"ids": [str(a["id"]) for a in selected]}
    )
    exp_map = {e["id"]: e for e in resp.get("exported", [])}

    failed = 0
    for a in selected:
        aid = str(a["id"])
        item = exp_map.get(aid) or {"ok": False, "error": "missing in remote export"}
        if not item.get("ok"):
            failed += 1
            print(f"  [ERR] export failed for {format_account_label(a)}: {item.get('error')}")
            continue
        eff_alias = "" if no_alias else (alias_override or str(a.get("alias") or ""))
        rc, out, err = import_local_credential(
            cred_json=item["credential_json"],
            real_home=real_home,
            alias=eff_alias,
            auth_method=str(a.get("auth_method") or "consumer"),
            project_id=str(a.get("project_id") or ""),
            region=str(a.get("region") or ""),
            activate=activate,
        )
        parsed = None
        try:
            parsed = json.loads(out) if out else None
        except Exception:
            pass
        outcome = summarize_import_outcome(parsed, out, err, rc)
        tag = "OK" if rc == 0 else "ERR"
        if rc != 0:
            failed += 1
        print(f"  [{tag}] {outcome:<10} {format_account_label(a)} [{aid}]")

    return 1 if failed else 0


def cmd_diff(real_home: Path, host: str) -> int:
    local_accounts, _ = fetch_local_accounts(real_home, with_usage=False)
    remote_accounts, _ = fetch_remote_accounts(host, with_usage=False)

    local_by_id = {str(a["id"]): a for a in local_accounts}
    remote_by_id = {str(a["id"]): a for a in remote_accounts}

    only_local = [a for aid, a in local_by_id.items() if aid not in remote_by_id]
    only_remote = [a for aid, a in remote_by_id.items() if aid not in local_by_id]
    both = [a for aid, a in local_by_id.items() if aid in remote_by_id]

    print(
        f"Local ({len(local_accounts)}) vs {host} ({len(remote_accounts)}): "
        f"{len(both)} shared, {len(only_local)} local-only, {len(only_remote)} remote-only\n"
    )

    if only_local:
        print(f"Only on LOCAL (push with `agy-sync {host} --missing`):")
        for a in only_local:
            print(f"  + {a.get('number', 0):02d}  {format_account_label(a)} [{a.get('id')}]")
        print()

    if only_remote:
        print(f"Only on {host} (pull with `agy-sync pull {host} <query>`):")
        for a in only_remote:
            print(f"  - {a.get('number', 0):02d}  {format_account_label(a)} [{a.get('id')}]")
        print()

    if not only_local and not only_remote:
        print("In sync! Both sides have the exact same set of accounts.")
    return 0


def print_help() -> None:
    print(
        f"""agy-sync v{__version__} - Sync agy-auth accounts between your local machine and SSH hosts

Usage:
  agy-sync <host> <account>...           Push one or more local accounts to <host>
  agy-sync <host> --all                  Push ALL local accounts to <host>
  agy-sync <host> --missing              Push only local accounts missing on <host>
  agy-sync <host>                        Interactive picker to push accounts to <host>
  agy-sync pull <host> <account>...      Pull account(s) from <host> to local agy-auth
  agy-sync pull <host> --all             Pull ALL accounts from <host> to local
  agy-sync diff <host>                   Compare local vs <host> accounts
  agy-sync list [host] [--usage]         List accounts locally or on <host>
  agy-sync hosts                         List SSH hosts defined in ~/.ssh/config
  agy-sync help | -h | --help            Show this help

Options:
  --all                                  Select all accounts
  --missing                              (push) Select only accounts not yet on <host>
  --alias <name>                         Set alias on destination (single account only;
                                         preserves source alias by default)
  --no-alias                             Do not carry over source alias
  --activate                             Also activate on destination (single account only)
  --dry-run                              Preview without exporting or transferring credentials
  --usage                                Include live quota info in `list`

Examples:
  agy-sync dev-box alice@example.com
  agy-sync dev-box work --alias work
  agy-sync dev-box 1 3 5                 Push accounts #01, #03, #05 to dev-box
  agy-sync dev-box --missing             Push all local accounts missing on dev-box
  agy-sync diff dev-box                  Compare local vs dev-box accounts
  agy-sync list dev-box                  List accounts stored on dev-box
  agy-sync pull dev-box personal         Pull `personal` from dev-box to local
"""
    )


def parse_args_from_file_or_argv(raw_argv: List[str]) -> List[str]:
    if len(raw_argv) >= 2 and raw_argv[0] == "--args-file":
        p = Path(raw_argv[1])
        txt = p.read_text(encoding="utf-8-sig").strip()
        if not txt:
            return []
        parsed = json.loads(txt)
        if isinstance(parsed, list):
            return [str(x) for x in parsed]
        if isinstance(parsed, str):
            return [parsed]
        return []
    if raw_argv and raw_argv[0] == "--":
        return raw_argv[1:]
    return raw_argv


def main(raw_argv: List[str]) -> int:
    _configure_stdio()
    argv = parse_args_from_file_or_argv(raw_argv)
    real_home = get_real_home()

    if not argv or argv[0] in ("-h", "--help", "help"):
        print_help()
        return 0
    if argv[0] in ("-V", "--version"):
        print(f"agy-sync {__version__}")
        return 0

    sub = argv[0].lower()

    if sub == "hosts":
        hosts = list_ssh_hosts(real_home)
        if not hosts:
            print("No SSH hosts found in ~/.ssh/config.")
            return 0
        print("SSH hosts in ~/.ssh/config:")
        for h in hosts:
            print(f"  {h}")
        return 0

    if sub in ("list", "ls"):
        with_usage = "--usage" in argv[1:]
        pos = [x for x in argv[1:] if not x.startswith("-")]
        if pos:
            host = pos[0]
            accts, _ = fetch_remote_accounts(host, with_usage=with_usage)
            print(f"Accounts on {host} ({len(accts)}):\n")
            print_accounts_table(accts, show_usage=with_usage)
        else:
            accts, _ = fetch_local_accounts(real_home, with_usage=with_usage)
            print(f"Local accounts ({len(accts)}):\n")
            print_accounts_table(accts, show_usage=with_usage)
        return 0

    if sub == "diff":
        if len(argv) < 2:
            raise RuntimeError("Usage: agy-sync diff <host>")
        return cmd_diff(real_home, argv[1])

    is_pull = sub == "pull"
    rest = argv[1:] if (is_pull or sub == "push") else argv

    if not rest:
        print_help()
        return 2

    sync_all = False
    sync_missing = False
    alias_override = ""
    no_alias = False
    activate = False
    dry_run = False
    positionals: List[str] = []

    i = 0
    while i < len(rest):
        tok = rest[i]
        if tok == "--all":
            sync_all = True
            i += 1
        elif tok == "--missing":
            sync_missing = True
            i += 1
        elif tok == "--no-alias":
            no_alias = True
            i += 1
        elif tok == "--activate":
            activate = True
            i += 1
        elif tok == "--dry-run":
            dry_run = True
            i += 1
        elif tok == "--alias" and i + 1 < len(rest):
            alias_override = rest[i + 1]
            i += 2
        elif tok.startswith("--alias="):
            alias_override = tok.split("=", 1)[1]
            i += 1
        elif tok in ("-h", "--help"):
            print_help()
            return 0
        elif tok.startswith("-"):
            raise RuntimeError(f"Unknown option: {tok}")
        else:
            positionals.append(tok)
            i += 1

    if not positionals:
        raise RuntimeError("Missing SSH host. Example: agy-sync dev-box alice@example.com")

    host = positionals[0]
    queries = positionals[1:]

    if is_pull:
        if sync_missing:
            raise RuntimeError("--missing is only supported for push.")
        return cmd_pull(
            real_home=real_home,
            host=host,
            queries=queries,
            pull_all=sync_all,
            alias_override=alias_override,
            no_alias=no_alias,
            activate=activate,
            dry_run=dry_run,
        )

    return cmd_push(
        real_home=real_home,
        host=host,
        queries=queries,
        sync_all=sync_all,
        sync_missing=sync_missing,
        alias_override=alias_override,
        no_alias=no_alias,
        activate=activate,
        dry_run=dry_run,
    )


def cli() -> None:
    try:
        sys.exit(main(sys.argv[1:]))
    except RuntimeError as exc:
        sys.stderr.write(f"[agy-sync] Error: {exc}\n")
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)
