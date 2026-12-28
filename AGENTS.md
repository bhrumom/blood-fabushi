# Fabushi (`blood-fabushi`) Engineering Constitution (`AGENTS.md`)

> Authoritative engineering invariants for the 100% pure-Blood refactoring of `gpui-fabushi` (`v4.0.0-beta.1`).

## 1. Four-Layer Zero-Bloat Architecture

| Layer | Packages | Capability Ceiling (`caps`) | Responsibility |
|---|---|---|---|
| **Layer 0 (Pure Core)** | `fabushi_core`, `fabushi_opencode`, `fabushi_policy`, `fabushi_proto`, `fabushi_ui_specs`, `fabushi_subscription`, `fabushi_atproto`, `fabushi_community`, `fabushi_fworld` | `caps: []` | Mathematically pure domain models, 1000x hot-path indexes, state machines, URL/SSRF/CDP policy, wire DTOs, UI specs, billing/allowance math, ATProto/Bluesky engine, Community engine, `.fworld` v2 3D engine |
| **Layer 1 (Engines & Kernel)** | `fabushi_crypto`, `fabushi_media`, `fabushi_webrtc`, `fabushi_harness`, `fabushi_client` | Least-privilege explicit `caps` | Cryptography, media/waveform/CAS/multipart/206 streaming, WebRTC/SFU/Talk, unified AI Agent Harness (Gateway, Tools, MCP, Skills, Memory, Scheduler, Workflows, Proactive Butler, CUA 3.0 + NOCA, Browser, MiniApps/`.fapp`, Federation), Client SDK + PTS Sync + Outbox + Local SQLite |
| **Layer 3 (Surfaces)** | `fabushi_server`, `fabushi_miniapp_server`, `fabushi_desktop`, `fabushi_tui`, `fabushi_cli`, `fabushi_remote_daemon` | Explicit host caps | Self-hosted HTTP/WS/Bot/ATProto/Billing/Harness server, standalone Flagship 全球法布施 / `.fapp` MiniApp host, native GPU Desktop GUI (`pkg/ui`), retained-frame TUI (`pkg/tui`), zero-desktop-dep CLI (`fabushi`), dual-mode Remote Daemon |
| **Verification** | `fabushi_verify` | `[.Clock, .Fs, .Net, .Process, .Random, .Scheduler, .Stdio, .Env]` | Pure-Blood architectural guardrail audit, 1000x hot-path benchmark verifier, live E2E server/WS/CLI test harness |

## 2. Hard Invariants

1. **Zero `unsafe` in `.blood`**: No `std.Unsafe` anywhere in the workspace.
2. **Zero Runtime Traps on Untrusted Input**: Use fallible `checked_add`, `v.get(i)?`, `get_view`, and typed `fails { ... }` errors in all server/client/parser paths.
3. **Zero CLI -> Desktop Coupling**: `fabushi_cli` MUST NEVER depend on `fabushi_desktop` or `pkg/ui`; shared specs live in `fabushi_ui_specs`.
4. **Canonical Brand `Fabushi`**: `~/.fabushi/`, `FABUSHI_*`, `com.fabushi.*`, `/api/v1/fabushi/*` (with backward-compatible read/route aliases preserved for existing clients).
5. **Zero-Telegram-DC Purity**: Zero runtime outbound requests to `api.telegram.org`, `telegram.org`, `149.154.*`, `91.108.*`, or generated `https://t.me/` URLs. Default self-hosted origin: `https://connect.ombhrum.com`.
6. **Fail-Closed Trust Boundaries**: Never allow LLM tool arguments to inject authority fields (`allowedRoots`, `approveNode`, `walletBalance`, `costCredits`, `bypassApproval`). Enforce monotonic `CapabilityToken` attenuation, single-use SHA-256 value-bound `ApproveOnce`, and SSRF IP validation on all outbound fetches.
7. **Blood Crypto Pre-Alpha Notice**: Blood `0.0.25` pure-Blood `std.crypto` / `pkg/tls` / `pkg/jwt` are unaudited pre-alpha; terminate production public TLS via Caddy/Cloudflare reverse proxy (`docker-compose.yml`).
8. **Finish Gate**: Every change must pass `blood check`, `blood lint`, `blood test`, `blood build --release`, and `fabushi_verify`.
