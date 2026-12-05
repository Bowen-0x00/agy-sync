"""Unit tests for agy_sync.local."""

from pathlib import Path
import pytest

from agy_sync.local import (
    list_ssh_hosts,
    parse_multi_selection,
    resolve_account,
    resolve_queries,
    summarize_import_outcome,
)

SAMPLE = [
    {"number": 1, "id": "acct_1111aaaa00", "email": "alice@example.com", "alias": "work", "auth_method": "consumer"},
    {"number": 2, "id": "acct_2222bbbb00", "email": "bob@example.com", "alias": "personal", "auth_method": "consumer"},
    {"number": 3, "id": "acct_3333cccc00", "email": "charlie@example.com", "auth_method": "gcp", "project_id": "gcp-alpha", "region": "global"},
]


def test_resolve_account_variants():
    assert resolve_account(SAMPLE, "1")[0]["id"] == "acct_1111aaaa00"
    assert resolve_account(SAMPLE, "personal")[0]["id"] == "acct_2222bbbb00"
    assert resolve_account(SAMPLE, "gcp-alpha")[0]["id"] == "acct_3333cccc00"
    assert resolve_account(SAMPLE, "charlie@example.com")[0]["id"] == "acct_3333cccc00"
    assert resolve_account(SAMPLE, "acct_2222")[0]["id"] == "acct_2222bbbb00"


def test_parse_multi_selection_deduplicates_and_supports_all():
    picked = parse_multi_selection("1, work, 2", SAMPLE)
    assert [a["id"] for a in picked] == ["acct_1111aaaa00", "acct_2222bbbb00"]
    assert len(parse_multi_selection("all", SAMPLE)) == 3


def test_resolve_queries_unknown_raises():
    with pytest.raises(RuntimeError):
        resolve_queries(SAMPLE, ["nonexistent"])


def test_list_ssh_hosts_ignores_wildcards_and_comments(tmp_path: Path):
    ssh_dir = tmp_path / ".ssh"
    ssh_dir.mkdir()
    (ssh_dir / "config").write_text(
        """
# Commented host
# Host ignored-host
Host dev-box gpu-server
  HostName 10.0.0.10

Host *
  ServerAliveInterval 30

Host !excluded prod-bastion
  HostName 10.0.0.20
""",
        encoding="utf-8",
    )
    assert list_ssh_hosts(tmp_path) == ["dev-box", "gpu-server", "prod-bastion"]


def test_summarize_import_outcome():
    assert summarize_import_outcome({"data": {"files": [{"status": "updated"}]}}, "", "", 0) == "updated"
    assert summarize_import_outcome({"data": {"summary": {"imported": 1}}}, "", "", 0) == "imported"
    assert "FAILED" in summarize_import_outcome({"error": {"code": "bad", "message": "oops"}}, "", "", 1)
