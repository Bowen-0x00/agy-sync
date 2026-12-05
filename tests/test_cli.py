"""Unit tests for agy_sync.cli workflows with mocked SSH / agy-auth."""

from pathlib import Path
import pytest

from agy_sync import cli as sync_cli


LOCAL_ACCOUNTS = [
    {"number": 1, "id": "acct_aaa1110000", "email": "alice@example.com", "alias": "work", "auth_method": "consumer", "active": True},
    {"number": 2, "id": "acct_bbb2220000", "email": "bob@example.com", "alias": "personal", "auth_method": "consumer", "active": False},
    {"number": 3, "id": "acct_ccc3330000", "email": "carol@example.com", "auth_method": "consumer", "active": False},
]

REMOTE_ACCOUNTS = [
    {"number": 1, "id": "acct_aaa1110000", "email": "alice@example.com", "alias": "work", "auth_method": "consumer", "active": True},
]


def test_compute_missing_accounts():
    missing = sync_cli.compute_missing_accounts(LOCAL_ACCOUNTS, REMOTE_ACCOUNTS)
    assert [a["id"] for a in missing] == ["acct_bbb2220000", "acct_ccc3330000"]


def test_push_missing_dry_run(monkeypatch, capsys, tmp_path: Path):
    monkeypatch.setattr(sync_cli, "fetch_local_accounts", lambda home, with_usage=False: (LOCAL_ACCOUNTS, LOCAL_ACCOUNTS[0]))
    monkeypatch.setattr(sync_cli, "fetch_remote_accounts", lambda host, with_usage=False: (REMOTE_ACCOUNTS, REMOTE_ACCOUNTS[0]))

    rc = sync_cli.cmd_push(
        real_home=tmp_path,
        host="dev-box",
        queries=[],
        sync_all=False,
        sync_missing=True,
        alias_override="",
        no_alias=False,
        activate=False,
        dry_run=True,
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "Would sync 2 account(s) to dev-box" in out
    assert "bob@example.com" in out
    assert "carol@example.com" in out
    assert "alice@example.com" not in out


def test_push_transfers_preserves_alias_and_calls_remote(monkeypatch, capsys, tmp_path: Path):
    monkeypatch.setattr(sync_cli, "fetch_local_accounts", lambda home, with_usage=False: (LOCAL_ACCOUNTS, LOCAL_ACCOUNTS[0]))
    monkeypatch.setattr(sync_cli, "export_local_credential_str", lambda aid, home: f'{{"id":"{aid}"}}')

    captured = {}

    def fake_remote(host, script, stdin_obj, timeout=60.0):
        captured["host"] = host
        captured["items"] = stdin_obj["items"]
        return {
            "ok": True,
            "results": [
                {
                    "id": item["id"],
                    "email": item["email"],
                    "alias": item["alias"],
                    "returncode": 0,
                    "stdout": '{"data":{"files":[{"status":"imported"}]}}',
                    "stderr": "",
                    "parsed": {"data": {"files": [{"status": "imported"}]}},
                }
                for item in stdin_obj["items"]
            ],
        }

    monkeypatch.setattr(sync_cli, "run_remote_python", fake_remote)

    rc = sync_cli.cmd_push(
        real_home=tmp_path,
        host="dev-box",
        queries=["personal"],
        sync_all=False,
        sync_missing=False,
        alias_override="",
        no_alias=False,
        activate=False,
        dry_run=False,
    )
    assert rc == 0
    assert captured["host"] == "dev-box"
    assert len(captured["items"]) == 1
    assert captured["items"][0]["alias"] == "personal"
    assert captured["items"][0]["activate"] is False
    assert "[OK] imported" in capsys.readouterr().out


def test_alias_rejected_for_multiple_accounts(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(sync_cli, "fetch_local_accounts", lambda home, with_usage=False: (LOCAL_ACCOUNTS, LOCAL_ACCOUNTS[0]))
    with pytest.raises(RuntimeError, match="--alias"):
        sync_cli.cmd_push(
            real_home=tmp_path,
            host="dev-box",
            queries=["1", "2"],
            sync_all=False,
            sync_missing=False,
            alias_override="dup",
            no_alias=False,
            activate=False,
            dry_run=True,
        )


def test_cmd_diff_output(monkeypatch, capsys, tmp_path: Path):
    monkeypatch.setattr(sync_cli, "fetch_local_accounts", lambda home, with_usage=False: (LOCAL_ACCOUNTS, LOCAL_ACCOUNTS[0]))
    monkeypatch.setattr(sync_cli, "fetch_remote_accounts", lambda host, with_usage=False: (REMOTE_ACCOUNTS, REMOTE_ACCOUNTS[0]))
    rc = sync_cli.cmd_diff(tmp_path, "dev-box")
    assert rc == 0
    out = capsys.readouterr().out
    assert "1 shared, 2 local-only, 0 remote-only" in out
