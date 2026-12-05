# agy-sync

**通过 SSH 在本机与远程服务器之间安全同步 [`agy-auth`](https://github.com/fikrilal/agy-auth) 账号——支持推送、拉取、差异对比与增量补齐，全程零明文残留，且不干扰远端已激活账号和正在运行的 `agy` 会话。**

[English](./README.md) | 简体中文

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](#安装方式)
[![Platform: Windows | macOS | Linux](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-0078D6.svg)](#安装方式)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](./LICENSE)

---

## 为什么需要 `agy-sync`？

很多人在本地电脑上用浏览器登录好多个 Antigravity CLI（`agy`）账号后，希望把它们同步到无界面的 Linux / GPU 远程服务器：

- **不用在每台服务器上反复粘贴 OAuth 授权码**：本机 `agy-auth login` 登录一次，一条命令同步到任意 SSH 服务器。
- **告别跨终端转义地狱**：在 Windows PowerShell 5.1 / 7、CMD、Git Bash、macOS 和 Linux 下行为完全一致，不用手拼 SSH 引号与 `scp`。
- **全程零明文残留**：本机导出到临时目录并在 `finally` 中彻底销毁；凭据仅通过 SSH `stdin` 管道加密传输（绝不出现在进程 `argv` / `ps` 中）；远端写入 `0700`/`0600` 临时目录，导入完成后立即删除。
- **自动保留别名与 GCP 配置**：默认一并同步原账号的 `alias` 及 GCP Pay-As-You-Go 的 `--project` / `--region`。
- **默认无侵入**：仅导入到远端 `agy-auth` 账号库，**不会切换远端当前激活账号**，也不影响远端正在运行的 `agy` 会话（除非显式传入 `--activate`）。
- **零第三方依赖**：纯 Python 3.10+ 标准库实现。

---

## 环境要求

- **本机**：Python 3.10+、`ssh`、[`@fikrilal/agy-auth`](https://github.com/fikrilal/agy-auth)
- **远程 SSH 主机**：已安装 `python3` 与 [`@fikrilal/agy-auth`](https://github.com/fikrilal/agy-auth)（位于 `~/.local/bin` 或 `PATH` 中）

---

## 安装方式

### 方式一：通过 `uv` / `pipx` / `pip` 安装（推荐）

```bash
# uv（推荐，最快）
uv tool install git+https://github.com/Bowen-0x00/agy-sync.git

# 或 pipx
pipx install git+https://github.com/Bowen-0x00/agy-sync.git

# 或 pip
pip install --user git+https://github.com/Bowen-0x00/agy-sync.git
```

### 方式二：零依赖一键脚本安装（无需 `pip` / `uv`）

**macOS / Linux / Git Bash：**

```bash
curl -fsSL https://raw.githubusercontent.com/Bowen-0x00/agy-sync/main/scripts/install.sh | bash
```

**Windows（PowerShell 5.1 / PowerShell 7+）：**

```powershell
irm https://raw.githubusercontent.com/Bowen-0x00/agy-sync/main/scripts/install.ps1 | iex
```

验证安装：

```bash
agy-sync --help
```

---

## 使用示例

```bash
# 推送单个本地账号到指定 SSH 主机（支持邮箱 / 别名 / 序号 / ID 前缀 / 子串）
agy-sync dev-box alice@example.com
agy-sync dev-box work
agy-sync dev-box alice --alias alice-work

# 一次推送多个账号
agy-sync dev-box 1 3 5

# 只增量补齐远端缺失的本地账号（最常用）
agy-sync dev-box --missing
agy-sync dev-box --missing --dry-run    # 先预览，不实际传输

# 推送本地全部账号到远端
agy-sync dev-box --all

# 不指定账号：进入交互式选择界面
agy-sync dev-box

# 对比本机与远端的账号差异
agy-sync diff dev-box

# 查看本机或远端账号列表（加 --usage 查看实时配额）
agy-sync list
agy-sync list dev-box
agy-sync list dev-box --usage

# 列出 ~/.ssh/config 中配置的所有 SSH 主机别名
agy-sync hosts

# 反向同步：从远程服务器拉取账号回本机
agy-sync pull dev-box personal
agy-sync pull dev-box --all
```

### 参数说明

| 参数 | 说明 |
| --- | --- |
| `--all` | 选择源端全部账号 |
| `--missing` | *（仅 push）* 仅同步本地存在但目标主机尚缺失的账号 |
| `--alias <name>` | 指定目标端别名（仅单账号同步有效；默认自动保留源端别名） |
| `--no-alias` | 不沿用源端别名 |
| `--activate` | 导入同时设为目标端当前激活账号（仅单账号同步有效） |
| `--dry-run` | 仅预览待同步清单，不导出也不传输凭据 |
| `--usage` | 在 `agy-sync list` 中附带在线配额信息 |

---

## 安全机制

1. 本地导出的明文凭据仅存于临时目录（POSIX 下权限 `0700`），并在 `finally` 中无条件清理。
2. 凭据全程经由 SSH 加密通道的 `stdin` 传输，绝不写入命令行参数，防止被远端 `ps` 窥探。
3. 远端在 `0700` 临时目录下以 `0600` 权限落盘后立即调用 `agy-auth import`，并在远端 `finally` 中彻底删除。

---

## 配套工具

- **[`agy-as`](https://github.com/Bowen-0x00/agy-as)** — 用任意 `agy-auth` 账号并发启动 `agy`，共享完整历史对话（`-c` / `-r` / `/resume`）且不修改系统 Keyring。推荐工作流：本地用 `agy-sync` 把账号同步到服务器，再在服务器上用 `agy-as` 按任务分配账号并行跑！
- **[`@fikrilal/agy-auth`](https://github.com/fikrilal/agy-auth)** — `agy` 多账号管理、OAuth 登录与配额查询后端（前置依赖）。
- **[`agy-session-statusline`](https://github.com/Bowen-0x00/agy-session-statusline)** — 零依赖 `agy` 状态栏插件，显示当前会话 ID 与 transcript 路径。
- **[`agy-skills`](https://github.com/Bowen-0x00/agy-skills)** — 检查、搜索与管理 Antigravity Agent Skills。
- **[`agy-node-check`](https://github.com/Bowen-0x00/agy-node-check)** — Windows 下用真实 `agy` 请求测速筛选 Clash Verge Rev 节点并配置分流。

---

## 开源协议

[MIT](./LICENSE)
