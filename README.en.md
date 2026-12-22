<div align="center">

# Claude Latch — Account Environment Guard

[中文](README.md) · [Documentation map (中文)](docs/README.md) · [Troubleshooting (中文)](docs/troubleshooting.md) · [Releases](https://github.com/huanfine/claude-latch/releases)

[![License: Commercial](https://img.shields.io/badge/License-Commercial-red.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-macOS%2013%2B-blue.svg)]()
[![Windows](https://img.shields.io/badge/Windows-Beta-lightgrey.svg)](windows/)
[![Linux](https://img.shields.io/badge/Linux-Beta-lightgrey.svg)](linux/)

<img src="assets/icon-256.png" width="128" alt="Claude Latch">

</div>

---

## What it is

Sixteen environment checks run before Claude starts. If a blocking check fails, Claude is never launched. Once you are cleared, a runtime watchdog watches the egress and stops Claude the moment it changes. Accounts switch by whole-directory snapshot (eight independent profiles, A–H) instead of repeated sign-ins.

The product is **Claude Latch**; its full name is **Claude Latch 账号环境守卫** (Account Environment Guard), which is also the desktop window title. The repository is `huanfine/claude-latch`; for upgrade compatibility, the CLI script `claude-switch.sh`, data directory `~/.claude-switcher/`, bundle ID, and build artifacts keep the `claude-switcher` / `ClaudeSwitcher` names. The CLI entry point is `~/.local/bin/claude-switch.sh`. The UI is a single-file SwiftUI app — no Xcode project, no third-party dependencies.

**Start here**: [Quick start](#quick-start) → [The 16 checks](#the-16-checks) → [Install](#install) → [Usage](#usage). For problems check the [troubleshooting guide (中文)](docs/troubleshooting.md); deep details live in the [documentation map (中文)](docs/README.md).

## Quick start

1. Download `*-macos-universal-full.dmg` from the [latest release](https://github.com/huanfine/claude-latch/releases/latest).
2. Drag **Claude Latch.app** into **Applications**, open it for the first time, and approve the one-time administrator prompt.
3. Wait for the 16 checks to finish. Click **一键修复** for fixable red items; network-dependent items (egress IP, ASN, IP purity, ecosystem reachability) require a different node.

If you cannot open the DMG, use `*-macos-universal-full.zip` and drag the app over in the same way. The full package embeds the core script, STUN probe, daemons, and installer — no Xcode or terminal setup is needed.

![Screenshot](docs/screenshot.png)

Light and dark variants: [docs/images/](docs/images/).

### What it guards, and what it does not

| | |
|---|---|
| **Blocks launch when** | the proxy is down, TUN is not capturing traffic, the egress country is wrong, the egress drifted, timezone or locale contradicts the IP, IPv6 bypasses the tunnel, DNS or WebRTC leaks, the bodyguard is offline, pinned rules are not loaded, the ecosystem is unreachable, or IP purity hits a proxy/VPN/Tor hard gate |
| **Keeps guarding after launch** | egress compared every 10s, full audit every 60s; Claude is stopped as soon as the protection layer confirms an outage |
| **Does not judge** | the quality of your line, an account's history, or Anthropic's server-side decisions. Checks only change this machine's configuration |
| **Does not guarantee** | "16 green" proves traffic went through the proxy at that moment — **not** that a dead proxy will not fall back to a direct connection. Only a `drill` proves that, recorded in the report's `fail_closed` field |

## The 16 checks

The 8 checks marked `*` can be disabled in Settings (see [Reduced protection](#reduced-protection-not-recommended)); the other 8 are mandatory. All 16 are enabled by default and take part in the launch gate; a disabled or downgraded check never counts as passed.

| # | Check | Criterion | If it fails |
|---|---|---|---|
| 01 | Proxy core | Proxy process is online and its config parses | Start the proxy client |
| 02 | TUN interface | TUN exists and owns the default route | Enable TUN / service mode |
| 03 | Egress IP | Egress country equals the target country | Switch node, or run `set-region` |
| 04 | IP consistency `*` | Current egress equals this instance's baseline | If permanently changed, `ip-baseline accept` |
| 05 | Timezone | System timezone and root watchdog target match | `fix` |
| 06 | Locale | System language / region matches the target | `fix` |
| 07 | IPv6 | v6 is off on every active network service | `fix` |
| 08 | DNS tunnel `*` | Client Fake-IP range hit + upstream resolver in target region | Check client fake-ip / DNS settings |
| 09 | WebRTC `*` | STUN cross-check reveals no real address | `fix` to switch to `reject`, or use a UDP-capable node |
| 10 | Bodyguard daemon | Root LaunchDaemon is online | `fix`; re-run the installer if still red |
| 11 | Pinned routing rules | First live kernel `/rules` entry is ours | `fix` (may restart the client once) |
| 12 | Client language `*` | Client UI language matches the target region | Change client language |
| 13 | ASN property `*` | Residential or acceptable network type | Switch line |
| 14 | IP purity `*` | Six sources + PTR; score and verdict are separate | Proxy/VPN/Tor and hosting sublease gates block launch; others warn. See [IP purity (中文)](docs/ip-purity.md) |
| 15 | Ecosystem reachability `*` | claude.ai / api.anthropic.com reachable | Fix network or switch node |
| 16 | DNS leak `*` | Clean upstream architecture + encrypted kernel resolution | `fix` (rewrites the managed DNS block in Merge.yaml) |

### The five verdicts

| Verdict | Meaning | Blocks launch | Counts as passed |
|---|---|---|---|
| `ok` | Measured and compliant | No | Yes |
| `warn` | Advisory, does not block launch | No | **Neither passed nor failed** |
| `skip` | User disabled this check | No | **Never** |
| `fail` | Measured and non-compliant | **Yes** | No |
| `config` | Environment layer is incomplete (proxy group / target country / timezone target missing) | **Yes** | No |

`config` counts as a blocker just like `fail`: "not configured" is not "fine". When `verdict` reviews a report with every check disabled, it returns `incomplete` rather than passed.

### Reduced protection (not recommended)

Settings allow disabling 8 optional checks: **04 IP consistency / 08 DNS tunnel / 09 WebRTC / 12 client language / 13 ASN property / 14 IP purity / 15 ecosystem reachability / 16 DNS leak**.

When disabled:

- the main window shows a persistent orange **防护已降级** banner;
- `check` appends `|防护降级:04,08,…` to its OK line;
- disabled checks are `skip` in reports and never count as passed by `verdict`.

### Stricter baseline

Promotes **ecosystem reachability** to a hard gate: when enabled, an unreachable claude.ai / api.anthropic.com blocks launch **even if "downgrade failures to warnings" is also on**. It is off by default.

### Egress baseline

**IP consistency asks whether the current egress equals this instance's fixed egress**, not how many egresses appeared in a rolling window. Bouncing elsewhere, getting cut off, and returning to the original fixed IP is normal usage and leaves no warning.

The first run records the current egress as baseline; later checks classify by egress type (one instance should not change egress within a week). To permanently change egress:

```bash
~/.local/bin/claude-switch.sh ip-baseline show     # current baseline and age
~/.local/bin/claude-switch.sh ip-baseline accept   # set current egress as the new baseline
```

> Kill-Switch is a **process-level emergency stop**, not a firewall-level fail-closed mechanism; a window exists between tunnel loss and process termination. See [SECURITY.md](SECURITY.md) for the full boundary.

## Key capabilities

- **One environment per slot**: switching A–H also swaps Claude Code's `~/.claude/` and `~/.claude.json`, so the desktop app and terminal never share a login. Snapshots use APFS copy-on-write clones; a `CLI` badge means the slot also holds terminal state. Switching is refused while `claude` runs in a terminal.
- **Claude Duet is managed, not a slot**: Duet is a separate app (bundle `com.anthropic.aibo.macOS`, executable `Aibo`) whose login state lives in a protected App Group container and cannot be archived into a slot. The tool only shows "Duet running", quits it before switching slots, and stops it with the bodyguard on proxy failure.
- **Slot-to-egress binding**: declare "this slot uses this line"; switching first changes the line and then the account. Binding outranks scan results. Use `node-scan` for a read-only scan and `node-apply` to apply the best node when gates allow.
- **Runtime watchdog**: after launch, samples egress every 10s and runs a full audit every 60s. **The protection layer decides trips by direct measurement** — TUN interface online, system proxy pointing at Clash, `now` chain pinned to the fixed node, node reachable in two kernel rounds, pinned rules active; any failure stops Claude immediately. Occasionally timing-out kernel API signals are confirmed over two rounds 2s apart. Egress sampling goes through the system proxy (the same path Claude uses): a failed probe retries once after 1s and a third time after 3s; a different IP trips immediately; three misses record evidence and defer to the protection layer. A failed full audit is retried once and stops Claude only when a hard check failed. Trips write `incidents.log` and notify via window banner, menu bar, and system notification. A separate drift watchdog tracks timezone and proxy settings.
- **How to read the UI**: the home ring shows **16/16** (passed / total); its color answers only "can I launch?". The weighted diagnostic score is never shown on the home screen. A lower score does not mean the app cannot launch — the same separation applies to IP purity score vs verdict.
- **Update channels**: core script tracks repo `main` + root `SHA256SUMS`; app tracks GitHub `latest` app-only zip + `SHA256SUMS-release.txt`. The channels are independent; update self-checks use regression comparison (see [Check and update inside the app](#check-and-update-inside-the-app)).

## IP purity and external cross-checks

Automatic scoring answers two separate questions: **how reputable is this IP** (roughly aligned with Trust Score) and **can it launch Claude** (a hard gate).

- **Hard gates**: proxy/VPN/Tor egress and hosting sublease ranges (score below 30) fail and block launch. Hosting defaults to 55 and only warns; residential relay lines are capped at 75 warn; unknown types show no numeric score and only warn.
- **Evidence principle**: "not measured" must neither pretend to be clean nor override a previously verified clean result. When free sources rate-limit, keep a verified conclusion or cap at 85 — never blame the line for our failed lookup.
- **External cross-check (manual)**: click **对照** on the **IP 纯净度** row to open a panel with built-in `ip.net.coffee` / `ping0.cc` / `scamalytics` / `ipinfo` sites and custom URLs (`{ip}` is replaced with the current egress IP, max 12, stored under `purity_sites` in `checks.json`). Pages open in a temporary `WKWebView` session (no system browser cookies, destroyed on close), or in an isolated browser via `open-safe`. **External sites are for human review only — nothing is scraped, parsed, or fed back into the verdict.**
- CLI: `purity-sites` lists sites; `open-purity-site <name|url>` opens one in an isolated browser.

Full scoring rules, degraded-evidence behavior, and FAQ: **[IP purity (中文)](docs/ip-purity.md)**. See [troubleshooting §5 / §10 (中文)](docs/troubleshooting.md) for wrong-looking scores or a blocked cross-check page.

## Disclaimer

This project manages local environments and login states for multiple Claude accounts in supported regions, for users who are in supported regions because of travel or residence. Follow Anthropic's terms of service; account resale, sharing, bulk registration, or region-restriction circumvention is prohibited. Local checks only affect this machine's configuration, do not change server-side records, and do not guarantee an account will not be restricted.

## Install

### Requirements

| Item | Requirement |
|---|---|
| OS | macOS 13+, Apple Silicon or Intel (universal binary) |
| Proxy | Clash Verge / FlClash / Shadowrocket / sing-box / ClashX / Surge with working TUN |
| Runtime | `python3` (install via `xcode-select --install`), Claude desktop |
| Egress | Current egress country must not be CN — the installer locks country / timezone / locale from egress IP |

### Option 1: drag the app into Applications (recommended)

Download `*-macos-universal-full.dmg` from the [latest release](https://github.com/huanfine/claude-latch/releases/latest), open the disk image, drag **Claude Latch.app** into **Applications**, then open the app for the first time.

What happens next:

1. The app verifies the embedded components (core script, STUN probe, daemons, installer) against SHA256.
2. It runs `installer/install.command --from-app` to install core and daemons, asking for one administrator authorization.
3. It continues with the environment check automatically; no terminal return needed.

If the DMG will not open, use `*-macos-universal-full.zip` and drag the app over the same way. **No command double-click, hidden directory, separate installer-kit, or Xcode is required.**

> The app is ad-hoc signed and not notarized. On first Gatekeeper block, right-click the app → **Open** → confirm. If the installer finds multiple Clash Verge `select` groups or none, it exits explicitly instead of guessing; use `INSTALL.command` at the root of `*-installer-kit.zip` to choose manually.

**Do not download from the old upstream `YOURSJEYO/claude-switcher` releases**: its core lacks `node-scan` / `slot-node`, so node scanning reports "script failed (exit 2)".

### What the installer writes

| Path | Content | Owner |
|---|---|---|
| `~/.local/bin/claude-switch.sh` | Core script (source of all verdicts) | User |
| `~/.claude-switcher/` | STUN probe, `env.json`, `checks.json`, caches, logs | User |
| `/Library/Application Support/claude-switcher/` | Bodyguard and timezone watchdog scripts, timezone target | **root:wheel**, not writable by user |
| `/Library/LaunchDaemons/local.claude-bodyguard.plist`<br>`/Library/LaunchDaemons/local.tz-watchdog.plist` | Two root daemons | root |
| `~/Library/LaunchAgents/local.claude-update.plist` | User auto-update (every 12 hours) | User |

Admin authorization is only for system directories. **Core-only sync** (when the app sees a different core version) needs no admin password and never deletes slots, snapshots, `env.json`, or proxy settings.

### Which package to use

| File | Scenario |
| --- | --- |
| `*-macos-universal-full.dmg` / `.zip` | Recommended. App + embedded components; drag to install |
| `*-app-only.dmg` / `.zip` | Standalone app for updating an existing install; core syncs with the bundle |
| `*-installer-kit.zip` | Build from source (needs Xcode), or choose among multiple proxy groups |
| `scripts/upgrade-core.sh` | Core-only upgrade without touching account data |
| `*-windows.zip` / `*-linux.tar.gz` | Windows / Linux beta |

> `*-installer-kit.zip` still contains Chinese-named files such as `installer/安装.command` that may appear garbled after extraction; the kit only uses root-level `INSTALL.command`.

### Upgrading an existing install

1. Download `*-macos-universal-full.dmg` from the [latest release](https://github.com/huanfine/claude-latch/releases/latest).
2. Drag **Claude Latch.app** into Applications; **fully quit** the old menu-bar app and reopen. If you previously installed `Claude 环境检查器.app`, delete the old app so there are not two copies.
3. Verify version and hash:

```bash
plutil -extract CFBundleShortVersionString raw "/Applications/Claude Latch.app/Contents/Info.plist"
shasum -a 256 "$HOME/.local/bin/claude-switch.sh"
curl -fsSL https://raw.githubusercontent.com/huanfine/claude-latch/main/SHA256SUMS | grep 'core/claude-switch.sh'
```

**Never copy a hard-coded hash from documentation** — the core script changes with fixes. After upgrading, click **一键修复** once so pinned rules realign with the new core.

If you use **立即更新** inside the old app, the new core migrates `Claude 环境检查器.app` to `Claude Latch.app` automatically after the core update.

For core-only changes use `scripts/upgrade-core.sh`; when both app and core changed, dragging the new app is simpler.

### Check and update inside the app

After startup preparation and environment checks, the app checks both channels and shows a **版本更新** panel if either has a newer version: one row per channel with status badge and version; raw output goes into **技术细节**.

Click **立即更新**: update core → then download, verify, and atomically replace the app → **automatically relaunch into the new UI**. Quitting is disabled during updates and checks/fixes/switches are paused. Manual `update-app` and background updates do not kill a running app; changes take effect on next launch.

The **后台自动更新 App** setting only controls the 12-hour background install channel; startup prompts and manual updates still work. `touch ~/.claude-switcher/update-hold` also pauses only background updates (useful when unpublished local core changes must not be rolled back).

Read-only check that writes no runtime artifacts:

```bash
~/.local/bin/claude-switch.sh update-check
```

| Field | Values |
|---|---|
| `CORE_UPDATE` / `APP_UPDATE` | `current` / `available` / `unreachable` (retry later) / `error` (`skipped` when the app is unsupported) |
| `CORE_REMOTE_DATE` | Remote core date |
| `APP_LOCAL` / `APP_REMOTE` | Local and remote app versions |
| `UPDATE_AVAILABLE` | `1` when at least one channel has a newer version |

The command exits non-zero if either channel fails, while preserving the other channel's result.

### From source

```bash
git clone https://github.com/huanfine/claude-latch.git
cd claude-switcher
# Double-click installer/安装.command — it detects the proxy client, group, and region target
```

The installer builds the app locally and installs core, bodyguard, and timezone watchdog. Builds are ad-hoc signed and not notarized; right-click to open on Gatekeeper block. Manual packaging uses `scripts/package-macos.sh`; release process and documentation sync checklist live in [docs/releasing.md (中文)](docs/releasing.md).

Windows / Linux beta: [windows/README.md](windows/README.md) · [linux/README.md](linux/README.md). Browser-side check page lives under `docs/` and is published at [huanfine.github.io/claude-latch](https://huanfine.github.io/claude-latch/); local preview in [docs/WEB-README.md](docs/WEB-README.md).

### Supported proxy clients

| Client | Rule pinning | Notes |
|---|---|---|
| Clash Verge | Automatic, verified, rolled back on failure | Default; `fix` restarts the client once so rules take effect |
| FlClash | Automatic, verified | Same, different config path |
| Shadowrocket | Add DOMAIN-SUFFIX rules yourself | VPN configuration, visible in `scutil --nc list` |
| sing-box / ClashX / Surge | Keep own rules | Checks only; never edits their config |

Switch client in the UI dropdown or with `set-client <mode>` (`clash-verge|flclash|shadowrocket|sing-box|clashx|surge|auto`), followed by an automatic re-audit.

## Usage

### First run

1. Open the app and wait for the 16 checks to finish.
2. Click **一键修复** for red items it can fix (timezone, locale, IPv6, DNS architecture, pinned rules, WebRTC policy).
3. Egress IP, ASN property, IP purity, and ecosystem reachability depend on your line/subscription; the button cannot make them green — switch node.
4. Log into slots B/C/D once each; afterwards A–H switch instantly.

### Daily use

- **Switch account**: click a slot card or `switch A|B|C|D`. Desktop app and terminal `claude` keep separate state; switching swaps both.
- **Change region**: after switching country node, run `set-region` to relock country / timezone / locale and the root timezone target.
- **Pin egress**: run `node-scan`, then use the link icon on a slot card to pick a candidate, or use `slot-node`; unbind to return to "decide per scan".
- **Inspect history**: under `~/.claude-switcher/` — `last-report.json` (latest structured report), `iphistory-*.log` (egress history), `incidents.log` (runtime trips), `update.log` (auto updates).

### Common workflows

**Fresh machine**

1. Connect the proxy to a node in the target country; check `curl -s https://www.cloudflare.com/cdn-cgi/trace | grep loc=` is not `CN`.
2. Drag the DMG into Applications → enter the admin password once → wait for all 16 checks.
3. Click **一键修复**; remaining red items are line issues (egress IP / ASN / purity / ecosystem — switch node).
4. Open the app once from Applications and confirm the menu-bar icon exists.
5. Log into slots A / B; log into `claude` again for slots that need terminal isolation.

**Move to another country**

1. Switch the proxy client to a node in the target country.
2. Run `~/.local/bin/claude-switch.sh set-region` to relock country / timezone / locale and the root watchdog timezone target.
3. Run `check` to confirm egress country, timezone, and locale all changed.
4. Only if egress permanently changed and will not switch back, run `ip-baseline accept`.

**Move an account to another machine**

```bash
# old machine: export (password read from stdin, never in shell history)
~/.local/bin/claude-switch.sh snapshot-export B ~/Desktop/B.dmg
# new machine: import (target slot must be empty, otherwise refused)
~/.local/bin/claude-switch.sh snapshot-import ~/Desktop/B.dmg B
```

The snapshot contains the whole login state, including fingerprint and credentials; **run the 16 checks again on the new machine** — the environment does not travel with the snapshot.

**Core-only upgrade**

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/huanfine/claude-latch/main/scripts/upgrade-core.sh)
~/.local/bin/claude-switch.sh fix
shasum -a 256 ~/.local/bin/claude-switch.sh   # compare with repository SHA256SUMS
```

**Suspect the line**

1. `node-scan` — read-only scan with ranking and per-node exclusion reasons (does not switch nodes, touch daemons, or write `iphistory`).
2. To switch: click **应用最优节点** in the UI, or `node-apply <node>` when gates allow.
3. To pin a line: `slot-node set B <node>` — switching to B changes line first, then account.

### Command reference

All commands are prefixed with `~/.local/bin/claude-switch.sh`. Run `help` for full arguments and verdict meanings (grouped into daily / troubleshooting / region & client / slots & egress / maintenance).

**Checks and reports**

| Command | Description |
|---|---|
| `check` | Quiet overall check, one-line verdict |
| `checkdetail` | Per-item detail for all 16 checks |
| `checkdetail --json` | Versioned report `claude-switcher-report/2` + `last-report.json` |
| `report [file]` | Convert an existing text report without re-probing |
| `verdict [file]` | Read-only review: `established` / `violated` / `incomplete` |
| `evidence <file>` | Write check evidence JSON (0600, create-only) |
| `drill [--auto\|--manual]` | Fail-closed drill proving no direct fallback when proxy dies |
| `lease` / `lease-check` | Issue / verify a 120-second launch lease |

**Fix and switch**

| Command | Description |
|---|---|
| `fix` | One-click fix; restarts the proxy client once after writing rules |
| `switch A\|B\|C\|D` | Switch account slot (refused while `claude` runs in terminal) |
| `status` | Current slot and environment status |
| `set-region` | Relock country / timezone / locale after changing country node |
| `set-client <mode>` / `get-client` | Change / inspect proxy client |
| `set-webrtc-policy <proxy\|reject>` | WebRTC UDP policy |

**Nodes and egress**

| Command | Description |
|---|---|
| `node-scan` | Read-only candidate scan ranked by purity |
| `node-health` | Read-only per-hop pool check; names nodes timing out twice in a row; `watch` runs it every 15 minutes |
| `node-apply [node]` | Switch to best node when gates allow, then pin; rolls back on failure |
| `slot-node list / get / set / clear` | Manage slot-to-egress bindings |
| `ip-baseline show / accept` | Show / reset this instance's fixed egress |

**Maintenance**

| Command | Description |
|---|---|
| `watch [interval] [audit-cycle]` | Runtime watchdog (default 10s / 60s) |
| `fingerprint` | Device fingerprint check (font region traits / GPU / VM) |
| `cli-info` | Claude Code CLI read-only check (version / install method / duplicates) |
| `diagnose-proxy --proxy URL` | Standalone proxy transport diagnosis |
| `open-safe <url>` | One-off isolated browser window; temp profile destroyed on close |
| `purity-sites [--json\|--defaults]` | List IP purity cross-check sites (built-in + custom) |
| `open-purity-site <name\|url>` | Open a cross-check site in isolated browser; `{ip}` becomes current egress IP |
| `snapshot-export <slot> <file>` / `snapshot-import <file> <slot>` | Account snapshot export / import |
| `export-diagnostics <file>` | Redacted diagnostics bundle |
| `get-check-config` / `set-check-config <json>` | Read / modify check settings |
| `announcements check` / `announcements read` | Announcement check and read state |
| `update-check` | Read-only dual-channel update check |
| `update [--check\|--auto]` / `update-app [--check]` | Update core / update app |

### Configuration files

| File | Purpose | Keys |
|---|---|---|
| `~/.claude-switcher/env.json` | Environment layer, written by installer via `env-set`, read-only at runtime | `proxy_mode` / `proxy_group` / `country` / `timezone` / `locale` / `clash_dir` / `fake_ip_range` |
| `~/.claude-switcher/checks.json` | Check settings and cross-check sites | `disabled` / `strict` / `allowOptionalFailures` / `logging` / `app_auto_update` / `purity_sites` |
| `/Library/Application Support/claude-switcher/tz-target` | Root watchdog timezone target | Published atomically by `fix` / `set-region` (root:wheel 644) |

Two rules: **never hard-code environment values** (use `env-set`, not `sed`); a corrupt `env.json` makes the core fail explicitly because wrong values would write rules into the wrong proxy group.

### Reports, leases, and evidence

`checkdetail --json` outputs `claude-switcher-report/2` and writes `~/.claude-switcher/last-report.json`; `report [file]` converts existing text without re-probing. Reports contain 16 stable IDs, criticality, evidence and advice, config fingerprint, and core script hash, valid for 30 minutes.

- **Launch authorization uses leases**: `lease` defaults to 120 seconds and binds report ID / config fingerprint / core script; `switch` verifies it before launching Claude and revokes it right after. Environment, check settings, node, slot, or account changes revoke the lease.
- **`probes` is an optional extension**, excluded from `config_fingerprint`; old reports without it parse as before. `probes.proxy` records transport connectivity; `probes.direct` is `unknown` while TUN is up (`reason=not_measured_while_tun_up`), never masquerading as 0; `probes.drill` records latest drill counts.
- **`fail_closed` is always present**: `unverified` / `violated` / `established` / `stale`. It is advisory — does not block launch or enter blockers — but appears on `check`'s OK line and the home screen. Missing in old reports is treated as `unverified`.

### Snapshots

Slot snapshots export as encrypted DMG (AES-256) with the password read from stdin, never shell history; when disk imaging is unavailable it writes a password-protected compatible archive, and `snapshot-import` reads both. **Import refuses a non-empty target slot** to protect existing login state.

## Platform capability matrix

All three platforms share the report format and check IDs, but **protection depth differs**:

| Capability | macOS | Windows (Beta) | Linux (experimental) |
|---|---|---|---|
| Per-item checks | 16 | 14 (no IP purity or DNS leak) | 14 (same) |
| Report v2 / offline conversion | ✓ | ✓ | ✓ |
| One-click fix / A–H switching | ✓ | ✓ | ✓ |
| Bodyguard (stop Claude when proxy dies) | ✓ root LaunchDaemon | ✓ scheduled task | ✓ |
| Launch lease (120s one-time grant) | ✓ | ✗ | ✗ |
| Runtime egress watchdog | ✓ | ✗ | ✗ |
| Fail-closed drill | ✓ | ✗ | ✗ |
| Offline review `verdict` / `evidence` | ✓ | ✗ | ✗ |
| Node scan / apply / slot binding | ✓ | ✗ | ✗ |
| WebRTC policy switching | ✓ | ✗ | ✗ |
| Check switches (reduced protection) | ✓ | ✓ | ✗ |
| Encrypted snapshot export / import | ✓ | ✓ (format not compatible with macOS) | ✗ |
| Auto-update (SHA256 verified) | ✓ | ✓ | ✗ |
| GUI | SwiftUI menu-bar app | WPF | terminal menu |

The missing items are real current boundaries, not "coming later": **without `drill`, fail-closed cannot be proven; without `watch`, only "proxy died" is covered, not "egress silently changed"**. On Windows/Linux, "all green" means less than on macOS.

## Troubleshooting

See the **[troubleshooting guide (中文)](docs/troubleshooting.md)** for full steps:

| Symptom | Section |
|---|---|
| Node scan says "exit 2" right after install | §1 Old core after install |
| Rules stay red after core upgrade | §2 Rules stay red after core upgrade |
| No menu-bar icon / blank icon | §3 Menu-bar icon missing |
| WebRTC and pinned rules both fail | §4 Node does not support UDP |
| Score changed / fraud score suddenly non-zero | §5 Egress IP score looks wrong |
| One-click fix errors while individual checks are green | §6 One-click fix fails but checks are green |
| One-click fix seems to do nothing | §7 One-click fix appears to do nothing |
| "Rules up to date" and "not pinned" together | §8 Rules up to date but not pinned |
| Update check fails / still old UI after update | §9 Update check or update fails |
| No cross-check button / page won't open | §10 Website cross-check missing or blocked |

## Documentation map

| Document | Content |
|---|---|
| [docs/README.md (中文)](docs/README.md) | Full documentation index by task / role |
| [docs/ip-purity.md (中文)](docs/ip-purity.md) | IP purity scoring, verdicts, degraded evidence, and cross-check sites |
| [docs/troubleshooting.md (中文)](docs/troubleshooting.md) | Symptom-based troubleshooting |
| [docs/releasing.md (中文)](docs/releasing.md) | Release process and documentation sync checklist |
| [CHANGELOG.md](CHANGELOG.md) | Version history |
| [SECURITY.md](SECURITY.md) | Security boundary and threat model |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Layers, contracts, and known gaps |
| [AGENTS.md](AGENTS.md) | Maintainer and AI-agent handoff discipline |
| [docs/WEB-README.md](docs/WEB-README.md) | Web browser check page |
| [windows/README.md](windows/README.md) · [linux/README.md](linux/README.md) · [mobile/README.md](mobile/README.md) | Platform guides |

## Origin and license

Claude Latch is based on an earlier MIT-licensed version of [YOURSJEYO/claude-switcher](https://github.com/YOURSJEYO/claude-switcher). UI rework, expanded checks, node scanning, the mobile app, and documentation maintenance since November 2026 are independently developed by huanfine. The current version is independent of the upstream mainline and is licensed under the **Claude Latch Commercial License** (see [LICENSE](LICENSE)).

- **Free evaluation**: individuals and organizations may install and try unmodified copies for non-commercial evaluation and purchase decisions;
- **Commercial license required**: any commercial use (resale, distribution, SaaS, integration, internal production use, etc.) requires prior written authorization from huanfine;
- **No modification or redistribution**: publicly available source code is provided for viewing and evaluation only; you may not modify the code, create derivative works, or distribute unauthorized copies.

The original upstream MIT license and copyright notice are retained in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). For commercial licensing, contact [huanfine](https://github.com/huanfine).

© 2026 huanfine. All rights reserved.