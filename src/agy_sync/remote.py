"""SSH stdin transport and remote Python helpers for agy-sync."""

from __future__ import annotations

import base64
import json
import shutil
import subprocess
from typing import Any, Dict, List, Optional, Tuple


REMOTE_IMPORT_PY = r"""
import json, os, shutil, subprocess, sys, tempfile

def find_agy_auth():
    p = shutil.which("agy-auth")
    if p:
        return p
    for cand in (
        os.path.expanduser("~/.local/bin/agy-auth"),
        os.path.expanduser("~/.npm-global/bin/agy-auth"),
        "/opt/homebrew/bin/agy-auth",
        "/usr/local/bin/agy-auth",
    ):
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    raise RuntimeError("agy-auth not found on remote host PATH")

payload = json.loads(sys.stdin.read())
items = payload.get("items", [])
agy_auth = find_agy_auth()
env = os.environ.copy()
env["AGY_AUTH_NO_UPDATE_CHECK"] = "1"

tmp_dir = tempfile.mkdtemp(prefix="agy_sync_")
os.chmod(tmp_dir, 0o700)
results = []
try:
    for idx, item in enumerate(items):
        fpath = os.path.join(tmp_dir, f"cred_{idx}.json")
        fd = os.open(fpath, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(item["credential_json"])
        cmd = [agy_auth, "import", fpath, "--json"]
        alias = (item.get("alias") or "").strip()
        if alias:
            cmd.extend(["--alias", alias])
        if (item.get("auth_method") or "").lower() == "gcp":
            proj = (item.get("project_id") or "").strip()
            if proj:
                cmd.extend(["--gcp", "--project", proj])
                reg = (item.get("region") or "").strip()
                if reg:
                    cmd.extend(["--region", reg])
        if item.get("activate"):
            cmd.append("--activate")

        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        entry = {
            "id": item.get("id"),
            "email": item.get("email"),
            "alias": alias,
            "returncode": res.returncode,
            "stdout": res.stdout.strip(),
            "stderr": res.stderr.strip(),
        }
        try:
            entry["parsed"] = json.loads(res.stdout) if res.stdout.strip() else None
        except Exception:
            entry["parsed"] = None
        results.append(entry)
        try:
            os.unlink(fpath)
        except OSError:
            pass
finally:
    shutil.rmtree(tmp_dir, ignore_errors=True)

sys.stdout.write(json.dumps({"ok": True, "results": results}, ensure_ascii=False))
""".strip()

REMOTE_LIST_PY = r"""
import json, os, shutil, subprocess, sys

def find_agy_auth():
    p = shutil.which("agy-auth")
    if p:
        return p
    for cand in (
        os.path.expanduser("~/.local/bin/agy-auth"),
        os.path.expanduser("~/.npm-global/bin/agy-auth"),
        "/opt/homebrew/bin/agy-auth",
        "/usr/local/bin/agy-auth",
    ):
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    raise RuntimeError("agy-auth not found on remote host PATH")

req = json.loads(sys.stdin.read() or "{}")
agy_auth = find_agy_auth()
env = os.environ.copy()
env["AGY_AUTH_NO_UPDATE_CHECK"] = "1"
cmd = [agy_auth, "list", "--json"]
if not req.get("with_usage", False):
    cmd.append("--no-usage")
res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
sys.stdout.write(json.dumps({
    "returncode": res.returncode,
    "stdout": res.stdout,
    "stderr": res.stderr,
}, ensure_ascii=False))
""".strip()

REMOTE_EXPORT_PY = r"""
import glob, json, os, shutil, subprocess, sys, tempfile

def find_agy_auth():
    p = shutil.which("agy-auth")
    if p:
        return p
    for cand in (
        os.path.expanduser("~/.local/bin/agy-auth"),
        os.path.expanduser("~/.npm-global/bin/agy-auth"),
        "/opt/homebrew/bin/agy-auth",
        "/usr/local/bin/agy-auth",
    ):
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    raise RuntimeError("agy-auth not found on remote host PATH")

req = json.loads(sys.stdin.read())
ids = req.get("ids", [])
agy_auth = find_agy_auth()
env = os.environ.copy()
env["AGY_AUTH_NO_UPDATE_CHECK"] = "1"

exported = []
for acct_id in ids:
    tmp_dir = tempfile.mkdtemp(prefix="agy_sync_exp_")
    os.chmod(tmp_dir, 0o700)
    try:
        res = subprocess.run(
            [agy_auth, "export", "--json", "--dir", tmp_dir, acct_id],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env
        )
        if res.returncode != 0:
            exported.append({"id": acct_id, "ok": False, "error": res.stderr.strip() or res.stdout.strip()})
            continue
        files = sorted(glob.glob(os.path.join(tmp_dir, "*.json")))
        if len(files) != 1:
            exported.append({"id": acct_id, "ok": False, "error": f"expected 1 exported file, got {len(files)}"})
            continue
        with open(files[0], "r", encoding="utf-8") as f:
            raw = f.read()
        exported.append({"id": acct_id, "ok": True, "credential_json": raw})
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

sys.stdout.write(json.dumps({"ok": True, "exported": exported}, ensure_ascii=False))
""".strip()


def find_ssh() -> str:
    found = shutil.which("ssh")
    if found:
        return found
    raise RuntimeError("Could not find 'ssh' executable on PATH.")


def run_remote_python(
    host: str,
    script_source: str,
    stdin_obj: Any,
    timeout: float = 60.0,
) -> Dict[str, Any]:
    """Execute a base64-encoded Python helper over SSH, passing payload strictly via stdin."""
    ssh_exe = find_ssh()
    b64 = base64.b64encode(script_source.encode("utf-8")).decode("ascii")
    remote_cmd = (
        'export PATH="$HOME/.local/bin:$HOME/.npm-global/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"; '
        f'python3 -c "import base64;exec(base64.b64decode(\'{b64}\'))"'
    )
    payload = json.dumps(stdin_obj, ensure_ascii=False).encode("utf-8")
    res = subprocess.run(
        [ssh_exe, "-x", "-T", "-o", "ConnectTimeout=15", host, remote_cmd],
        input=payload,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
    )
    stdout_text = res.stdout.decode("utf-8", errors="replace").strip()
    stderr_text = res.stderr.decode("utf-8", errors="replace").strip()
    if res.returncode != 0:
        detail = stderr_text or stdout_text or f"exit code {res.returncode}"
        raise RuntimeError(f"SSH command on '{host}' failed: {detail}")
    if not stdout_text:
        raise RuntimeError(f"Empty response from '{host}' (stderr: {stderr_text})")
    try:
        return json.loads(stdout_text)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"Invalid JSON from '{host}': {exc}\n"
            f"stdout: {stdout_text[:300]}\nstderr: {stderr_text[:300]}"
        ) from exc


def fetch_remote_accounts(
    host: str, with_usage: bool = False
) -> Tuple[List[Dict[str, Any]], Optional[Dict[str, Any]]]:
    wrap = run_remote_python(host, REMOTE_LIST_PY, {"with_usage": with_usage})
    if wrap.get("returncode", 1) != 0:
        raise RuntimeError(
            f"Remote agy-auth list on '{host}' failed: {wrap.get('stderr') or wrap.get('stdout')}"
        )
    payload = json.loads(wrap["stdout"])
    if payload.get("error"):
        err = payload["error"]
        raise RuntimeError(
            f"Remote agy-auth error ({err.get('code')}): {err.get('message')}"
        )
    data = payload.get("data", {})
    return data.get("accounts", []), data.get("current")
