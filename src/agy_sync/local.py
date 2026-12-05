"""Local agy-auth helpers, account query resolution, and ~/.ssh/config parsing."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def get_real_home() -> Path:
    env_order = (
        ("AGY_AS_REAL_HOME", "USERPROFILE", "HOME")
        if os.name == "nt"
        else ("AGY_AS_REAL_HOME", "HOME", "USERPROFILE")
    )
    for var in env_order:
        val = os.environ.get(var, "").strip()
        if val:
            return Path(val)
    return Path.home()


def find_agy_auth() -> str:
    override = os.environ.get("AGY_SYNC_AGY_AUTH_PATH", "").strip()
    if override and Path(override).is_file():
        return override

    found = shutil.which("agy-auth")
    if found:
        return found

    home = get_real_home()
    candidates = [
        home / ".local" / "bin" / "agy-auth",
        home / ".npm-global" / "bin" / "agy-auth",
        Path("/opt/homebrew/bin/agy-auth"),
        Path("/usr/local/bin/agy-auth"),
    ]
    appdata = os.environ.get("APPDATA", "")
    if appdata:
        candidates.extend(
            [
                Path(appdata) / "npm" / "agy-auth.cmd",
                Path(appdata) / "npm" / "agy-auth.exe",
            ]
        )

    for cand in candidates:
        if cand.is_file():
            return str(cand)

    raise RuntimeError(
        "Could not find 'agy-auth' on PATH. "
        "Install it with: npm install -g @fikrilal/agy-auth"
    )


def run_local_agy_auth(args: List[str], real_home: Path) -> subprocess.CompletedProcess:
    exe = find_agy_auth()
    env = os.environ.copy()
    env["AGY_AUTH_NO_UPDATE_CHECK"] = "1"
    if os.name == "nt":
        env["USERPROFILE"] = str(real_home)
    env["HOME"] = str(real_home)
    return subprocess.run(
        [exe, *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )


def fetch_local_accounts(
    real_home: Path, with_usage: bool = False
) -> Tuple[List[Dict[str, Any]], Optional[Dict[str, Any]]]:
    cmd = ["list", "--json"]
    if not with_usage:
        cmd.append("--no-usage")
    res = run_local_agy_auth(cmd, real_home)
    if res.returncode != 0:
        raise RuntimeError(
            f"Local agy-auth list failed: {res.stderr.strip() or res.stdout.strip()}"
        )
    payload = json.loads(res.stdout)
    if payload.get("error"):
        err = payload["error"]
        raise RuntimeError(
            f"Local agy-auth error ({err.get('code')}): {err.get('message')}"
        )
    data = payload.get("data", {})
    return data.get("accounts", []), data.get("current")


def export_local_credential_str(account_id: str, real_home: Path) -> str:
    tmp_dir = Path(tempfile.mkdtemp(prefix="agy_sync_exp_"))
    if os.name != "nt":
        try:
            os.chmod(tmp_dir, 0o700)
        except OSError:
            pass
    try:
        res = run_local_agy_auth(
            ["export", "--json", "--dir", str(tmp_dir), account_id], real_home
        )
        if res.returncode != 0:
            raise RuntimeError(
                f"Export failed for {account_id}: {res.stderr.strip() or res.stdout.strip()}"
            )
        files = sorted(tmp_dir.glob("*.json"))
        if len(files) != 1:
            raise RuntimeError(
                f"Expected 1 exported file for {account_id}, got {len(files)}"
            )
        return files[0].read_text(encoding="utf-8")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def import_local_credential(
    cred_json: str,
    real_home: Path,
    alias: str = "",
    auth_method: str = "consumer",
    project_id: str = "",
    region: str = "",
    activate: bool = False,
) -> Tuple[int, str, str]:
    tmp_dir = Path(tempfile.mkdtemp(prefix="agy_sync_imp_"))
    if os.name != "nt":
        try:
            os.chmod(tmp_dir, 0o700)
        except OSError:
            pass
    try:
        fpath = tmp_dir / "cred.json"
        if os.name != "nt":
            fd = os.open(str(fpath), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(cred_json)
        else:
            fpath.write_text(cred_json, encoding="utf-8")

        cmd = ["import", str(fpath), "--json"]
        if alias:
            cmd.extend(["--alias", alias])
        if auth_method.lower() == "gcp" and project_id:
            cmd.extend(["--gcp", "--project", project_id])
            if region:
                cmd.extend(["--region", region])
        if activate:
            cmd.append("--activate")
        res = run_local_agy_auth(cmd, real_home)
        return res.returncode, res.stdout.strip(), res.stderr.strip()
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def resolve_account(
    accounts: List[Dict[str, Any]], query: str
) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]]]:
    """Resolve an account query using agy-auth's precedence rules."""
    q = query.strip()
    q_low = q.lower()
    if not q:
        return None, []

    if q.isdigit():
        num = int(q)
        m = [a for a in accounts if a.get("number") == num]
        if len(m) == 1:
            return m[0], m

    for matcher in (
        lambda a: str(a.get("id", "")).lower() == q_low,
        lambda a: a.get("alias") == q,
        lambda a: bool(a.get("alias")) and str(a.get("alias", "")).lower() == q_low,
        lambda a: bool(a.get("project_id")) and str(a.get("project_id", "")).lower() == q_low,
        lambda a: str(a.get("email", "")).lower() == q_low,
        lambda a: str(a.get("id", "")).lower().startswith(q_low),
        lambda a: any(
            q_low in str(a.get(k) or "").lower()
            for k in ("alias", "email", "id", "project_id")
            if a.get(k)
        ),
    ):
        m = [a for a in accounts if matcher(a)]
        if len(m) == 1:
            return m[0], m
        if len(m) > 1:
            return None, m

    return None, []


def format_account_label(acct: Dict[str, Any]) -> str:
    alias = acct.get("alias") or ""
    email = acct.get("email") or acct.get("id") or "unknown"
    project = acct.get("project_id") or ""
    parts = []
    if alias and alias.lower() != email.lower():
        parts.append(f"{alias} ({email})")
    else:
        parts.append(email)
    if project:
        parts.append(f"[gcp:{project}]")
    return " ".join(parts)


def format_quota_brief(acct: Dict[str, Any]) -> str:
    plan = acct.get("plan") or "-"
    usage = acct.get("usage")
    if isinstance(usage, dict):
        fh = usage.get("five_hour") or {}
        wk = usage.get("weekly") or {}
        fh_pct = f"{fh['remaining_percent']}%" if "remaining_percent" in fh else "-"
        wk_pct = f"{wk['remaining_percent']}%" if "remaining_percent" in wk else "-"
        return f"{plan:<6} 5h:{fh_pct:<4} wk:{wk_pct:<4}"
    err = acct.get("usage_error")
    if err:
        return f"{plan:<6} ({err})"
    return f"{plan:<6}"


def list_ssh_hosts(real_home: Path) -> List[str]:
    """Parse explicit Host aliases from ~/.ssh/config (ignoring wildcards)."""
    cfg = real_home / ".ssh" / "config"
    if not cfg.is_file():
        return []
    hosts: List[str] = []
    seen = set()
    for line in cfg.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        m = re.match(r"(?i)^Host\s+(.+)$", s)
        if m:
            for tok in m.group(1).split():
                if "*" in tok or "?" in tok or tok.startswith("!"):
                    continue
                if tok not in seen:
                    seen.add(tok)
                    hosts.append(tok)
    return hosts


def parse_multi_selection(raw: str, accounts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    chosen: List[Dict[str, Any]] = []
    seen = set()
    for tok in re.split(r"[\s,]+", raw.strip()):
        if not tok:
            continue
        if tok.lower() == "all":
            return list(accounts)
        match, cands = resolve_account(accounts, tok)
        if match:
            if match["id"] not in seen:
                seen.add(match["id"])
                chosen.append(match)
        elif cands:
            raise RuntimeError(
                f"Ambiguous selection '{tok}': "
                + ", ".join(format_account_label(c) for c in cands)
            )
        else:
            raise RuntimeError(f"No account matched '{tok}'")
    return chosen


def resolve_queries(accounts: List[Dict[str, Any]], queries: List[str]) -> List[Dict[str, Any]]:
    selected: List[Dict[str, Any]] = []
    seen = set()
    for q in queries:
        match, cands = resolve_account(accounts, q)
        if match:
            if match["id"] not in seen:
                seen.add(match["id"])
                selected.append(match)
        elif cands:
            lines = [f"Ambiguous account query '{q}'. Candidates:"]
            for c in cands:
                lines.append(
                    f"  {c.get('number', 0):02d}  {format_account_label(c)} [{c.get('id')}]"
                )
            raise RuntimeError("\n".join(lines))
        else:
            raise RuntimeError(
                f"Account '{q}' not found. Run `agy-sync list` to inspect accounts."
            )
    return selected


def summarize_import_outcome(
    parsed: Optional[Dict[str, Any]], stdout: str, stderr: str, rc: int
) -> str:
    if rc != 0:
        if isinstance(parsed, dict) and parsed.get("error"):
            err = parsed["error"]
            return f"FAILED ({err.get('code')}: {err.get('message')})"
        return f"FAILED (exit {rc}: {stderr or stdout})"
    if isinstance(parsed, dict):
        data = parsed.get("data") or {}
        files = data.get("files") or []
        if files and isinstance(files[0], dict):
            status = files[0].get("status") or "imported"
            return str(status)
        summary = data.get("summary") or {}
        if summary:
            for k in ("imported", "updated", "skipped"):
                if summary.get(k):
                    return k
    return "imported"
