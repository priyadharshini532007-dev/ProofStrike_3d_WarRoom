# ProofStrike 3D War Room — Security Architecture

## 1. Document Control

| Field | Value |
|---|---|
| Title | Security Architecture |
| Project | ProofStrike 3D War Room |
| Version | 1.0 |
| Date | 2026-12-05 |
| Status | Source-based assessment of the working tree; not a penetration test |
| Scope | Backend API (`app/`), agents (`agents/`), ledger (`core/`), vision upload path (`vision/`), simulation bridge (`sim/engine.py`), configuration, CI and dependencies |
| Audience | Security reviewers, engineers, judges, architects |
| Source repository | Local repository at branch `main`, HEAD `83a39d9`, plus uncommitted working-tree changes (same tree as [`SEVEN_AGENT_ARCHITECTURE.md`](SEVEN_AGENT_ARCHITECTURE.md)) |

### 1.1 Assessment methodology

1. Manual reading of every security-relevant module and route handler, following imports where a claim depended on them.
2. Route-by-route access-control enumeration from `@router.*` / `@app.*` decorators.
3. Cross-check of each control against the tests that exercise it (`tests_py/`).
4. Comparison with existing statements in `SECURITY.md`; discrepancies are reported (§8.3, §17).
5. No dynamic testing, fuzzing or penetration testing was performed. The test suite was not re-run to completion for this document (a run was started and stopped). Where a test is cited, it is cited as evidence that the behaviour is exercised, not as a fresh pass.

Status labels: **IMPLEMENTED**, **PARTIALLY IMPLEMENTED**, **DESIGNED / PLANNED**, **TESTED**, **UNVERIFIED** (definitions in [`SEVEN_AGENT_ARCHITECTURE.md` §1.1](SEVEN_AGENT_ARCHITECTURE.md#11-accuracy-and-evidence-policy)).

---

## 2. Executive Security Summary

**What ProofStrike protects.** The integrity and provenance of its own decision record (the ledger), the separation of one local profile's worlds from another's, the API's availability against casual flooding on a single machine, the confidentiality of provider API keys, and the player's privacy in uploaded screenshots (names and chat blurred).

**Operating model.** A local, read-only decision-support tool. It does not send input to the game, read its memory or ask for a game login (`app/main.py` `LIMITS`; `app/profiles.py` module docstring; enforced as a code scan by `tools/forbidden_scan.py` `FORBIDDEN`). It does call external services: LLM providers (Groq, Gemini by default; `agents/llm.py` `DEFAULTS`), an optional local Ollama, and the official game developer API when a token is configured (`sources/account.py` `CocApi`).

**Security boundary.** The API is designed for **one user on one machine**. The Dockerfile's documented run line publishes on `127.0.0.1` only, and `TrustedHostMiddleware` accepts only `localhost` and `127.0.0.1` by default.

**Primary controls.** HMAC-signed session cookies (HttpOnly, SameSite=Strict); profile-scoped worlds and run ownership checks on state-changing run endpoints; bounded uploads with magic-byte checks; redaction before detection; per-process rate limiting; strict security headers on API responses; Host allow-list; Pydantic validation; a SHA-256 hash-chained ledger verified at start-up and on demand; a Node simulation process with a timeout.

**Most important limitation.** **There is no authentication.** A profile is a name without a password; `GET /api/profiles` lists every profile ID and `POST /api/session {"profile_id": …}` signs anyone in as that profile. Most read endpoints need no session at all. `SECURITY.md` states this ("There is no authentication."). Profile isolation is therefore protection against *mistakes* between local users, not against anyone who can reach the API.

**Production readiness.** The application **should not be considered production-hardened**. Exposing it beyond localhost requires, at minimum, real authentication, HTTPS, a set `PROOFSTRIKE_SECRET`, access control on read endpoints, and a rate limiter keyed on something a client cannot choose (see §19–§20).

---

## 3. Security Objectives and Design Principles

| Objective | Status | Basis |
|---|---|---|
| Confidentiality — provider keys | IMPLEMENTED | `.env` git-ignored; `/api/health` reports only presence booleans (`keys_present`) |
| Confidentiality — user data | PARTIALLY IMPLEMENTED | Redaction of screenshots; but runs, facts and the full ledger are readable without a session (§7.3) |
| Integrity — decision record | IMPLEMENTED, TESTED | Hash chain, start-up refusal, receipts (§13) |
| Integrity — per-profile data | PARTIALLY IMPLEMENTED | Worlds and owned runs protected; unauthenticated ledger writes exist (§7.3) |
| Availability | PARTIALLY IMPLEMENTED | Rate limit on writes only; bounded uploads; engine timeout; no concurrency cap on runs |
| Authentication | NOT IMPLEMENTED | No credential of any kind (by design) |
| Authorisation | PARTIALLY IMPLEMENTED | `require_profile`, `load_world()` ownership, `require_owner()` |
| Data isolation | PARTIALLY IMPLEMENTED | Worlds only |
| Least privilege | PARTIALLY IMPLEMENTED | Docker runs as `appuser`; subprocess without shell; CI `permissions: contents: read` |
| Input validation | IMPLEMENTED (with gaps) | Pydantic models; form shape checks; some untyped fields (§11) |
| Secure defaults | PARTIALLY IMPLEMENTED | Localhost hosts, SameSite=Strict, HttpOnly; but `Secure` off over HTTP and fallback key file |
| Privacy by design | PARTIALLY IMPLEMENTED | No credentials; redaction; tag only as reference; but no deletion paths (§14) |
| Auditability | IMPLEMENTED | Ledger-first events (`app/events.py`) |
| Safe failure | IMPLEMENTED | Broken ledger refuses to start; `run.error`; 4xx instead of 500 for bad forms |

---

## 4. System Security Boundaries

| Component | Trust | Notes |
|---|---|---|
| Browser / frontend (`frontend/`, Vite dev server on port 5173) | Untrusted client | Talks to the API with cookies; CORS allows only `http://localhost:5173` and `http://127.0.0.1:5173` |
| FastAPI backend (`app/main.py` `create_app()`) | Trusted | Single process; middlewares in §10 |
| Local profile / session boundary (`app/profiles.py`) | Weak | Signed cookie, no credential |
| SQLite `store/proofstrike.db` | Trusted local file | Profiles, worlds, runs, events, ledger index, estimator |
| JSONL ledger `store/ledger.jsonl` | Trusted local file, tamper-evident | Source of truth for the record |
| Session key `store/session.key` | Secret | Created if `PROOFSTRIKE_SECRET` is unset |
| Uploads (screenshot ≤ 15 MB, video) | Untrusted | Held in memory; video written to a temp file |
| LLM providers (Groq, Gemini) | External | Receive fact text (not images in the API path; §14) |
| Ollama (`OLLAMA_URL`, default `http://localhost:11434`) | Local, external process | Fallback model |
| Official game API (`sources/account.py`) | External | Receives player tags and, if supplied, a player API token |
| Node engine (`sim/engine.py` → `sim/engine.mjs`) | Trusted code, separate process | JSON lines over stdin/stdout |
| Environment / `.env` | Secret | Loaded by `python-dotenv` in `agents/llm.py` |
| Caches `store/llm_cache/`, `data/demo/`, `data/corrections/` | Local files | Plaintext |

```mermaid
flowchart LR
    subgraph Client["Untrusted: browser on the same machine"]
        FE[Frontend localhost 5173]
    end
    subgraph Host["Trusted host: one machine"]
        subgraph API["FastAPI process"]
            MW[Middlewares: headers, Host allow-list, rate limit, CORS]
            RT[Routes]
            PIPE[Agent pipeline thread]
        end
        NODE[Node engine process]
        FS[(store: ledger.jsonl, proofstrike.db, session.key, llm_cache)]
        DATA[(data: demo snapshots, corrections)]
        TMP[(OS temp: video file)]
    end
    subgraph External["External services"]
        GROQ[Groq LLM]
        GEM[Gemini LLM]
        OLL[Ollama local]
        GAPI[Official game API]
    end
    FE -->|HTTP, cookie ps_session| MW --> RT
    RT --> PIPE
    PIPE --> NODE
    RT --> FS
    PIPE --> FS
    RT --> DATA
    RT --> TMP
    PIPE -->|fact text| GROQ
    PIPE -->|cited facts| GEM
    PIPE --> OLL
    RT -->|player tag, optional player token| GAPI
```

**Untrusted inputs:** every request body, form field, uploaded byte, cookie value, path parameter and `Host` header; LLM responses; game API responses; the contents of `store/` and `data/` if other local users or processes can write them.

**Privileged operations:** starting a pipeline run (detector + LLM calls + engine), appending to the ledger, writing worlds, outbound calls using the server's API keys.

---

## 5. Threat Model

Severity in this section and §20 uses: **High** — realistic for the documented deployment (or a likely mis-deployment) and affects integrity or confidentiality of user data; **Medium** — requires network exposure or local access and has bounded impact; **Low** — requires full local compromise or has minor impact.

| # | Threat | Actor / source | Asset | Surface | Scenario | Existing mitigation | Residual risk | Recommendation |
|---|---|---|---|---|---|---|---|---|
| T1 | Forged session cookie | Any client | Profile identity | `ps_session` | Craft `pid.issued.mac` | HMAC-SHA256 + `hmac.compare_digest` (`unsign()`) | Low — but forgery is unnecessary (T6) | Keep; add key rotation |
| T2 | Stolen cookie / replay | Local malware, network sniffer if exposed over HTTP | Session | Cookie | Reuse cookie until expiry | HttpOnly, SameSite=Strict, 14-day expiry, `Secure` when HTTPS | Medium — no revocation; logout only deletes the browser cookie | Server-side session store or revocation list; shorter expiry |
| T3 | Cross-site request | Malicious website | State-changing endpoints | Browser | Form or fetch to `localhost:8000` | SameSite=Strict (cookie not sent cross-site); CORS allow-list; JSON bodies need preflight | Low for session-protected routes; unauthenticated POSTs do not need a cookie (T8) | CSRF token or `Origin` check on all writes |
| T4 | Cross-origin read | Malicious website | API data | Browser | `fetch` with credentials | CORS allow-list; CORS is browser-enforced only | Low in browsers; none against non-browser clients | Do not treat CORS as access control |
| T5 | DNS rebinding | Malicious website | Local API | `Host` header | Rebind a domain to 127.0.0.1 | `TrustedHostMiddleware` with `allowed_hosts()` | Low | Tested: `test_a_foreign_host_name_is_refused` |
| T6 | Profile enumeration and impersonation | Anyone reaching the API | Profiles, owned runs, worlds | `GET /api/profiles`, `POST /api/session` | List IDs, sign in as any profile | None (by design) | **High** if exposed beyond localhost | Real authentication |
| T7 | Cross-profile data access | Another profile | Worlds, runs | Resource IDs | IDOR on `/worlds/{id}`, run endpoints | `load_world()` 403; `require_owner()` on run mutations | Reads of runs, facts, events, ledger are global | Scope reads by owner |
| T8 | Unauthenticated writes | Anyone reaching the API | Ledger, profiles, game API quota | `POST /api/ledger/verify`, `POST /api/session`, `POST /api/account` | Append `verify` lines; create unlimited profiles; spend server API token | Rate limit (bypassable, T13) | Medium | Require session; cap profile creation |
| T9 | Malicious image | Uploader | Process memory / decoder | `POST /api/runs` | Crafted PNG/JPEG exploiting OpenCV | 15 MB limit; magic bytes; Pydantic form checks | Native decoder exposure remains; no pixel-dimension limit set by the app | Pin and patch OpenCV; decode in a sandboxed subprocess; dimension caps |
| T10 | Oversized / malicious video | Uploader | Memory, disk, CPU | `POST /api/runs` (video) | 200 MB body buffered, decoded by OpenCV/FFmpeg | `read_bounded()` 200 MB; `best_frame()` rejects > 80 MB; temp file deleted | No content-type or container check; decoder exposure | Single consistent limit; container allow-list; subprocess decode |
| T11 | Malformed JSON | Client | Handlers | Bodies, form fields | Crash with 500 | Pydantic; explicit parsing with 422 (`start_run()`) | Low | Tested: `test_bad_form_fields_are_422_not_500` |
| T12 | Request flooding | Client | Availability | Writes | Many POSTs | Sliding window 240/min writes, 20/min runs | GETs and SSE unlimited | Limit reads and SSE connections |
| T13 | Rate-limit bypass | Client | Availability | `ps_session` cookie | Send a fresh random cookie value per request | None — the limiter keys on the **unverified** cookie value | **High** for availability if exposed | Key on verified profile ID or IP |
| T14 | Denial of service via runs | Signed-in client | CPU, memory | `POST /api/runs` | Many concurrent daemon threads | 20 runs/min per key | No global concurrency cap; engine calls serialised by one lock | Bounded worker pool; queue |
| T15 | Secret leakage | Developer error | Provider keys, session key | Git, logs | Commit `.env`; log errors | `.gitignore`; `tools/forbidden_scan.py` regexes in CI; keys sent in headers, not URLs | Regex scan covers four key formats only | Add a dedicated secret scanner |
| T16 | Local database tampering | Local user / malware | SQLite | File | Edit facts, worlds, profiles | Ledger cross-check for `ledger` table rows only (`Ledger.verify()`) | `profiles`, `worlds`, `runs`, `events`, estimator tables are not hash-checked | File permissions; extend checks |
| T17 | Ledger file modification | Local user / malware | Record integrity | `store/ledger.jsonl` | Edit, delete or reorder lines | `verify_chain()`; refuse to open | Full rewrite with recomputed hashes passes | External anchoring / signed checkpoints |
| T18 | SQLite/JSONL inconsistency | Crash | Index | Two writes | Crash between fsync and commit | `_recover()` re-indexes; refuses if SQLite ahead | Low | — |
| T19 | Dependency compromise | Supply chain | Whole app | PyPI/npm | Malicious release | Pins, lockfile, `pip-audit`, `npm audit`, Dependabot | Pins without hashes; actions pinned by tag | `--require-hashes`; pin actions by SHA |
| T20 | AI provider key exposure | Local access | Keys | `.env` | Read file | Git-ignored | Plaintext at rest | OS keychain / secret manager |
| T21 | Prompt injection | Uploaded / retrieved content | Agent output | LLM prompts | Text in facts steers the model | Templates, closed set, gate recompute; facts are structured | Model can still emit wrong-but-valid claims; gate catches only checkable ones | Keep LLM output non-authoritative |
| T22 | Malformed agent output | LLM | Pipeline | Tactician, verifier | Non-JSON, wrong shape | `parse_claims()`, retry once; `LLM._check()` refuses non-JSON; unknown votes → `cant_tell` | Low | — |
| T23 | Simulation hang | Engine bug / input | Availability | Node process | Infinite loop | 120 s timeout; process killed, never reused | Global lock blocks other engine calls up to 120 s | Per-call process or pool; CPU/memory limits |
| T24 | Insecure network exposure | Operator | Everything | `--host 0.0.0.0` | API reachable on LAN | Docker run line binds 127.0.0.1; Host allow-list | Mis-deployment defeats both | Deployment checklist (§19) |
| T25 | Leakage via errors / logs | Client | Paths, internals | `run.error` ledger record | Read tracebacks via `GET /api/ledger/lines` | Messages truncated | Tracebacks (last 1500 chars) stored in a world-readable ledger | Store traceback in a private log only |

---

## 6. Session Security

### 6.1 Implementation (`app/profiles.py`)

| Element | Implementation |
|---|---|
| Cookie name | `COOKIE = "ps_session"` |
| Token format | `"<profile_id>.<issued unix seconds>.<hex HMAC-SHA256>"` (`sign()`) |
| Profile ID | `P-` + 10 hex chars of `uuid4` (`login()`) |
| MAC input | `f"{profile_id}.{issued}"` with key `secret` |
| Verification | `unsign()`: `rsplit(".", 2)`; recompute; `hmac.compare_digest(good, mac)`; then `issued.isdigit()` and `time.time() - issued ≤ SESSION_DAYS × 86400` |
| Expiry | `SESSION_DAYS = 14`; cookie `max_age` = 14 days; server re-checks age |
| Secret | `load_secret()`: `PROOFSTRIKE_SECRET` env var if set; else `store/session.key` (64 hex chars from `secrets.token_hex(32)`) created once |
| Flags | `httponly=True`, `samesite="strict"`, `secure = (request.url.scheme == "https") or PROOFSTRIKE_SECURE_COOKIES == "1"` |
| Creation | `POST /api/session` with `{name, player_tag?}` (new profile) or `{profile_id}` (existing) |
| Lookup | `current()` → `unsign()` → `SELECT … FROM profiles WHERE id=?` |
| Deletion | `DELETE /api/session` → `response.delete_cookie(COOKIE)` |
| Invalid session | `require_profile()` → 401 "sign in with a local profile first" |
| Missing profile | A valid signature for a deleted/unknown profile ID → `current()` returns `None` → 401 |

Tests: `tests_py/test_profiles_worlds.py::test_signed_cookie_round_trip_and_tamper`, `::test_state_changing_endpoints_need_a_session`; `tests_py/test_security.py::test_session_cookie_flags` (with `PROOFSTRIKE_SECURE_COOKIES=1`), `::test_runs_need_a_session`. **TESTED.**

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as POST /api/session
    participant DB as SQLite profiles
    participant L as Ledger
    B->>A: name and optional tag, or profile_id
    alt profile_id given
        A->>DB: SELECT id
        DB-->>A: found or 404
    else new profile
        A->>A: validate name 1-40 chars, tag regex
        A->>DB: INSERT profile
        A->>L: append kind profile
    end
    A-->>B: Set-Cookie ps_session = id.issued.hmac, HttpOnly, SameSite Strict, Secure if HTTPS
    B->>A: later request with cookie
    A->>A: unsign: compare_digest, age within 14 days
    A->>DB: SELECT profile by id
    A-->>B: 200 or 401
```

### 6.2 Signing versus encryption

The token is **signed, not encrypted**. Anyone holding it can read the profile ID and issue time; they cannot change either without the key. HttpOnly prevents page JavaScript from reading it; it does not protect against malware on the machine.

### 6.3 Stateless design and its implications

* **Stateless:** there is no server-side session table. Validity = valid MAC + age + profile exists.
* **No revocation:** `DELETE /api/session` only asks the browser to drop the cookie; a copied token stays valid for up to 14 days. There is no revocation list and no session rotation.
* **Key rotation:** changing `PROOFSTRIKE_SECRET` or deleting `store/session.key` invalidates every session at once; there is no multi-key rotation.
* **Persistent key file:** `store/session.key` is plaintext, git-ignored, created with default file permissions (no explicit `chmod`). Anyone who can read it can mint sessions — but anyone who can reach the API can already sign in as any profile (§7), so the key protects little against a network attacker in the current design.
* **Not implemented:** CSRF tokens, session rotation, refresh tokens, MFA, passwords, account lock-out.
* **Local vs network deployment:** over plain HTTP on a network, `Secure` is off unless `PROOFSTRIKE_SECURE_COOKIES=1`, and the cookie travels in clear text. Behind a TLS-terminating proxy, `request.url.scheme` may be `http`, so the environment variable must be set explicitly (the app configures no proxy-header handling).

---

## 7. Profile Isolation and Authorisation

### 7.1 Model

* A profile is `{id, name (1–40 chars), player_tag (optional, regex TAG_RE ^#[0289PYLQGRJCUV]{3,12}$), created_at}` stored in SQLite `profiles` and appended to the ledger (kind `profile`).
* **Authentication:** none. `GET /api/profiles` returns every profile; `POST /api/session {"profile_id": "P-…"}` signs in as it.
* **Authorisation mechanisms:**
  * `require_profile` — a valid session for an existing profile (`app/profiles.py`).
  * `load_world(wid, prof)` — 404 unknown world, **403** if `worlds.profile_id ≠ prof.id`.
  * `require_owner(ledger, run_id, prof)` — reads the first ledger line of kind `profile` with `ref = "owner:<run_id>"` (written by `claim_run()` at `POST /api/runs`); 403 if another profile owns it. **Runs without an owner record (created before ownership existed) are open to every signed-in profile** (`app/ownership.py` docstring).

Tests: `tests_py/test_profiles_worlds.py::test_worlds_are_private_and_actions_are_explained_first`; `tests_py/test_seven_agents.py::test_another_profile_cannot_change_your_run`. **TESTED.**

```mermaid
flowchart TD
    R[Request with resource id] --> S{Valid ps_session and profile exists?}
    S -->|no| E401[401]
    S -->|yes| K{Resource type}
    K -->|world| W{worlds.profile_id equals profile?}
    W -->|no| E403W[403 world belongs to another profile]
    W -->|yes| OKW[Proceed]
    K -->|run mutation| O{Owner line exists?}
    O -->|no| OPEN[Proceed - legacy run is open]
    O -->|yes| M{Owner equals profile?}
    M -->|no| E403R[403 another profile started this run]
    M -->|yes| OKR[Proceed]
    K -->|run read, facts, ledger| PUB[No check - globally readable]
```

### 7.2 Route-level access-control matrix

Routers are mounted under `/api` (`app/main.py`). "Global" = not scoped to a profile.

| Method | Route | Auth | Profile scope | Ownership check | Validation | Evidence |
|---|---|---|---|---|---|---|
| GET | `/api/health` | None | Global | — | — | `app/main.py` `health()` |
| GET | `/api/about` | None | Global | — | — | `about()` |
| GET | `/api/rules` | None | Global | — | — | `rules_info()` |
| POST | `/api/account` | **None** | Global | — | `AccountReq {tag, api_token?}` (untyped strings) | `account()`; calls the game API with the server token |
| POST | `/api/account/typed` | None | Global | — | `form: dict` (untyped); errors → 422 | `account_typed()`; no persistence |
| POST | `/api/runs` | `require_profile` | Owner recorded | `claim_run()` | multipart; `th_level` 1–17; JSON shape checks; size + magic bytes | `start_run()` |
| GET | `/api/runs` | None | **Global** | — | — | `app/events.py` `runs()` |
| GET | `/api/runs/{run_id}` | None | **Global** | — | `RUN_ID_RE` | `run_summary()` |
| GET | `/api/runs/{run_id}/events` | None | **Global** | — | `RUN_ID_RE`, `after ≥ 0` | `run_events()` |
| GET | `/api/stream` | None | **Global** (all runs if no `run_id`) | — | `RUN_ID_RE` | `stream()` |
| GET | `/api/facts/{fact_id}` | None | **Global** | — | none on `fact_id` (parameterised SQL) | `get_fact()` |
| POST | `/api/facts/{fact_id}/correct` | `require_profile` | Owner | `require_owner()` | `Correction` (`kind: str` untyped, checked in `app/corrections.py` `KINDS`) | `correct()` |
| POST | `/api/ledger/verify` | **None** | Global | — | `VerifyReq {run_id?}` | `verify()` — **appends a `verify` ledger line and event when `run_id` is given and the chain is intact** |
| GET | `/api/receipts/{hash}/verify` | None | Global | — | — | `receipt_verify()` |
| GET | `/api/ledger/lines` | None | **Global — entire ledger** | — | — | `ledger_lines()` |
| POST | `/api/runs/{run_id}/baseline` | `require_profile` | Any signed-in | **None** | `RUN_ID_RE` | `baseline()` — any profile can trigger one model call per run (then cached) |
| POST | `/api/runs/{run_id}/approval` | `require_profile` | Owner | `require_owner()` | decision ∈ {approved, rejected}; note ≤ 500; run finished; one per run | `approval()` |
| GET | `/prep`, `/verify`, `/village`, `/live` | None | Global | — | — | not under `/api`, so no `Cache-Control: no-store` |
| GET | `/api/profiles` | None | **Global — all profiles, names and tags** | — | — | `app/profiles.py` `profiles()` |
| POST | `/api/session` | None | — | — | `SessionReq` (name 1–40; tag regex; `profile_id` free string) | `login()` |
| GET | `/api/session` | Cookie | Self | — | — | `session()` |
| DELETE | `/api/session` | None | Self | — | — | `logout()` |
| GET | `/api/worlds` | `require_profile` | Self | `WHERE profile_id=?` | — | `worlds()` |
| POST | `/api/worlds` | `require_profile` | Self | — | `WorldReq` (patterns, ranges); `run_id` free string | `create_world()` — `source=run` reads **any** run's `B-` facts |
| GET | `/api/worlds/{wid}` | `require_profile` | Self | `load_world()` | — | `get_world()` |
| POST | `/api/worlds/{wid}/explain` | `require_profile` | Self | `load_world()` | `PlaceReq` (`kind: str`, ints) | `explain()` |
| POST | `/api/worlds/{wid}/actions` | `require_profile` | Self | `load_world()` | `ActionReq.type` pattern | `act()` |
| POST | `/api/worlds/{aid}/attack/{did}` | `require_profile` | Self (both) | `load_world()` ×2 | — | `attack()` |
| GET | `/api/strategy/model` | None | Global | — | — | `app/strategy_api.py` `model()` |
| POST | `/api/runs/{run_id}/outcome` | `require_profile` | Owner | `require_owner()` | `OutcomeReq` stars 0–3, pct 0–100, note ≤ 300 | `report()` — trains the **global** estimator |
| GET | `/api/runs/{run_id}/explain` | None | Global | — | — | `explain()` |
| GET | `/api/runs/{run_id}/callouts` | None | Global | — | — | `callouts()` |
| POST | `/api/runs/{run_id}/replan` | `require_profile` | Owner | `require_owner()` | `ReplanReq` after_s 0–600, delay_s −60–60 | `replan()` |
| POST | `/api/village/plan` | `require_profile` | Self | — (no resource ID) | `VillageReq` (bounded lists and numbers) | `app/village_api.py` `plan()` |
| GET | `/api/agents`, `/api/agents/{key}` | None | Global | — | key ∈ `AGENT_KEYS` | `app/agent_stats.py` |
| GET | `/api/kb`, `/api/kb/lookup` | None | Global | — | — | `app/kb_api.py` |

### 7.3 Findings

* **IDOR on worlds:** mitigated (403). **TESTED.**
* **Run mutations:** mitigated for owned runs; legacy runs open.
* **Run reads are global:** any client (no session) can read every run's claims, verdicts, events, facts and the full ledger, including every profile's `name`, `player_tag`, world actions and `run.error` tracebacks (`GET /api/ledger/lines`). This is deliberate (the browser re-verifies the whole chain), but it means "profile isolation" covers worlds and run mutations only.
* **Shared global state:** the strategy `Estimator` is one model for all profiles; any profile's reported outcomes change predictions for everyone.
* **Unauthenticated writes:** `POST /api/ledger/verify` (ledger append), `POST /api/session` (profile creation + ledger append), `POST /api/account` (outbound game-API call with the server's `COC_API_TOKEN`).

---

## 8. Upload Security

### 8.1 Controls (verified values)

| Control | Value / behaviour | Source |
|---|---|---|
| Screenshot size limit | `MAX_SCREENSHOT = 15 MiB` | `app/security.py` |
| Video size limit (HTTP layer) | `MAX_VIDEO = 200 MiB` | `app/security.py` |
| Video size limit (decoder) | `MAX_BYTES = 80 MiB` → `VideoError` → 422 | `vision/video.py` `best_frame()` |
| Bounded read | `upload.file.read(limit + 1)`; empty → 422; > limit → 413 | `read_bounded()` |
| Exactly one file | screenshot XOR video, else 422 | `start_run()` |
| Image magic bytes | PNG `\x89PNG\r\n\x1a\n` or JPEG `\xff\xd8\xff`, else 415 | `is_image()` |
| Video type check | **None** — no magic bytes or container check; OpenCV decides | `best_frame()` |
| Client content type / filename | Not used (neither trusted nor checked) | `start_run()` |
| Decoding | `cv2.imdecode` (`vision/redact.py` `decode()`), `cv2.VideoCapture` on a temp file | — |
| Temp files | `tempfile.mkstemp(suffix=".video")`, removed in `finally` | `best_frame()` |
| Frames | `SAMPLES = 24` evenly sampled; sharpest kept; `TRACK_FRAMES = 8` kept for tracking | `vision/video.py` |
| Redaction | fixed-fraction regions blurred (kernel 51): player banner, resources, chat tab, bottom corners (`REDACT_AREAS`) before detection; each tracked video frame redacted before detection | `vision/redact.py` `redact()`; `start_run()` |
| Retention | The API path does not write the upload or redacted image to disk; the image's SHA-256 is recorded | `start_run()`; `agents/scout.py` |
| Inference cost | Every accepted upload runs the detector (once per image; up to 8 more for video) and starts a pipeline thread | `start_run()` |

Tests: `tests_py/test_security.py::test_upload_must_really_be_an_image` (GIF → 415), `::test_oversize_upload_is_refused` (> 15 MB → 413), `::test_bad_form_fields_are_422_not_500`; `tests_py/test_video.py::test_bad_videos_are_refused`; `tests_py/test_redact.py::test_redact_blurs_text_areas_only`. **TESTED.**

```mermaid
flowchart TD
    U[POST /api/runs multipart] --> RL{Rate limit: write and run buckets}
    RL -->|over| E429[429 Retry-After]
    RL --> AU{require_profile}
    AU -->|no| E401[401]
    AU --> ONE{Exactly one of screenshot or video}
    ONE -->|no| E422a[422]
    ONE --> FORM{th_level 1-17, account JSON object, taps two points}
    FORM -->|bad| E422b[422]
    FORM -->|video| RV[read_bounded 200 MB into memory]
    RV -->|over| E413v[413]
    RV --> BF[best_frame: over 80 MB rejected, temp file, OpenCV decode, temp file removed]
    BF -->|VideoError| E422c[422]
    FORM -->|screenshot| RS[read_bounded 15 MB into memory]
    RS -->|over| E413s[413]
    RS --> MG{PNG or JPEG magic bytes}
    MG -->|no| E415[415]
    BF --> RD[redact: cv2.imdecode and blur fixed regions]
    MG --> RD
    RD -->|unreadable| E422d[422]
    RD --> DT[Detector on redacted image]
    DT --> RUN[claim_run, start pipeline thread, 202]
```

### 8.2 What the checks do and do not establish

* A file name or client MIME type is attacker-chosen; magic bytes are a better first filter, but they only prove the first bytes look like PNG/JPEG. The remainder is still parsed by OpenCV's native decoders.
* **Decompression bombs:** the app sets no pixel-dimension or frame-count limit of its own. OpenCV has internal defaults, but they are not configured or tested in this repository (**UNVERIFIED** protection).
* **Malformed media:** native decoder vulnerabilities remain reachable by a signed-in uploader. There is no decoding sandbox.
* **Malware scanning:** none.
* **Redaction** is geometric, not text-aware; text outside the five regions (e.g. different aspect ratios, overlays) is not blurred. It is a privacy aid, not a guarantee.
* **Memory:** "bounded" means at most `limit + 1` bytes; for video that is up to ~200 MiB per request held in memory, although only ≤ 80 MiB is accepted.

### 8.3 Discrepancy with `SECURITY.md`

`SECURITY.md` lists "200 MB video" as the limit. The effective accepted maximum is 80 MiB (`vision/video.py` `MAX_BYTES`); 200 MiB is only the read cap.

---

## 9. Rate Limiting and Availability Protection

### 9.1 Implementation (`app/security.py` `RateLimit`)

| Property | Value |
|---|---|
| Algorithm | Sliding window log: a `deque` of monotonic timestamps per `(bucket, client)`; entries older than 60 s are dropped |
| Window | 60 seconds |
| Methods counted | `POST`, `PUT`, `PATCH`, `DELETE` (GET/HEAD/OPTIONS are never limited) |
| Buckets | `write` (all counted methods): default **240/min** (`PROOFSTRIKE_RATE_WRITES`); `run` (`POST /api/runs` only, in addition to `write`): default **20/min** (`PROOFSTRIKE_RATE_RUNS`) |
| Client key | `request.cookies.get("ps_session")` — **the raw, unverified cookie string** — else `request.client.host` |
| Storage | In-process `defaultdict(deque)`; keys are never evicted |
| Concurrency | One `threading.Lock` around the check |
| Response | `429 {"detail": "too many requests: limit N per minute"}`, `Retry-After: max(1, int(wait) + 1)` |
| Persistence | None; reset on restart |

Test: `tests_py/test_security.py::test_rate_limit_returns_429` (limit 3: requests 4–5 get 429; `Retry-After ≥ 1`). **TESTED** for the basic behaviour only.

```mermaid
flowchart TD
    Q[Request] --> M{Method is POST, PUT, PATCH or DELETE?}
    M -->|no| PASS[Pass to next middleware]
    M -->|yes| K[Key = ps_session cookie value, else client IP]
    K --> B[Buckets: write, plus run for POST /api/runs]
    B --> L[Lock; drop timestamps older than 60 s]
    L --> C{Count at or above limit?}
    C -->|yes| R[429 with Retry-After]
    C -->|no| A[Record timestamp] --> PASS
```

### 9.2 Scope and limitations

* **Per-process, in-memory** — not distributed, not persistent. With several Uvicorn workers each enforces its own limit.
* **Neither strictly per-user nor per-IP:** per *cookie string* when one is sent. Because the cookie is not verified, **a client can obtain a fresh bucket for every request by sending a different random `ps_session` value**; this bypasses the limit for every endpoint except those that also need a valid session (where the random cookie fails with 401 after being counted).
* **Proxies:** no `X-Forwarded-For` handling; behind a reverse proxy, all cookie-less clients share the proxy's IP.
* **Memory growth:** keys are retained indefinitely; many distinct cookie values grow the dictionary.
* **Unlimited reads:** `GET /api/ledger/lines` (reads and returns the whole file), `GET /api/agents` (benchmark median 125 ms) and long-lived SSE streams (`/api/stream`, queue size 10 000 per subscriber) are not limited.
* **No concurrency cap on runs:** each accepted run is a daemon thread; engine calls are serialised by one global lock (`sim/engine.py` `_lock`).

---

## 10. CORS and Browser Security

### 10.1 Middleware stack

Registered in `app/main.py` `create_app()` in this order: `CORSMiddleware`, `RateLimit`, `TrustedHostMiddleware`, `SecurityHeaders`. Starlette makes the last-added middleware the outermost, so a request passes **SecurityHeaders → TrustedHost → RateLimit → CORS → route**. Consequences: requests with a foreign `Host` are rejected before rate limiting; `429` responses are produced outside CORS and therefore carry no CORS headers (a browser shows them as network errors); security headers are added to every response, including 400/429.

### 10.2 CORS (`CORSMiddleware`)

| Setting | Value |
|---|---|
| `allow_origins` | `http://localhost:5173`, `http://127.0.0.1:5173` |
| `allow_methods` | `GET`, `POST`, `DELETE` |
| `allow_headers` | `Content-Type` |
| `allow_credentials` | `True` |

CORS is a **browser-enforced read policy**, not authentication: it stops other origins' scripts from reading responses (and from sending non-simple requests without a successful preflight). It does nothing against `curl` or any non-browser client. Cross-site "simple" requests (e.g. a `multipart/form-data` form POST) are still *sent*; they are blocked from session-protected routes only because SameSite=Strict withholds the cookie. No CSRF token or `Origin` check exists.

### 10.3 Security headers (`SecurityHeaders`, `HEADERS`)

Applied with `setdefault` to every response from the API process.

| Header | Value | Protects | Does not protect |
|---|---|---|---|
| `X-Content-Type-Options` | `nosniff` | MIME sniffing of JSON/images | — |
| `X-Frame-Options` | `DENY` | Framing (clickjacking) of API responses | The frontend, served separately |
| `Content-Security-Policy` | `default-src 'none'; frame-ancestors 'none'` | Script/resource loading if an API response were rendered as HTML | The frontend's own pages (Vite dev server); there is no CSP for the SPA in this repository |
| `Referrer-Policy` | `no-referrer` | Referrer leakage | — |
| `Cross-Origin-Resource-Policy` | `same-origin` | Cross-origin embedding of API resources | — |
| `Permissions-Policy` | `camera=(), microphone=(), geolocation=()` | Feature access | — |
| `Cache-Control` | `no-store` on paths starting `/api` unless already set (SSE sets `no-cache`) | Caching of session-bound data | `/prep`, `/verify`, `/village`, `/live` |

Not present: `Strict-Transport-Security` (no HTTPS in the app), `Cross-Origin-Opener-Policy`. The CSP is a deny-all policy suitable for a JSON API; it is **not** a CSP for the web application. Test: `tests_py/test_security.py::test_security_headers_on_api`.

### 10.4 Host allow-list

`TrustedHostMiddleware(allowed_hosts=allowed_hosts())`, default `localhost,127.0.0.1`, configurable with `PROOFSTRIKE_ALLOWED_HOSTS`. Defends against DNS rebinding. Test: `tests_py/test_seven_agents.py::test_a_foreign_host_name_is_refused`.

---

## 11. Input Validation and API Security

* **Pydantic request models:** `SessionReq`, `WorldReq`, `PlaceReq`, `ActionReq` (`app/profiles.py`); `AccountReq`, `Correction`, `VerifyReq`, `ApprovalReq` (`app/main.py`); `ReplanReq`, `OutcomeReq` (`app/strategy_api.py`); `VillageReq`, `UpgradeIn`, `WarIn`, `Cost` (`app/village_api.py`). Bounded strings, numeric ranges, regex patterns and list lengths are used in `WorldReq`, `ReplanReq`, `OutcomeReq`, `VillageReq`.
* **Weaker spots:** `AccountReq.tag`/`api_token`, `Correction.kind`/`cls`, `PlaceReq.kind`, `ActionReq.kind`/`id`, `SessionReq.profile_id`, `WorldReq.run_id`, and `account_typed(form: dict)` have no length or pattern constraints at the HTTP layer; most are checked downstream (`app/corrections.py` `KINDS`, the engine's own validation, `typed_player_facts()`), but not uniformly. `ApprovalReq.decision` and `note` are validated by hand.
* **Internal records** use `Strict` models with `extra="forbid"` (`core/schemas.py`) and every event envelope is validated against `contracts/events.schema.json` before it is written.
* **Malformed payloads:** FastAPI returns 422 for model violations; `start_run()` converts JSON/shape errors to 422 (tested).
* **SQL:** all queries use `?` parameters. The two f-string queries interpolate allow-listed identifiers only (`Ledger.upsert_run()` field allow-list; `core/receipt.py` `_latest_hash()` table name from internal callers).
* **Run IDs** are checked with `RUN_ID_RE = ^(R|DEV)-[0-9]{8}-[0-9]{4}$` on most run routes; `app/strategy_api.py` routes rely on `ledger.run()` lookup instead (parameterised, so no injection).
* **Error responses** sometimes include exception text (e.g. `detector not available: {exc}`, `ordinary model unavailable: {exc}`).

Schema validation establishes shape, not authority or business correctness: e.g. a valid `ReplanReq` is still checked for ownership and for timeline consistency (`TIM.check()`).

---

## 12. Secret Management and Configuration

| Secret / setting | Where | Loading | Fallback | In git? |
|---|---|---|---|---|
| `TACTICIAN_API_KEY`, `VERIFIER_API_KEY`, `VISION_API_KEY` | `.env` / environment | `agents/llm.py` `route_for()`; `load_dotenv(ROOT / ".env")` | Missing → `LLMUnavailable("no API key")`; Ollama fallback | `.env` ignored; `.env.example` has empty values |
| `COC_API_TOKEN` | `.env` | `sources/account.py` `CocApi` | Missing → `SourceError`; typed form or cached snapshot | Ignored |
| `PROOFSTRIKE_SECRET` | environment | `app/profiles.py` `load_secret()` | `store/session.key` generated | Not in `.env.example`; `store/session.key` ignored |
| Player API token (per request) | request body of `POST /api/account` | forwarded to `POST /players/{tag}/verifytoken` | — | Not stored by this endpoint |

* **Transmission:** Groq key in `Authorization: Bearer`; Gemini key in `x-goog-api-key` header (not URL); game API token in `Authorization: Bearer`.
* **Exposure checks:** `/api/health` returns only `keys_present` booleans. LLM failures are logged as `role`, `provider` and the exception (`log.warning`), with HTTP errors reduced to `HTTP <status>`; keys are not logged in the code paths reviewed.
* **At rest:** all secrets are plaintext files; nothing is encrypted at rest.
* **Rotation:** provider keys — edit `.env` and restart; session key — replace and all sessions end; no automated rotation.
* **CI scanning:** `tools/forbidden_scan.py` (run in CI) searches tracked and new files for four key patterns (`gsk_…`, `AIza…`, `sk-…`, JWT-like) and checks that `.env` is ignored; `.pre-commit-config.yaml` adds `detect-private-key` locally (opt-in). No dedicated secret scanner (e.g. history scanning) is configured.
* **Gaps:** `PROOFSTRIKE_SECRET`, `PROOFSTRIKE_SECURE_COOKIES`, `PROOFSTRIKE_RATE_*` are not documented in `.env.example`; `data/demo/` (player snapshot cache, `sources/account.py` `CACHE_DIR`) is **not** in `.gitignore`.

---

## 13. Ledger Integrity and Audit Security

### 13.1 Design (`core/ledger.py`, `core/canonical.py`, `core/receipt.py`)

* **Record:** `{"seq", "ts", "run_id", "kind", "ref", "body", "prev_hash", "hash"}`; `kind` ∈ `KINDS` (25 values).
* **Canonical serialisation:** sorted keys, no whitespace, UTF-8 kept, numbers formatted as JavaScript `JSON.stringify` would (`js_number()`), integers limited to ±(2⁵³−1), NaN/∞ rejected.
* **Hash:** `hash = SHA-256(canonical_json(line minus "hash"))` (`line_hash()`); `prev_hash` of line 1 = `GENESIS_HASH` (64 zeros).
* **Append:** under `threading.RLock`: write line, `flush()`, `os.fsync()`, then SQLite insert + commit (`append()`). The parent directory is not fsynced.
* **Recovery on open** (`_recover()`): `verify_chain()`; broken → `LedgerError` (application does not start); SQLite max seq > file lines → `LedgerError`; SQLite behind → re-index missing lines.
* **Live verification:** `Ledger.verify()` = `verify_chain()` + every file line's hash compared with the SQLite `ledger` row. Exposed as `POST /api/ledger/verify`, `GET /verify`, and at the end of every run (`ledger.verify` event).
* **Receipts:** `receipt_hash = SHA-256(canonical_json({run_id, fact_hashes, verdict_hashes, rules_hash, image_hash}))`; `verify_receipt()` re-finds each referenced line by hash, re-hashes it, recomputes the receipt and re-verifies the chain.
* **Browser verification:** `frontend/src/ledger/verifyChain.ts` `verifyChain()` re-implements canonical JSON and SHA-256 over `GET /api/ledger/lines`; parity is tested with shared vectors `contracts/ledger_vectors.json` (`tests_py/test_ledger.py::test_vectors_file_matches`, `frontend/src/ledger/verifyChain.test.ts`).

Illustrative record (fictional values, hashes shortened for display — real hashes are 64 hex characters):

```json
{"body":{"id":"B-001","kind":"base.building","subject":"cannon","status":"accepted","...":"..."},
 "hash":"9f2c…e41a","kind":"fact","prev_hash":"07ab…33d0","ref":"B-001",
 "run_id":"R-20990101-0001","seq":42,"ts":"2099-01-01T00:00:00.000Z"}
```

```mermaid
flowchart TD
    A[EventBus.emit or record] --> B[Ledger.append under RLock]
    B --> C[Check kind in KINDS]
    C --> D[Build line with seq, ts, run_id, kind, ref, canonical body, prev_hash]
    D --> E[hash = SHA-256 of canonical line without hash]
    E --> F[Append to ledger.jsonl, flush, fsync]
    F --> G[Index into SQLite and commit]
    G --> H[Update head and seq]
    S[Startup] --> V[verify_chain on file]
    V -->|broken| X[LedgerError - app refuses to start]
    V -->|ok| Y{SQLite rows vs file lines}
    Y -->|SQLite ahead| X
    Y -->|SQLite behind| Z[Re-index missing lines]
    Y -->|equal| OK[Open]
    W[POST /api/ledger/verify] --> V2[verify_chain plus SQLite hash cross-check]
    V2 --> RES[ok, checked, broken_at, reason, head]
```

Tests: `tests_py/test_ledger.py` — `test_chain_links`, `test_verify_ok_and_tamper`, `test_verify_catches_deleted_and_recomputed_line`, `test_edit_with_recomputed_hash_breaks_next_link`, `test_refuses_to_open_broken_chain_and_sqlite_mismatch`, `test_recovers_lines_missing_from_sqlite`, `test_unknown_kind_rejected`, `test_receipt_roundtrip_and_tamper`; `tests_py/test_ledger_threads.py`; `tools/tamper_demo.py`. **TESTED.**

### 13.2 Guarantees

**Can establish:**
* Whether the inspected JSONL file is internally consistent (contiguous `seq`, correct `prev_hash` links, each line matches its hash).
* Whether a line was edited, removed, inserted or reordered — *unless* every later line was also rewritten with recomputed hashes.
* Whether SQLite `ledger` rows match the file's hashes.
* Whether a receipt still matches the lines it references.

**Cannot independently establish:**
* That recorded facts were true, the detector was right, or an LLM claim was sound (`PROOF_WORDING`).
* That the file was not **entirely rewritten** (or truncated together with SQLite) by someone controlling the machine: there is no key, signature or external anchor; anyone can recompute every hash.
* That the verifier itself (Python or browser code, served by the same host) was not replaced.
* **Truncation:** removing the last *n* lines from both the file and SQLite leaves a valid chain. Truncating only the file is detected at start-up (SQLite ahead).

### 13.3 Operational considerations

* **Permissions:** files are created with default permissions; no restriction is applied.
* **Concurrent writers:** one process-wide lock; two processes (e.g. multiple Uvicorn workers, or a tool running alongside the server) writing the same store would interleave `seq` values and break the chain. There is no file lock.
* **Unauthenticated appends:** `POST /api/ledger/verify` with a valid `run_id` appends a line without a session.
* **Backup/restore:** no tooling; restoring an older `ledger.jsonl` without the matching SQLite fails at start-up (SQLite ahead) — a safe failure, but recovery is manual.
* **Not tamper-proof:** the correct term is *tamper-evident against partial edits*. Future improvements: periodic signed checkpoints of `head` with a key kept off the host, or publication of `head` to an external timestamping/transparency service.

---

## 14. Privacy and Data Minimisation

| Data | Handling | Source |
|---|---|---|
| Game credentials | Never requested or stored | `app/profiles.py` docstring; `LIMITS` |
| Player API token (ownership proof) | Accepted in `POST /api/account` body, forwarded to the official API, not persisted by that endpoint | `app/main.py` `account()`; `sources/account.py` `verify_player_token()` |
| Profile name, player tag | Plaintext in SQLite `profiles` **and** in the append-only ledger (kind `profile`); readable via `GET /api/profiles` and `GET /api/ledger/lines` | `app/profiles.py` `login()` |
| Uploaded screenshots / videos | Redacted before detection; not written to disk by the API path; video briefly in an OS temp file; SHA-256 recorded | `app/main.py`; `vision/video.py` |
| Corrections | Appended to `data/corrections/<image_hash>.jsonl` for retraining (git-ignored) | `app/corrections.py` |
| Account facts | Player snapshots cached in `data/demo/player_<tag>.json` (not git-ignored) | `sources/account.py` |
| LLM prompts and answers | Cached in plaintext `store/llm_cache/<sha256>.json` (git-ignored) | `agents/llm.py` |
| External AI transmission | Tactician (default Groq) receives `facts_brief()` text; verifier (default Gemini) receives cited fact values and the claim; wording model receives verdict text. **Images are not sent to an external model in the HTTP API path** because `vision/crosscheck.py` is not wired in `app/main.py` | `agents/tactician.py`, `agents/verifier.py`, `agents/reviewer.py` |
| Official game API | Receives player tag (and clan tag for village wars) | `sources/account.py` |
| Logs / events | Events and ledger lines are world-readable through the API; `run.error` stores traceback tails | `agents/loop.py` |
| Retention / deletion | No endpoint deletes profiles, worlds, runs or ledger lines; the append-only ledger cannot erase a profile name without breaking the chain | — |

Not all data stays local: fact text derived from screenshots and account data is sent to the configured LLM providers.

---

## 15. AI-Specific Security

| Risk | Mitigation in code | Limitation |
|---|---|---|
| Prompt injection via uploaded content | Images are not given to an LLM in the API path; the Tactician sees structured fact lines (`facts_brief()`), whose free-text fields are detector class names and typed account values | Typed account values and Rules Pack text reach prompts; no input sanitisation for instructions |
| Injection via retrieved content | Knowledge-base lookups feed the pipeline as structured rule IDs, not prompt text (stage 3) | — |
| Untrusted OCR / visual text | No OCR in the pipeline; timer OCR "is not built" (`/village` note) | — |
| Hallucinated recommendations | Closed claim templates; gate recompute; agreement matrix; opinion/hidden-risk never accepted | A plausible but unchecked `opinion` is shown as disputed text; the attack plan is engine-derived, not LLM-derived |
| Malformed outputs | `parse_claims()`, one retry, `TacticianFailed`; `LLM._check()` refuses non-JSON when JSON was asked and never caches it; verifier votes outside `VOTES` → `cant_tell`; `safe_wording()` | — |
| Tool misuse | LLMs have no tools; they return text only | — |
| Provider key exposure | Header transmission; health reports booleans only | Plaintext `.env` |
| Data sent to providers | Documented in §14 | No per-user opt-out switch other than leaving keys unset |
| Weak separation of model output and verification | Verdict is decided by code before wording; wording can't flip it; second verifier must be a different provider (`NotIndependent`) | The verifier is still an LLM and the gate only covers checkable templates |

The claim gate reduces the impact of hallucination and injection on *accepted* claims; it does not prevent either.

---

## 16. Simulation and Process Isolation (`sim/engine.py`)

| Property | Implementation |
|---|---|
| Process boundary | Separate Node.js process running `sim/engine.mjs` (`--serve`, one JSON line in / one out) |
| Invocation | `subprocess.Popen([node, BUNDLE, "--serve"])` — fixed arguments, no shell |
| Concurrency | One global `_lock`; calls are serialised |
| Timeout | `call(op, timeout=120.0)`; a reader thread is joined with the timeout |
| Hang / death | `_stop()` kills the process; it is **never reused**; next call starts a fresh one; `EngineError` raised |
| One-shot mode | `PROOFSTRIKE_ENGINE_ONESHOT=1` → `subprocess.run(..., timeout=…)` |
| Output handling | Reply parsed as JSON; `ok: false` → `EngineError` with the engine's message |
| stderr | Discarded in serve mode (`DEVNULL`) |
| Resource limits | **None** (no CPU, memory or file limits) |
| Sandboxing | **None** — same user and filesystem access as the API; Docker image runs as non-root `appuser` |

Test: `tests_py/test_engine.py::test_persistent_engine_is_reused_and_recovers`, `::test_unknown_op_is_an_error`.

---

## 17. Dependency and Supply-Chain Security

| Item | State |
|---|---|
| Python pins | `requirements.txt` pins exact versions (`==`), no hashes |
| npm | `frontend/package-lock.json`; CI uses `npm ci` |
| CI audits | `pip-audit -r requirements.txt` (backend job); `npm audit --omit=dev --audit-level=high` (frontend job) |
| Updates | `.github/dependabot.yml`: pip, npm (`/frontend`), github-actions — weekly |
| Static checks | `ruff check .`, `tools/forbidden_scan.py`, ESLint, `tsc --noEmit` |
| CI permissions | `permissions: contents: read` |
| Action pinning | By major tag (`actions/checkout@v4`, etc.), not commit SHA |
| Extra index | PyTorch CPU wheel index (`--extra-index-url https://download.pytorch.org/whl/cpu`) — dependency-confusion exposure if a package name exists on both indexes |
| Docker | `python:3.13-slim` base by tag; `apt-get install nodejs` unpinned |

No current audit output is stored in the repository, so **no claim is made about the present vulnerability status**. `SECURITY.md` mentions only `npm audit`; CI also runs `pip-audit`. Note that `npm audit --omit=dev` does not audit the development toolchain (Vite, test tools) that runs on developer machines.

---

## 18. Security Testing and Evidence

| Security control | Relevant test | Evidence | Result | Confidence / limitation |
|---|---|---|---|---|
| Security headers | `test_security.py::test_security_headers_on_api` | Unit/integration (TestClient) | Recorded passing suite 2026-12-04; not re-run here | Checks 4 headers on one route |
| Cookie flags | `test_security.py::test_session_cookie_flags` | Integration | As above | Only with `PROOFSTRIKE_SECURE_COOKIES=1` |
| Cookie signing / tamper | `test_profiles_worlds.py::test_signed_cookie_round_trip_and_tamper` | Unit | As above | Expiry path not asserted (UNVERIFIED by test) |
| Session required | `test_security.py::test_runs_need_a_session`; `test_profiles_worlds.py::test_state_changing_endpoints_need_a_session` | Integration | As above | — |
| World isolation | `test_profiles_worlds.py::test_worlds_are_private_and_actions_are_explained_first` | Integration | As above | — |
| Run ownership | `test_seven_agents.py::test_another_profile_cannot_change_your_run` | Integration | Untracked test; not in recorded evidence | — |
| Host allow-list | `test_seven_agents.py::test_a_foreign_host_name_is_refused` | Integration | Untracked test | — |
| Magic bytes / size | `test_security.py::test_upload_must_really_be_an_image`, `::test_oversize_upload_is_refused` | Integration | Recorded passing | Screenshot path only |
| Form validation | `test_security.py::test_bad_form_fields_are_422_not_500` | Integration | Recorded passing | 4 cases |
| Video refusal | `test_video.py::test_bad_videos_are_refused` | Unit | Recorded passing | No decoder-bomb case |
| Redaction | `test_redact.py::test_redact_blurs_text_areas_only` | Unit | Recorded passing | Geometry only |
| Rate limit | `test_security.py::test_rate_limit_returns_429` | Unit (isolated app) | Recorded passing | Cookie-rotation bypass not tested |
| Ledger integrity | `test_ledger.py` (11 tests), `test_ledger_threads.py`, `verifyChain.test.ts` | Unit | Recorded passing (ledger threads test untracked) | Full-rewrite attack is out of scope by design |
| Event contract | `test_events.py::test_contract_rejects_bad_payload_before_ledger_write` | Unit | Recorded passing | — |
| Engine timeout / recovery | `test_engine.py::test_persistent_engine_is_reused_and_recovers` | Integration (needs Node) | Recorded passing | No resource-limit test |
| Secret / read-only scan | `tools/forbidden_scan.py` | Static, in CI | Output in `governance/evidence/backend/forbidden_scan.txt` | Regex-based |
| Dependency audit | `pip-audit`, `npm audit` in CI | CI | No stored output | Point-in-time |
| Manual review | This document | Manual | — | Single reviewer, static |
| Penetration test | — | **None exists** | — | — |

"Recorded passing" refers to `governance/evidence/backend/pytest.txt` ("93 passed (2 reruns)"), which also notes one earlier unidentified failure.

---

## 19. Deployment Security

### 19.1 Currently supported deployment

* One user, one machine: `python -m uvicorn app.main:app --port 8000` (binds 127.0.0.1 by default) with the Vite dev server on `localhost:5173`; or Docker published on `127.0.0.1:8000` only (Dockerfile comment), running as `appuser`, with `store/` and `models/` as bind mounts.
* HTTP only; `Secure` cookies off; session key file auto-generated; one Uvicorn worker.

### 19.2 Requirements before any network exposure

| # | Item | Why |
|---|---|---|
| 1 | Add real authentication (passwords/OIDC) and require a session on every read endpoint | §7 |
| 2 | Serve over HTTPS (reverse proxy) and set `PROOFSTRIKE_SECURE_COOKIES=1`; add HSTS at the proxy | §6.3 |
| 3 | Set a strong `PROOFSTRIKE_SECRET` from a secret store; plan rotation | §6, §12 |
| 4 | Set `PROOFSTRIKE_ALLOWED_HOSTS` to the real host name; update CORS origins in `app/main.py` | §10 |
| 5 | Replace the rate-limit key with a verified identity or proxy-aware client IP; move limits to a shared store if more than one worker | §9 |
| 6 | Run a single worker (ledger has no inter-process lock) or redesign ledger writing | §13.3 |
| 7 | Restrict file permissions on `store/`, `data/`, `.env` | §12, §13 |
| 8 | Stop storing tracebacks in the ledger | T25 |
| 9 | Back up `store/ledger.jsonl` and `store/proofstrike.db` together, consistently | §13.3 |
| 10 | Cap concurrent runs and upload decoding; consider sandboxed decoding | §8, §9 |

---

## 20. Security Gap Register

Rating method: **Risk** = likelihood in the documented or a plausible mis-deployment; **Impact** = effect on confidentiality, integrity or availability; **Priority** P1 (fix before any network exposure) → P3 (hardening).

| ID | Security gap | Evidence | Risk | Impact | Priority | Recommended mitigation | Verification method |
|---|---|---|---|---|---|---|---|
| G1 | No authentication; any client can list profiles and sign in as any of them | `app/profiles.py` `profiles()`, `login()` | High if exposed | High (integrity of owned data) | P1 | Credentials or OIDC; remove `profile_id` sign-in | Test: sign-in as another profile fails |
| G2 | Global read access to runs, facts, events and full ledger (names, tags, tracebacks) | §7.2 | High if exposed | Medium (confidentiality) | P1 | Session + ownership on reads; redacted public verification view | Route-matrix tests |
| G3 | Rate limiter keyed on unverified cookie value | `RateLimit._client()` | High if exposed | Medium (availability) | P1 | Key on verified profile ID / proxy-aware IP | Test with rotating cookies |
| G4 | Unauthenticated writes: ledger verify append, profile creation, game-API calls | `verify()`, `login()`, `account()` | Medium | Medium | P2 | Require session; cap profile creation | Tests returning 401 |
| G5 | No session revocation or rotation; 14-day bearer tokens | `unsign()`, `logout()` | Medium | Medium | P2 | Server-side session table or revocation list; shorter TTL | Test: logged-out token rejected |
| G6 | Tracebacks stored in world-readable ledger | `agents/loop.py` `run.error` record | Medium | Low–Medium | P2 | Log privately; keep only a message | Inspect ledger after forced error |
| G7 | Upload decoding unsandboxed; no dimension/frame caps; video type unchecked; 200 MiB buffered for an 80 MiB limit | §8 | Medium | Medium | P2 | Single 80 MiB read cap; container allow-list; decode in a limited subprocess | Fuzz / oversized-dimension tests |
| G8 | No cap on concurrent runs; engine calls serialised behind one lock | `start_run()` threads; `sim/engine.py` `_lock` | Medium | Medium (availability) | P2 | Bounded worker pool and queue | Load test |
| G9 | Ledger rewrite or synchronized truncation undetectable | §13.2 | Low (needs local control) | High (audit integrity) | P2 | Signed checkpoints / external anchoring | Tamper demo against anchored head |
| G10 | No inter-process lock on ledger writes | `Ledger` RLock only | Low (single worker today) | High | P2 | File lock or single-writer service | Multi-process test |
| G11 | Files (session key, ledger, caches, `.env`) use default permissions; plaintext | `load_secret()`, `Ledger.__init__()` | Low–Medium | Medium | P3 | `0600`/`0700`; OS secret store | Permission check script |
| G12 | `data/demo/` player snapshots not git-ignored | `.gitignore`; `sources/account.py` `CACHE_DIR` | Low | Low (privacy) | P3 | Add to `.gitignore` | `git check-ignore` |
| G13 | No deletion / retention controls for profiles, worlds, runs, caches | §14 | Medium | Low–Medium (privacy) | P3 | Deletion endpoints; keep personal data out of the chained body (store a hash/reference) | Deletion test |
| G14 | No CSRF token / `Origin` check; reliance on SameSite + CORS | §10.2 | Low on localhost | Medium | P3 | `Origin` check on all writes | Cross-origin request test |
| G15 | Supply chain: no hash pinning; actions by tag; extra package index; unpinned apt Node | §17 | Low | High | P3 | `--require-hashes`; SHA-pinned actions; pin Node | CI policy check |
| G16 | Secret scanning is regex-only over the working tree | `tools/forbidden_scan.py` | Low | High | P3 | Add a history-aware secret scanner in CI | CI job |
| G17 | No monitoring, alerting or security logging | Repository-wide (assessment observation) | Medium if exposed | Medium | P3 | Structured access logs; alert on 401/403/429 spikes and verify failures | Log review |
| G18 | No independent security testing | No artefact | — | — | P2 before exposure | External penetration test | Report |
| G19 | No backup / disaster-recovery procedure | Repository-wide | Medium | Medium | P3 | Documented consistent backup of `store/` | Restore drill |
| G20 | `SECURITY.md` video limit (200 MB) differs from effective 80 MiB | §8.3 | — | Documentation | P3 | Align documentation and code | Review |

---

## 21. Security Architecture Diagrams

All eight required diagrams are present: (1) trust boundaries — §4; (2) session creation and verification — §6.1; (3) profile-scoped resource access — §7.1; (4) upload validation — §8.1; (5) rate limiting — §9.1; (6) ledger append and verification — §13.1; (7) control layers and (8) threat-to-control mapping — below. Planned controls are drawn dashed.

### 21.7 Security control layers

```mermaid
flowchart TB
    L1[Network: bind 127.0.0.1, Docker publishes on 127.0.0.1] --> L2
    L2[Middleware: SecurityHeaders, TrustedHost, RateLimit, CORS] --> L3
    L3[Identity: signed ps_session, require_profile] --> L4
    L4[Authorisation: load_world, require_owner] --> L5
    L5[Validation: Pydantic models, form checks, size and magic bytes] --> L6
    L6[Processing: redaction, templates, claim gate, engine timeout] --> L7
    L7[Record: ledger-first events, hash chain, receipts]
    P1[Planned: real authentication] -.-> L3
    P2[Planned: HTTPS and HSTS] -.-> L1
    P3[Planned: signed ledger checkpoints] -.-> L7
    P4[Planned: sandboxed media decoding] -.-> L6
```

### 21.8 Threat-to-control mapping

```mermaid
flowchart LR
    T1[Forged cookie] --> C1[HMAC-SHA256 and compare_digest]
    T3[Cross-site request] --> C2[SameSite Strict and CORS allow-list]
    T5[DNS rebinding] --> C3[TrustedHost allow-list]
    T7[Cross-profile world access] --> C4[load_world 403]
    T7b[Changing another profile's run] --> C5[require_owner 403]
    T9[Malicious image] --> C6[Size limit and magic bytes]
    T12[Write flooding] --> C7[Sliding-window limit]
    T17[Ledger edit] --> C8[Hash chain and startup refusal]
    T23[Engine hang] --> C9[Timeout and kill]
    T6[Profile impersonation] -.-> G1[No control - gap G1]
    T13[Rate-limit bypass] -.-> G3[No control - gap G3]
    T17b[Full ledger rewrite] -.-> G9[No control - gap G9]
```

---

## 22. Security Assessment and Conclusion

**Strengths.** Careful, well-tested integrity design for the decision record (canonical hashing shared with the browser, fsync-before-index, refusal to open a broken chain); a read-only product boundary enforced by a code scan; sensible local defaults (localhost Host allow-list, SameSite=Strict, HttpOnly, deny-all API CSP); explicit, honest wording about what the hash chain proves; bounded uploads with magic-byte checks; an engine bridge that never reuses a hung process.

**Implemented controls:** HMAC session signing; world ownership; run-mutation ownership; screenshot size and type checks; redaction; per-process write rate limit; security headers; Host allow-list; Pydantic validation; ledger chain, recovery, receipts, browser verification; engine timeout; CI lint, secret/read-only scan, `pip-audit`, `npm audit`, Dependabot.

**Partial controls:** profile isolation (worlds and run mutations only); rate limiting (bypassable key, writes only); upload hardening (no decoder sandbox or dimension caps); privacy (redaction yes, deletion no); secret management (ignored files, no encryption or rotation).

**Important residual risks:** no authentication (G1); global read access (G2); rate-limit bypass (G3); unauthenticated ledger and profile writes (G4); undetectable full ledger rewrite (G9).

**Deployment constraints:** single user, single machine, single worker, HTTP on localhost.

**Recommended remediation sequence:** G1 → G2 → G3 → G4/G5 → G6 → G7/G8 → G9/G10 → remaining P3 items; then an independent penetration test (G18).

**Overall maturity:** appropriate and above average for a local, single-user hackathon prototype; **not** production-hardened, not penetration-tested, and not certified against any standard. The ledger provides tamper-evidence for partial edits, not proof of truth and not tamper-proof storage.
