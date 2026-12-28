# Blood-Fabushi (`v4.0.0-beta.1`)

> **100% Pure-Blood Refactor of `gpui-fabushi` (`v3.0.0-beta.4`)** — built from the ground up in [Blood](https://github.com/anomalyco/blood) (`v0.0.25`) with **zero `unsafe`**, **least-privilege capability manifests**, **zero-allocation hot paths** (`@budget(max_heap_allocs: 0)`), **native GPU Desktop UI (`pkg/ui`)**, **native Terminal UI (`pkg/tui`)**, **pure-Blood SQLite 3 WAL (`pkg/bsqlite`)**, and **100% feature parity** across IM, AI Agent Harness, ATProto/Bluesky, Community, 3D Worlds, MiniApps, WebRTC, Billing, and Remote Control.

---

## Why Pure Blood?

`gpui-fabushi` accumulated ~2.4M LOC of Rust + GPUI including unwired compatibility ledger structs. **Blood-Fabushi** distills 100% of production behavior into **21 modular, capability-isolated pure-Blood packages** enforced by compile-time capability checking, algebraic error handling, checked arithmetic, and runtime-free verification:

| Guarantee | Blood-Fabushi `v4.0.0-beta.1` (Measured) |
|---|---|
| `std.Unsafe` across all 21 packages (100 `.blood` files) | **0** (machine-verified by `fabushi-verify`) |
| Layer-0 Domain Capabilities | **`caps: []`** (zero I/O, zero network, zero env) |
| CLI -> Desktop/GPU Coupling | **0** (`fabushi-cli` has zero `fabushi_desktop` / `pkg/ui` dependency) |
| Zero-Telegram-DC Purity | **100%** (canonical `Fabushi` brand, default origin `https://connect.ombhrum.com`) |
| Desktop Warm-Frame Heap Allocs | **`0`** (`fabushi-desktop --headless-probe`: `warm_frame_allocs: 0`) |
| `FastDialogIndex` O(1) lookup (10,000 dialogs) | **6 ns/op** (`--release`) |
| `ViewportVirtualizer` Fenwick O(log N) (100,000 rows) | **47 ns/op** (`--release`) |
| 5-bit 63-bar Voice Waveform Encode+Decode | **202 ns/op** (`--release`) |
| `BM25F` 2-Tier Tool Catalog Search | **13.9 µs/op** (`--release`) |
| Exact R5 Layout Constants | `52px` PageRail · `288px` Sidebar · `62px` Row · `320px` Inspector · `160..430px` Bubbles |

---

## 4-Layer Monorepo Architecture (21 Packages)

### Layer 0 — Pure Domain & Specs (`caps: []`)
- [`packages/fabushi_core`](packages/fabushi_core) — Branded IDs (`UserId`, `ChatId`, `MessageId`, `Pts`), all 10 Chat / 9 Message / 6 Privacy / 20 Admin / 18 Banned flags, 15 `TypingStatus` states, `GenerationFence`, constant-time `SessionToken`, deep links, action bus, canonical `Fabushi` brand & Zero-Telegram-DC guard.
- [`packages/fabushi_opencode`](packages/fabushi_opencode) — 1000x Fast Index Engine (`FastDialogIndex` O(1) lookup + trigram search, `ViewportVirtualizer` O(log N) Fenwick Tree, `LayoutMemoCache`), state machines (`SessionRunState`, `FollowMachine`, `QueueMachine`, `ConnectPhase`, `FreeLimitState`, `MemorySweepMachine`), `OverlayStack`, 17-chord `Keymap`, `LineReveal`, `TurnTpsCalculator`.
- [`packages/fabushi_policy`](packages/fabushi_policy) — Permissive BSD `inet_aton`/WHATWG IPv4 & IPv6 ULA/IMDS/NAT64 SSRF validator, DOS device & path confinement, `file://` ban, `OriginPolicy`, canonical 28-method CDP allowlist, URL secret redactor, random-nonce `<untrusted_browser_data>` fencing, `BrowserHostFacts`.
- [`packages/fabushi_proto`](packages/fabushi_proto) — All 24 `MessageEntityType`s (UTF-16 surrogate-safe validation), 24 `MessageContent` variants, `ReplyMarkup`, Poll/Todo/Invoice/17-component Generative Cards, 35 `UpdateEvent`s, 17/6 WebSocket frames, 31 wire DTOs.
- [`packages/fabushi_ui_specs`](packages/fabushi_ui_specs) — All 16 R5 layout constants, responsive breakpoint planner (`<720px` narrow collapse), Kid-Friendly Simple Mode (4 primary tabs, 4 one-tap starter cards, `>=48px` targets, 7 bilingual friendly error families) ↔ Pro Mode, 11 WCAG-verified theme presets, 11 OKLab chat colors, 6 animated chat backdrops, 5 deterministic `AvatarStyle`s, Point-and-Chat clamping, headless `UiProbeReport`.
- [`packages/fabushi_subscription`](packages/fabushi_subscription) — 5 subscription tiers (`Free`/`Go`/`GoPlus`/`GoTeams`/`Credits`), 3-window allowances (`5h`/`weekly`/`monthly` + Extra Usage), atomic 2-phase `CreditLedger` (`reserve`/`capture`/`release`), Stripe HMAC-SHA256 + WeChat Pay v3 AES-256-GCM webhooks, scoped `fb_sk_*` keys, 6-audience strictest budgets, MiniApp scopes.
- [`packages/fabushi_atproto`](packages/fabushi_atproto) — Embedded ATProto/Bluesky engine: `Did`/`Handle`/`AtUri`/`Tid`, CIDv1 + canonical DAG-CBOR + fanout-4 Merkle Search Tree + CARv1 archive, UTF-8 byte-span Facets (CJK/emoji-safe), `PdsRepoState`, `RelayJetstream`, `AppViewIndex`, `FeedGenEngine`, and `OzoneLabeler` with Ed25519 `creation-approved` signatures.
- [`packages/fabushi_community`](packages/fabushi_community) — Wilson / Reddit Hot / Rising ranking, 64-dim hashed token embeddings + cosine similarity, 5-stage MMR For-You feed ranker, Unicode trigram Jaccard AutoMod, materialized-path comment trees, Bot loop-hop (`<=5`) & cooldown guard, unified visibility moderation.
- [`packages/fabushi_fworld`](packages/fabushi_fworld) — `.fworld` v2 (`FBWLD002`) 128-byte binary header codec, Catmull-Rom/Hermite camera splines, all 14 flagship 3D worlds catalog, and pure-Blood CPU RGBA8 sky/terrain rasterizer.

### Layer 1 — Cryptographic, Media, RTC, Harness & Client Engines
- [`packages/fabushi_crypto`](packages/fabushi_crypto) (`caps: [.Random]`) — Argon2id, Split-Key V2, ChaCha20-Poly1305 User Vault, `DEVICE_SYNC_CODE_DOMAIN_V1` 6-digit sync code, RFC 5389 HMAC-SHA1 TURN credentials, Ed25519, X25519 X3DH, forward-secret Double Ratchet, Sender Keys, 4-emoji safety numbers.
- [`packages/fabushi_media`](packages/fabushi_media) (`caps: [.Fs]`) — 5-bit 63-bar voice waveform encode/decode/PCM16, chunked upload planner, RFC 7233 HTTP 206 `Range` parser, RFC 7578 `multipart/form-data` parser, SHA-256 CAS store.
- [`packages/fabushi_webrtc`](packages/fabushi_webrtc) (`caps: [.Random]`) — 1:1 `CallSession` (4-emoji DTLS fingerprint), Group `SfuRoom` (raise-hand & screen-share), 7-state `TalkCoordinator` (`<60ms` VAD barge-in, 320-chunk cap, terminal `Closed` invariant).
- [`packages/fabushi_harness`](packages/fabushi_harness) (`caps: [.Clock, .Fs, .Random]`) — 51 AI provider presets, 8-strategy smart router, Fail-Closed guardrails & PII masker, 12 Link-Subscription OAuth/DPoP/DeviceFlow drivers, 2-tier BM25F progressive tool catalog, 47 forbidden prefixes + 18 danger rules + value-bound `ApprovalLedger` + 3-call Doom-Loop guard, single-pass Skills BiDi/injection DFA scanner, 3-tier memory with 14-day Re-Add Guard, 14-op zero-token DAG workflows, Horvitz EU + GUM Proactive Butler + 24h Living Moments, CUA 3.0 Freefall + 12-language stop phrases + NOCA fusion, `.fapp` MiniApps + Flagship **全球法布施** (`com.fabushi.global-dharma`, 8 sutras + 4 broadcast presets), Site-as-a-Bot federation (`fabushi.site/v1`).
- [`packages/fabushi_client`](packages/fabushi_client) — Multi-account `AccountScopeKey`, PTS gap-buffering sync coordinator, crash-safe optimistic outbox, jittered WebSocket reconnect FSM, HTTP client transport.

### Layer 3 — Executables & Verification (7 Binaries)
- **`fabushi-server`** ([`packages/fabushi_server`](packages/fabushi_server)) — Pure-Blood HTTP/1.1 + SSE + RFC 6455 WebSocket (`GET /api/v1/ws`, `/api/v1/bots/ws`) + `bsqlite` WAL server with Prometheus `/metrics`, `/ready` R/W probe, rate limiting, and full route parity.
- **`fabushi-miniapp-server`** ([`packages/fabushi_miniapp_server`](packages/fabushi_miniapp_server), entry `fabushi_miniapp_server.main`) — Standalone Flagship 全球法布施 & `.fapp` host with CSP sandbox headers.
- **`fabushi-desktop`** ([`packages/fabushi_desktop`](packages/fabushi_desktop)) — Native GPU Desktop App built on Blood `pkg/ui` + `pkg/ui/app` + `pkg/motion` (Metal / wgpu / D3D12) with 3-Zone Inset Shell, Simple Mode (default) ↔ Pro Mode (all 13 panels, 29 settings sections, 7-tab AuthWizard, live 3D `.fworld` viewport, Talk Orb, Usage Rings, 11 themes).
- **`fabushi-tui`** ([`packages/fabushi_tui`](packages/fabushi_tui)) — Retained-frame native Terminal UI built on `pkg/tui` with zero GPU dependency.
- **`fabushi-cli`** ([`packages/fabushi_cli`](packages/fabushi_cli)) — Unified CLI covering all 38 command families + built-in MCP 2025-11-25 stdio server (`fabushi-cli mcp serve-stdio`), with **zero desktop/UI dependency**.
- **`fabushi-remote-daemon`** ([`packages/fabushi_remote_daemon`](packages/fabushi_remote_daemon)) — Dual-mode Remote Computer Daemon with CUA KillSwitch, HumanInputArbiter, 256 KiB resumable file transfer, workspace teleportation, PTY manager, and mandatory non-loopback Bearer auth.
- **`fabushi-verify`** ([`packages/fabushi_verify`](packages/fabushi_verify)) — Automated guardrail verifier and hot-path benchmark suite.

---

## Download Native Installers (`v4.0.0-beta.1`)

Download pre-built installers directly from [GitHub Releases (`v4.0.0-beta.1`)](https://github.com/bhrumom/blood-fabushi/releases/tag/v4.0.0-beta.1):

| Platform | Native Installer | Portable Archive | One-Line Install |
|---|---|---|---|
| **macOS (Apple Silicon `arm64`)** | `Fabushi-4.0.0-beta.1-macos-arm64.dmg` (Drag-to-Applications) · `.pkg` (Click-to-Install + `/usr/local/bin` CLI) | `Fabushi-4.0.0-beta.1-macos-arm64.zip` | `curl -fsSL https://raw.githubusercontent.com/bhrumom/blood-fabushi/main/scripts/install.sh \| sh` |
| **Windows (`x86_64`)** | `Fabushi-4.0.0-beta.1-windows-x86_64-setup.exe` (Inno Setup 6 Wizard + PATH + Uninstaller) | `Fabushi-4.0.0-beta.1-windows-x86_64.zip` | `irm https://raw.githubusercontent.com/bhrumom/blood-fabushi/main/scripts/install.ps1 \| iex` |
| **Linux (`x86_64`)** | `Fabushi-4.0.0-beta.1-linux-amd64.deb` (`sudo apt install ./Fabushi-*.deb`) · `.rpm` (`sudo dnf install ./Fabushi-*.rpm`) | `blood-fabushi-v4.0.0-beta.1-linux-x86_64.tar.gz` | `curl -fsSL https://raw.githubusercontent.com/bhrumom/blood-fabushi/main/scripts/install.sh \| sh` |

---

## Quick Start

### 1. Build & Run Locally (Blood `v0.0.25`)

```bash
# Fetch locked official Blood packages (verifies BLAKE3 hashes in package.lock)
blood pkg fetch

# Check, lint, and run all unit/integration/headless-UI tests
blood check
blood lint
blood test

# Run architectural guardrail verifier & 1000x hot-path benchmarks
blood run fabushi_verify.main

# Start the unified server (bsqlite WAL persistence)
blood run fabushi_server.main -- --host 127.0.0.1 --port 8080 --db ./data/fabushi.db

# Query the running server with fabushi-cli
blood run fabushi_cli.main -- --server http://127.0.0.1:8080 status
blood run fabushi_cli.main -- --server http://127.0.0.1:8080 chat list

# Launch Native Terminal UI or Native Desktop UI
blood run fabushi_tui.main
blood run fabushi_desktop.main
```

### 2. Self-Hosted Production Deployment (Docker Compose)

```bash
cp deploy/.env.example deploy/.env
# Edit deploy/.env with your domain and secrets
docker compose up -d --build
```

The Compose stack starts `fabushi-server`, `fabushi-miniapp-server`, `coturn` (WebRTC STUN/TURN), and `caddy` (automatic TLS 1.3 edge termination + HTTP/2 + WebSocket upgrade passthrough).

---

## Security & Cryptography Notice (Blood `v0.0.25`)

> [!IMPORTANT]
> Blood `v0.0.25`'s pure-Blood `std.crypto` and `pkg/tls` implementations are **early pre-alpha and unaudited**.
> In production deployments, **always terminate public TLS 1.3 at an audited edge proxy** (such as the bundled [Caddyfile](deploy/Caddyfile) or Cloudflare) in front of cleartext `fabushi-server` on localhost or a private container network.

---

## License

Dual-licensed / MIT & Apache-2.0 compatible with the upstream Fabushi project.
