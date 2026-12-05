# agy-sync

**Securely push, pull, and diff [`agy-auth`](https://github.com/fikrilal/agy-auth) accounts between your local machine and remote SSH servers—with zero plaintext residue and zero disruption to remote running `agy` sessions.**

English | [简体中文](./README.zh-CN.md)

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](#installation)
[![Platform: Windows | macOS | Linux](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-0078D6.svg)](#installation)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](./LICENSE)

---

## Why `agy-sync`?

If you sign into Google Antigravity CLI (`agy`) accounts locally with a browser and want those accounts available on headless Linux / GPU / remote SSH servers:

- **No manual OAuth code copy-paste on every server**: Sign in once on your laptop with `agy-auth login`, then push to any SSH host in one command.
- **No shell-quoting nightmares**: Works identically from Windows PowerShell 5.1, PowerShell 7, CMD, Git Bash, macOS, and Linux.
- **Zero plaintext files left behind**: Exports locally to a temporary directory wiped in `finally`, streams credentials strictly over SSH `stdin` (never in command-line arguments visible in `ps`), imports inside a `0700` / `0600` remote temp directory, and deletes it immediately.
- **Preserves aliases & GCP settings**: Automatically carries over your account alias and GCP Pay-As-You-Go `--project` / `--region` metadata.
- **Non-intrusive by default**: Imports into the remote `agy-auth` registry **without** changing the remote active account or disturbing running `agy` sessions (unless you explicitly pass `--activate`).
- **Zero external dependencies**: Pure Python 3.10+ standard library.

---

## Prerequisites

- **Local machine**: Python 3.10+, `ssh`, and [`@fikrilal/agy-auth`](https://github.com/fikrilal/agy-auth)
- **Remote SSH host**: `python3` and [`@fikrilal/agy-auth`](https://github.com/fikrilal/agy-auth) installed (e.g. `~/.local/bin/agy-auth` or on `PATH`)

---

## Installation

### Option 1: Install via `uv`, `pipx`, or `pip` (Recommended)

```bash
# uv (fastest)
uv tool install git+https://github.com/Bowen-0x00/agy-sync.git

# or pipx
pipx install git+https://github.com/Bowen-0x00/agy-sync.git

# or pip
pip install --user git+https://github.com/Bowen-0x00/agy-sync.git
```

### Option 2: Standalone One-Line Installer (No `pip` / `uv` required)

**macOS / Linux / Git Bash:**

```bash
curl -fsSL https://raw.githubusercontent.com/Bowen-0x00/agy-sync/main/scripts/install.sh | bash
```

**Windows (PowerShell 5.1 / PowerShell 7+):**

```powershell
irm https://raw.githubusercontent.com/Bowen-0x00/agy-sync/main/scripts/install.ps1 | iex
```

Verify installation:

```bash
agy-sync --help
```

---

## Usage

```bash
# Push a single account (by email, alias, row number, ID prefix, or substring)
agy-sync dev-box alice@example.com
agy-sync dev-box work
agy-sync dev-box alice --alias alice-work

# Push multiple accounts at once
agy-sync dev-box 1 3 5

# Push ONLY accounts that are missing on the remote server
agy-sync dev-box --missing
agy-sync dev-box --missing --dry-run    # preview first

# Push ALL local accounts to the remote server
agy-sync dev-box --all

# Interactive account picker
agy-sync dev-box

# Compare local vs remote accounts
agy-sync diff dev-box

# List accounts locally or on a remote host (add --usage for live quota)
agy-sync list
agy-sync list dev-box
agy-sync list dev-box --usage

# List SSH hosts configured in ~/.ssh/config
agy-sync hosts

# Reverse sync: pull account(s) from a remote host back to local
agy-sync pull dev-box personal
agy-sync pull dev-box --all
```

### Options

| Flag | Description |
| --- | --- |
| `--all` | Select all accounts on the source side |
| `--missing` | *(push only)* Select only local accounts not already present on `<host>` |
| `--alias <name>` | Override alias on the destination (single account only; source alias is preserved by default) |
| `--no-alias` | Do not carry over the source alias |
| `--activate` | Also activate the imported account on the destination (single account only) |
| `--dry-run` | Preview selected accounts without exporting or transferring credentials |
| `--usage` | Show live plan and 5h/weekly quota in `agy-sync list` |

---

## Security Model

1. Local credentials are exported into an ephemeral temp directory (`0700` on POSIX) and immediately deleted in a `finally` block.
2. Credentials travel exclusively over encrypted SSH `stdin`—never embedded in shell strings or process command-line arguments (`argv`).
3. On the remote host, files are written with `0600` permissions inside a `0700` temporary directory, imported via `agy-auth import`, and deleted immediately in a remote `finally` block.

---

## Companion Tools

- **[`agy-as`](https://github.com/Bowen-0x00/agy-as)** — Launch `agy` with any `agy-auth` account in parallel while sharing full conversation history (`-c` / `-r` / `/resume`) and leaving your OS keyring untouched. Push accounts with `agy-sync`, then run them side by side with `agy-as`!
- **[`@fikrilal/agy-auth`](https://github.com/fikrilal/agy-auth)** — Multi-account registry, OAuth login, and quota viewer for `agy` (required backend).
- **[`agy-session-statusline`](https://github.com/Bowen-0x00/agy-session-statusline)** — Zero-dependency `agy` status line plugin showing session ID and transcript path.
- **[`agy-skills`](https://github.com/Bowen-0x00/agy-skills)** — Inspect, search, and manage Agent Skills for Antigravity.
- **[`agy-node-check`](https://github.com/Bowen-0x00/agy-node-check)** — Benchmark Clash Verge Rev proxy nodes with real `agy` requests on Windows.

---

## License

[MIT](./LICENSE)
