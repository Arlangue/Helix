# Helix security & privacy audit — 2026-12-11

Cell: `cell-kwm29z-mxj1v7tntr5` · Auditor agent: `GoldLake` · Scope: fresh full audit, report only

## Summary

Default loopback posture is strong for a dependency-free, single-user local app: strict
loopback bind, Host/Origin/custom-header guards on every POST, an allowlisted static
server, bounded/streamed ZIP extraction, exact PLINK BED validation, suppression of
access logging, and memory-only report state. No Critical issue was found in the
default configuration.

The material residual risks are (1) the explicitly opt-in `--allow-remote` mode, which
is an unauthenticated plaintext HTTP service by design, (2) retention/encryption of
uploaded DNA on disk being weaker in practice than the stated 24-hour policy, and
(3) resource exhaustion because uploads/sessions/threads have no time, count, or
global-size quotas.

| Severity | Count | IDs |
|---|---:|---|
| Critical | 0 | — |
| High | 1 | SEC-01 |
| Medium | 4 | SEC-02, SEC-03, SEC-04, SEC-05 |
| Low | 7 | SEC-06, SEC-07, SEC-08, SEC-09, SEC-10, SEC-11, SEC-12 |
| Info | 4 | SEC-13, SEC-14, SEC-15, SEC-16 |
| **Total** | **16** | |

Severity is assessed for the documented default (loopback, single user). SEC-01 is
High *conditional on* `--allow-remote`; several Medium/Low items become more serious
in that mode and say so.

## Method and scope

- Read `AGENTS.md` first and treated its non-negotiable constraints as the control
  baseline (loopback-only, no DNA/sample-ID logging, memory-only report state,
  keep guards/limits/validation).
- Read `server.py` (1222 lines) end-to-end in chunks; audited `start-helix.bat`
  (40 lines) in full.
- Ancillary checks only where the task required them: `app.js` POST/header and
  storage usage, `theme.js`/`language.js` storage values, `.gitignore`.
- Executed inert logic probes (pure functions only) and the test suite. No real
  genotypes, sample IDs, provider archives, `data/sessions/` contents, or
  `data/profiles/` contents were read, printed, or copied. Only synthetic/test
  data paths were exercised.
- No code was changed. This file is the only file written.

Verification runs:

- `python -m unittest tests.test_parsers.SecurityTests tests.test_parsers.ArchiveLimitTests tests.test_parsers.SessionPruneTests tests.test_parsers.PayloadTests -v` → 12 tests OK.
- `python -m unittest discover -s tests` → 119 tests OK (observed in output).

Relevant test anchors: `tests/test_parsers.py:618-661` (Host/Origin/CSRF),
`tests/test_parsers.py:664-719` (archive limits), `tests/test_parsers.py:722-746`
(session prune), `tests/test_parsers.py:594-604` (clear-all), `tests/test_parsers.py:607-615`
(session-ID typing).

---

## Findings

### SEC-01 — High (conditional) — `--allow-remote` exposes an unauthenticated, plaintext DNA service

**Evidence**

- Non-loopback bind is refused unless `--allow-remote` is passed: `server.py:1195-1200`.
- With the flag, only a stdout warning is printed: `server.py:1201-1205`; the flag help
  itself states there is no authentication and DNA is unencrypted: `server.py:1190-1192`.
- When a specific non-wildcard host is bound, that hostname is added to the allowed
  Host set (`server.py:1213-1216`), and `host_is_allowed` accepts it (`server.py:135-143`).
- There is no peer-address check, credential, token, or TLS anywhere in the request
  path: `request_is_allowed` checks only Host, Origin (if present), and the static
  `X-Helix-Request: 1` value (`server.py:177-193`, wired at `server.py:1039-1050`).
- Import accepts and stores an upload from any client that passes those checks
  (`server.py:1117-1156`), analyze returns findings for a known `sessionId`
  (`server.py:1158-1182`), and reset-all deletes every session (`server.py:1102-1104`).

**Impact**

Anyone who can reach a remotely bound instance can, with a trivial non-browser client
(curl): set `Host: 127.0.0.1:<port>` (or the bound IP) and `X-Helix-Request: 1`, omit
`Origin` (accepted, `server.py:160-161`), and thereby upload files, wipe all sessions
via reset-all, and — if they obtain a victim's session ID (sent in cleartext in the
import response, `server.py:1153`) — analyze and retrieve that victim's findings.
Every legitimate remote upload/analyze response also traverses the network in
plaintext HTTP, exposing genotypes, sample IDs, and session IDs to any on-path
observer. The Host check is a DNS-rebinding defense for browsers, explicitly not a
peer-authentication check (its own design; see Verified-good V-02).

**Recommendation**

Keep loopback-only as the supported posture. If remote exposure is ever a real
requirement, do not relax this flag alone: add TLS plus per-user authentication,
bind sessions to the authenticated client, rate-limit uploads, and only then revisit
`--allow-remote`. Document that on an untrusted/LAN network the flag must not be used
(steal/replay risk is total, not partial).

### SEC-02 — Medium — 24-hour retention is not enforced on the analyze path; prune only runs at startup and on import

**Evidence**

- Retention policy: directories older than 24h are removed (`server.py:80-95`).
- The hourly wrapper `prune_stale_sessions_if_due` (`server.py:101-108`) is invoked
  only from `import_file` (`server.py:1118`) and `main` startup (`server.py:1211`).
- `analyze` performs no prune and no session-age check; it trusts in-memory presence
  in `SESSIONS` (`server.py:1158-1166`). `reset`/`reset-all`/health/GET likewise
  never prune (`server.py:1052-1105`).
- Exit cleanup relies on `atexit` over in-memory sessions only (`server.py:67-70`,
  registered at `server.py:111`); a directory created by an import that is killed
  mid-flight before registration (`server.py:1150`) is not in `SESSIONS` and is only
  removed by a later prune once it is >24h old.
- `_last_prune` is set before pruning (`server.py:103-108`), so a failed/partial prune
  still suppresses the next attempt for an hour.

**Impact**

A session imported once can remain analyzable and on disk indefinitely in a
long-running server that receives no further imports — contrary to the 24-hour intent
and to UI copy describing storage “until you delete it or the server exits”
(`app.js:249`). Crash-orphaned partial uploads similarly persist until a future
startup/import prune. Longer-than-expected retention widens the window for disk
disclosure (SEC-03).

**Recommendation**

Enforce expiry where it matters: check/prune on analyze (and ideally on every POST),
store a creation/expiry timestamp per session in `SESSIONS`, and sweep orphan
directories under `SESSION_DIR` at startup regardless of the in-memory map. Update
the prune timestamp only after a successful sweep.

### SEC-03 — Medium — Uploaded DNA is stored unencrypted, duplicated, under inherited folder permissions

**Evidence**

- Sessions live at `data/sessions/<uuid>/` (`server.py:22-27`, created `server.py:1120-1121`)
  with no ACL/permission hardening in code.
- The original upload is kept (`server.py:1122-1143`) *and* ZIP members are extracted
  alongside it (`server.py:340-350`, `server.py:378-382`); raw uploads are themselves
  the dataset (`server.py:1146-1147`, path retained at `server.py:307`).
- Dataset paths are registered in memory (`server.py:1150`) and files remain until
  reset, prune, or clean exit (SEC-02).
- `.gitignore` correctly excludes the sensitive trees (`/data/sessions/`,
  `/data/profiles/`, `*.zip` at `.gitignore:2-6`; DB artefacts at `.gitignore:9-11`),
  so version-control leakage via this repo's defaults is covered — but that does not
  constrain OS sharing, backup, or cloud-sync of the project folder.

**Impact**

Any other local user/process able to read the project directory, any backup/sync tool
covering it, or any later disclosure of the folder obtains the full raw genotype
files (plus extracted copies) in plaintext for the retention window (SEC-02).
This is inherent to the current design and is acknowledged in `AGENTS.md`, but the
duplication (original + extracted) and inherited-ACL posture increase exposure
beyond the minimum necessary.

**Recommendation**

Minimize copies (delete the uploaded archive after successful extraction, or extract
to the dataset paths and discard the container), restrict the session directory ACL
to the current user where the platform allows it, and state retention accurately in
UI copy. Treat project-folder sharing/sync as a supported-configuration warning.

### SEC-04 — Medium — Resource exhaustion: no timeouts, thread/session quotas, or global disk budget

**Evidence**

- `ThreadingHTTPServer` serves each connection on a new thread (`server.py:1212`);
  no pool bound, request socket timeout, or slow-client handling appears in the
  handler (`server.py:1012-1182`).
- Import creates a session directory before any quota check (`server.py:1119-1121`)
  and registers it with no count/size quota (`server.py:1150`). Per-import maxima are
  large: 1 GiB upload (`server.py:30`, enforced `server.py:1132-1134`) and 2 GiB
  extracted (`server.py:32`), retained per SEC-02/SEC-03.
- Import streams strictly by client-declared `Content-Length` (`server.py:1136-1143`)
  with no deadline — a slow-drip client holds a thread and grows a partial file.
- Memory-before-limit spots: ZIP entries are materialized via `infolist()` before the
  entry-count check (`server.py:316-321`); FAM parsing builds a dict per sample for
  the whole file (`server.py:236-251`); raw/PLINK call maps and SNPedia title/page
  maps scale with marker count (`server.py:411-453`, `server.py:456-502`,
  `server.py:517-548`).
- Analyze synchronously re-parses the dataset and runs SQLite + origins inference in
  the request thread (`server.py:1167-1180`).

**Impact**

A local (or, under SEC-01, remote) client can exhaust disk with repeated maximal
imports retained for 24h+, exhaust memory with crafted many-sample/many-marker
files, or tie up unbounded threads with slow uploads — denying service to the
legitimate single user. A malicious-but-user-supplied file can also hang analysis.

**Recommendation**

Add a socket/read timeout, a bounded worker pool or concurrent-upload cap, a global
session-count/bytes quota, and a marker/sample sanity cap with streaming counters
(fail before building unbounded lists/maps). Keep the existing per-import ceilings.

### SEC-05 — Medium — Session authority is a bare bearer ID; reset-all needs no secret at all

**Evidence**

- Session IDs are server-generated `uuid4().hex` (`server.py:1119`) — unguessable —
  and returned only to the importer (`server.py:1153`); typing is safely enforced
  (`server.py:196-201`).
- But authorization is possession-only: `analyze` needs just `{sessionId, datasetId,
  sampleIndex}` (`server.py:1158-1177`); `reset` deletes that session
  (`server.py:1093-1101`); `reset-all` deletes *all* sessions with no session ID —
  only the generic Host/Origin/header guards (`server.py:1102-1104`,
  `server.py:73-77`).
- The CSRF header value is a public constant (`server.py:40`), set by all four
  browser writes (`app.js:269`, `app.js:314`, `app.js:416`, `app.js:452`). Any local
  process or other local OS user who can open a loopback TCP connection can set it
  directly; there is no peer/client binding (no `client_address` use in `server.py`).

**Impact**

On a shared/multi-user machine or sandboxed-app environment, any local code can wipe
all pending DNA sessions (data-loss DoS) without knowing any secret, and can analyze
any session whose ID it learns (e.g. from the filesystem, logs of other tools, or a
plaintext remote exchange under SEC-01). Confidentiality of analyses in the default
single-user loopback case still rests on the uuid's unguessability plus OS file
permissions — adequate there, but the destructive reset-all authority is disproportionate.

**Recommendation**

Require a per-session secret (separate from the ID) for analyze/reset, and gate
reset-all behind an explicit confirmation secret or loopback-peer check; at minimum,
document the local-process threat model so “local-only” is not mistaken for
“authenticated to me”.

### SEC-06 — Low — Error paths leak local paths/member names and bypass security headers; unsupported methods skip the guard

**Evidence**

- Import/analyze failures return `str(error)` verbatim (`server.py:1154-1156`,
  `server.py:1181-1182`). Reachable strings include ZIP member filenames
  (`server.py:346`, `server.py:380`, `server.py:386-389`) and `OSError` messages that
  embed absolute session paths (e.g. open/stat failures propagating from
  `server.py:1137`, `server.py:274`, `server.py:466`).
- Static 404s use bare `send_error` (`server.py:1061`, `server.py:1069`,
  `server.py:1071`, `server.py:1105`); `SECURITY_HEADERS`/`Cache-Control` are added
  only in `send_json` (`server.py:1021-1030`) and successful static responses
  (`server.py:1075-1083`).
- The handler defines only `do_GET`/`do_POST` (`server.py:1052`, `server.py:1085`);
  other methods fall through to `BaseHTTPRequestHandler` default errors without
  `request_is_permitted` ever running (`server.py:1039-1050` is only called from
  those two methods). `server_version` is masked to `HelixLocal/1.0`
  (`server.py:1013-1016`), which limits fingerprinting there.

**Impact**

Low-grade information disclosure (repo/session path layout, attacker-supplied member
names echoed to the uploader) and inconsistent hardening on error responses
(missing CSP/nosniff/no-store on 404/501 bodies). No genotype/sample-ID values were
found in error strings by inspection — PLINK errors report only line numbers,
counts, and byte sizes (`server.py:242-282`).

**Recommendation**

Map internal exceptions to generic client messages (log detail server-side only —
but note logging is currently suppressed, SEC section V-08), and route all errors
through a single responder that always applies `SECURITY_HEADERS`. Return 405 for
unsupported methods after the Host check.

### SEC-07 — Low — `safe_filename` stops traversal but permits Windows-hostile names

**Evidence**

- Sanitization is `Path(unquote(value)).name` plus `[^A-Za-z0-9._ -]` → `_`
  (`server.py:114-116`), applied to the `filename` query parameter (`server.py:1122`);
  the result is used directly as the upload path (`server.py:1123`, opened at
  `server.py:1137`).
- Executed probe (pure function): `CON→CON`, `NUL→NUL`, `..→..`, `...→...`,
  `file.txt␣→file.txt␣`, a 300-char name passes unchanged; `a/b.txt→b.txt`,
  `%2e%2e%2fsecret.txt→secret.txt` (traversal correctly neutralized).

**Impact**

Traversal is prevented, but on Windows reserved device names (`CON`, `NUL`,
`CON.txt`, …), trailing dots/spaces, over-long names, and the literal `..`/`...`
cases produce open failures or device-name oddities — caught generically
(`server.py:1154-1156`) after the session dir is created, so impact is confusing
errors/self-DoS of the import, not escape from the session directory. No metadata
length cap exists before the filesystem rejects the name.

**Recommendation**

Reject or rewrite empty/dot-only names, Windows reserved basenames, trailing
dot/space, and names over ~128 chars; keep the existing directory-stripping.

### SEC-08 — Low — PLINK allele validation uses substring membership, accepting multi-character “alleles”

**Evidence**

- `parse_plink_calls` checks `allele1 not in "ACGT"` (`server.py:485`). Because this
  is string substring membership, `"AC" in "ACGT"` and `"CG" in "ACGT"` are both
  true (verified by probe), so two-character allele fields from a crafted BIM pass
  and are propagated as calls (`server.py:488-495`) instead of being counted
  unsupported.
- Related leniency: FAM requires only ≥2 fields (`server.py:244-245`) whereas BIM
  requires ≥6 (`server.py:264-266`); FAM's six-column form is not enforced (only the
  first two fields are consumed, `server.py:248`).

**Impact**

Scientific-integrity rather than confidentiality: a crafted PLINK set can inject
non-SNV “calls” that satisfy the non-empty check (`server.py:212-216`) and flow into
orientation/lookup (parameterized SQL prevents injection; they simply will not match
SNPedia genotype pages). It also weakens the missing-vs-unsupported accounting the
app otherwise maintains carefully (`server.py:496-502`).

**Recommendation**

Test `allele not in {"A","C","G","T"}` (set membership, length exactly 1). Consider
requiring exactly six FAM fields, or document the intentional leniency.

### SEC-09 — Low — Session/file races under the threaded server (no locks; validate→parse TOCTOU)

**Evidence**

- `SESSIONS` is a plain global dict (`server.py:28`) mutated from request threads
  (`server.py:1150`, `server.py:1098`, `server.py:74`, `server.py:90-95`) with no
  lock in the handler/session code; the server is threaded (`server.py:1212`).
- Prune/reset delete directories (`server.py:86`, `server.py:1100`) while another
  thread may be analyzing the same dataset (`server.py:1169-1170`).
- PLINK exact-size validation happens at import (`server.py:352-353` → `server.py:272-279`);
  at analyze time only the magic bytes are re-checked and short reads become skips
  (`server.py:466-475`), so a truncated/altered file between import and analyze
  yields partial calls rather than a hard rejection.
- `clear_all_sessions` clears the map then iterates the directory
  (`server.py:73-77`), racing concurrent imports.

**Impact**

Local-only integrity/availability wobble: spurious 400s, partial results, or
orphan directories under concurrent use. Exploitation requires local concurrency
(e.g. pruning import vs. long analyze); no cross-boundary effect found.

**Recommendation**

Guard `SESSIONS` and directory deletion with a lock (or serialize session lifecycle),
and re-run the exact-size check in `parse_plink_calls` before trusting counts.

### SEC-10 — Low — `start-helix.bat` launcher weaknesses (PATH python, unverified DB restore, loose health check)

**Evidence**

- Python is resolved from PATH (`start-helix.bat:5-10`) with no version verification
  despite the “3.9 or newer” message; the resolved interpreter is then trusted for
  DB restore (`start-helix.bat:15`) and server launch (`start-helix.bat:28`).
- DB restore decompresses `data\snpedia.sqlite.gz` with no integrity/size check
  (`start-helix.bat:12-26`); it runs only when the `.sqlite` is absent
  (`start-helix.bat:12`), so a restore interrupted mid-write (disk full, kill) leaves
  a partial file that future runs treat as present. The server's own startup check is
  existence-only (`server.py:1206-1210`).
- Readiness is “any HTTP 200 from whatever listens on 4173” polled 20×1s
  (`start-helix.bat:29-33`), then the browser is opened at the same URL
  (`start-helix.bat:39-40`). If the child server failed to bind and an unrelated
  loopback service holds the port, the launcher reports success against the wrong app.
- Positive controls: script dir is quoted (`start-helix.bat:3`), PowerShell runs
  `-NoProfile` with `-UseBasicParsing` against loopback health only
  (`start-helix.bat:30`), `start ""` correctly quotes the URL title
  (`start-helix.bat:40`), and no DNA-bearing URL/content is involved (health returns
  only `{local, snpediaIndex}`, `server.py:1056-1057`).

**Impact**

Low in the intended single-user desktop setting: PATH hijack presupposes attacker
control of a PATH directory; a corrupt/partial restored DB surfaces later as opaque
SQLite errors rather than a security breach. The wrong-process health success is a
confusion/robustness flaw.

**Recommendation**

Verify `python -c` version ≥3.9, restore to a temp file with size/integrity check
then atomic rename, and have the health poll confirm a Helix-specific marker before
opening the browser.

### SEC-11 — Low — API returns sample IDs and file names beyond UI need (data minimization)

**Evidence**

- Import responses include each dataset's `samples` (FAM family/individual IDs from
  `server.py:248`, stored `server.py:360`; raw datasets use a synthetic label,
  `server.py:306`) via the public projection (`server.py:1151-1153`). This is needed
  for the multi-profile chooser, by design.
- Analyze additionally returns the full chosen `sample` object on every call,
  including single-profile imports (`server.py:1177`), although heroes/report are
  specified to show dataset name only.
- The client's original filename travels in the import URL query
  (`app.js:312`, consumed `server.py:1122`) and persists as the on-disk filename and
  raw dataset name (`server.py:1123`, `server.py:302`). Server access logging is
  suppressed (V-08), so this is not server-logged, but the name is visible in browser
  tooling/history-prone surfaces and in the session directory listing.

**Impact**

Sample IDs/file names are sensitive identifiers per project constraints. Exposure is
confined to the importing browser in the default posture, but any session-ID holder
(SEC-05) or plaintext observer (SEC-01) receives them, and single-profile analyze
discloses them unnecessarily.

**Recommendation**

Return `sample` only when a chooser decision requires it; consider returning a
server-side opaque profile index instead of raw FAM IDs (resolve labels at choice
time), and avoid putting the original filename in the URL (header or multipart field
with the same sanitization).

### SEC-12 — Low — ZIP: per-file limit is header-based; duplicate stems silently last-wins

**Evidence**

- Declared-size gates use `ZipInfo.file_size` from the archive header: total
  (`server.py:322-327`), PLINK per-file (`server.py:344-348`), raw per-file
  (`server.py:379-381`). The hard actual-bytes backstop is the shared streaming
  budget decremented per chunk read (`server.py:220-233`, created `server.py:328`,
  applied `server.py:349`, `server.py:382`).
- PLINK grouping keys on lowercased full stem (`server.py:330-334`); a second member
  with the same stem+extension overwrites the first in `by_stem` with no warning,
  and only the surviving member is extracted/validated (`server.py:336-363`).

**Impact**

The aggregate 2 GiB extraction bound holds regardless of lying headers (budget is
checked on actual streamed bytes before writing each chunk), so this is not a disk-
escape. But the intended 1 GiB *per-file* expectation is not an actual-bytes
guarantee, and duplicate-stem substitution can silently change which PLINK set is
analyzed — an integrity surprise for crafted archives.

**Recommendation**

Enforce the per-file cap inside `extract_zip_member` on actual bytes; reject (or
warn on) duplicate stem+extension members instead of overwriting.

### SEC-13 — Info — Host/Origin guard asymmetries (intentional, but worth recording)

**Evidence**

- `host_is_allowed` accepts a missing port for any server port (`server.py:140-143`),
  while `origin_is_allowed` maps a missing port to 80/443 and then requires equality
  with the server port (`server.py:169-172`). Probe: `Host: 127.0.0.1` (no port)
  passes for port 4173; `Origin: http://127.0.0.1` fails for 4173 (also asserted at
  `tests/test_parsers.py:649`).
- Missing `Origin` is accepted for POST (`server.py:160-161`); non-POST skips
  Origin/CSRF entirely (`server.py:187-188`). Probes confirmed
  `POST + no Origin + X-Helix-Request: 1` passes and `GET` passes with a foreign
  Origin provided the Host is loopback.

**Impact**

Browsers are still blocked cross-origin (they always send Origin on POST and cannot
set the custom header without a preflight the server never grants — no CORS/OPTIONS
handling exists in `server.py:1012-1105`), and DNS-rebinding names fail the strict
hostname membership (`server.py:39`, `server.py:141`). The residual is that
non-browser clients bypass by construction — acceptable for a local app, but it means
these guards are CSRF/rebinding defenses, not authentication (see SEC-01/SEC-05).

**Recommendation**

Optionally require an explicit port in Host when the server port is non-default, and
keep the documented understanding that missing-Origin tolerance exists for
non-browser local clients.

### SEC-14 — Info — CSP/permissions residuals are minor and mostly mitigated

**Evidence**

- Policy (`server.py:59-63`): `default-src 'self'; script-src 'self'; style-src 'self';
  img-src 'self' data:; connect-src 'self'; font-src 'self'; object-src 'none';
  base-uri 'none'; frame-ancestors 'none'; form-action 'self'` — no
  `unsafe-inline`/`unsafe-eval`, so inline/`javascript:` execution and direct
  navigation to a script-bearing SVG are blocked by `script-src 'self'`.
- `img-src data:` (`server.py:60`) is broader than needed for same-origin flags/logo.
- `Permissions-Policy` disables only camera/microphone/geolocation
  (`server.py:58`); no HSTS header exists in `SECURITY_HEADERS` (`server.py:54-64`),
  which is immaterial on loopback HTTP and insufficient by itself under SEC-01.

**Impact**

Info-level hardening debt. Exfiltration from page context is constrained by
`connect-src 'self'` and `form-action 'self'`; `X-Frame-Options: DENY`
(`server.py:57`) plus `frame-ancestors 'none'` prevent clickjacking framing.

**Recommendation**

Drop `data:` from `img-src` if no data-URI images are required; extend
`Permissions-Policy` deny-list opportunistically. Do not add HSTS without TLS.

### SEC-15 — Info — IPv6 loopback bind is accepted by config logic but fails closed at socket creation

**Evidence**

- `is_loopback_host` treats `::1`/`[::1]` as loopback (`server.py:149-152`), so
  `--host ::1` passes the remote-bind refusal (`server.py:1195`).
- The server is constructed as plain `ThreadingHTTPServer` (`server.py:1212`), whose
  address family is `AF_INET`. Probe: binding `::1` and `[::1]` raised `gaierror`;
  `localhost` bound to `127.0.0.1` successfully.

**Impact**

Fail-closed functional gap only: a user explicitly requesting IPv6 loopback gets an
error instead of a silent wider bind. No exposure (it never binds beyond loopback).

**Recommendation**

Either subclass with `AF_INET6` when the bind host is IPv6, or reject `::1` binds
with a clear “use 127.0.0.1” message. Note Host-header checks already handle `[::1]`
browser forms (`server.py:124-128`).

### SEC-16 — Info — SNPedia SQLite is opened read-write and the connection is not closed on error paths

**Evidence**

- `analyze_calls` uses `sqlite3.connect(DATABASE)` (read-write, creates the file if
  missing) at `server.py:530` and closes it only after the main loop at
  `server.py:613`, with no `try/finally`/context manager across `server.py:528-628`.
- Queries themselves are safely parameterized (placeholders built from list length,
  values bound, `server.py:517-525`); rsIDs/titles derive from validated call keys.

**Impact**

If the DB is deleted after the startup existence check (`server.py:1206-1210`), the
next analyze recreates an empty file and then fails on missing tables; an exception
mid-loop can leak a connection until GC/process exit. No injection or DNA-bearing
write was found — queries are SELECTs over the reference snapshot.

**Recommendation**

Open with a `mode=ro` URI and a context manager (`with closing(...)`) so analysis can
never create/modify the snapshot and handles always close.

---

## Verified-good invariants

These were checked against code (and, where noted, tests/probes) and should be
preserved. File:line citations are to the audited tree.

### V-01 Loopback-by-default bind, explicit remote opt-in with warning

Default host `127.0.0.1` (`server.py:1187`); non-loopback refused without
`--allow-remote` (`server.py:1195-1200`) and warned about with it
(`server.py:1190-1192`, `server.py:1201-1205`). Loopback detection is strict
exact-membership after lowercasing (`server.py:146-152` against
`server.py:39`): probes/tests reject `localhost.`, `127.1`, `0.0.0.0`, `::`,
foreign names (`tests/test_parsers.py:624-635`). `start-helix.bat:28` launches with
no host arguments, inheriting the loopback default.

### V-02 Host / Origin / CSRF guards on every request and every POST route

`request_is_allowed` (`server.py:177-193`): Host always required and must be
loopback (or the explicitly bound host, `server.py:1213-1216`) with matching port if
present (`server.py:135-143`); POST additionally requires an allowed Origin if one is
sent (`server.py:155-174` — scheme allowlist, port equality, strict hostname,
userinfo/userinfo-tricks and bad ports fail closed by probe) and the exact custom
header `X-Helix-Request: 1` (`server.py:40`, `server.py:191-192`). Wired into both
verbs (`server.py:1039-1050`, `server.py:1052-1054`, `server.py:1085-1087`), thus
covering import/analyze/reset/reset-all (`server.py:1089-1105`). All four browser
writes set the header (`app.js:269`, `app.js:314`, `app.js:416`, `app.js:452`); no
CORS headers are ever emitted, so cross-origin preflights cannot succeed. Covered by
`tests/test_parsers.py:618-661`. Caveats: SEC-01/SEC-05/SEC-13 (not authentication).

### V-03 Security headers and cache posture on JSON/static success paths

`SECURITY_HEADERS` (`server.py:54-64`) — CSP as in SEC-14, `nosniff`, `no-referrer`,
`X-Frame-Options: DENY`, restrictive `Permissions-Policy` — applied by `send_json`
(`server.py:1027-1028`) and static 200s (`server.py:1079-1080`). `Cache-Control:
no-store` on both paths (`server.py:1026`, `server.py:1078`) prevents DNA-bearing
JSON from being stored by browser/proxy caches. `Referrer-Policy: no-referrer`
prevents the import URL/filename leaking as a referer to clicked external sources.
Server fingerprint is masked (`server.py:1013-1016`). Caveat: error paths (SEC-06).

### V-04 Static serving is a true allowlist with traversal-proof resolution

Allowlist `STATIC_FILES` (`server.py:41-47`) deliberately excludes `server.py`,
scripts, tests, the SQLite DB/`*.gz`, sessions, and profiles. Flags are bounded two
ways: enumerated `FLAG_ASSETS` from `FLAG_CODES` (`server.py:48-52`) and
`COUNTRY_FLAG_PATTERN` (`server.py:53`, applied with `fullmatch` at
`server.py:1066`); gene partitions match `data/genes/(?:[A-Z_]|index)\.json`
(`server.py:1067`). Requests are `unquote`d, joined, and `resolve()`d, then required
to stay under `ROOT` (`server.py:1058-1062`) *before* the resolved relative path is
allowlist-checked (`server.py:1062-1069`), then `is_file()` (`server.py:1070-1071`) —
so `../`, absolute Windows paths, backslash tricks, encoded traversals, symlinks
escaping `ROOT`, and non-allowlisted in-tree files (including session files) all 404,
and directories never list. Content types are extension-guessed with JSON forced to
`application/json; charset=utf-8` (`server.py:1072-1074`), with `nosniff` applied.

### V-05 ZIP handling: ceilings + shared streaming budget + server-generated destinations

Constants (`server.py:30-34`): 1 GiB upload, 4096 entries, 2 GiB total declared,
1 GiB/member declared, 50 raw-archive files. Enforcement order: entry count
(`server.py:316-321`), declared total (`server.py:322-327`), then actual-bytes
streaming through one shared budget (`server.py:328`, `server.py:220-233`) where the
chunk that would exceed the budget raises *before* being written; the regression
test asserts the destination stays within budget (`tests/test_parsers.py:712-719`).
PLINK per-file (`server.py:344-348`) and raw per-file/count (`server.py:370-381`)
gates apply, with a helpful extraction hint instead of silent partial unpacking
(`server.py:35-38`). Critically, output names are server-generated
(`plink-N.<ext>` `server.py:339-343`; `raw-N.txt` `server.py:377-378`) — member
names are never used as paths, defeating Zip-Slip; members are streamed manually
(`server.py:222`), so symlink members cannot create links; nested archives are not
recursively expanded (raw fallback accepts only `.txt/.tsv/.csv`,
`server.py:366-374`). Caveats: SEC-04 (pre-limit `infolist` cost), SEC-12.

### V-06 Session lifecycle primitives that do exist are sound

Unpredictable IDs (`uuid4().hex`, `server.py:1119`); registration only after
successful validation (`server.py:1144-1150`); public import payload strips
server paths (`server.py:1151-1152`); type-safe ID extraction
(`server.py:196-201`, `tests/test_parsers.py:607-615`); reset removes exactly one
session's directory (`server.py:1098-1101`); reset-all clears map + directories
(`server.py:73-77`, `tests/test_parsers.py:594-604`); 24h prune removes stale dirs
and their map entries (`server.py:80-95`, `tests/test_parsers.py:722-746`); hourly
re-check gating (`server.py:98-108`) invoked at startup (`server.py:1211`) and on
import (`server.py:1118`); clean-exit cleanup via `atexit` (`server.py:111`).
Caveats: SEC-02 (trigger coverage), SEC-05 (bearer model), SEC-09 (races).

### V-07 PLINK validation prevents silent misalignment

FAM: blank-line, <2-field, and header-row (`fid`/`iid`) rejection, empty rejection
(`server.py:236-251`). BIM: blank-line, <6-column, header-row (`chrom`/`snp`/… on
line 1) rejection, empty rejection (`server.py:259-271`). BED: **exact** size
`3 + markers × ceil(samples/4)` must equal the actual file size
(`server.py:272-279`) and the first three bytes must be the variant-major magic
`6c 1b 01` (`server.py:280-282`), re-checked at parse time (`server.py:466-469`).
Sample selection is range-checked (`server.py:456-458`); zero-usable-call imports
are rejected for both PLINK/raw shapes (`server.py:204-217`, `server.py:286-292`);
missing vs unsupported genotypes are counted separately (`server.py:496-502`,
raw `server.py:434-439`). Caveats: SEC-08 (allele substring), SEC-09 (size not
re-checked at analyze).

### V-08 No DNA/sample-ID logging in `server.py`

`log_message` is a no-op (`server.py:1018-1019`), suppressing BaseHTTPRequestHandler's
default access log (which would otherwise record request lines incl. the import
`filename` query). No `logging` import exists (`server.py:1-19`). The only prints are
the remote-bind warning and the ready line with host:port (`server.py:1202-1205`,
`server.py:1217`). Validation error strings contain only line numbers, counts, and
byte sizes (`server.py:242-282`). Caveats: exception text returned to the caller
(SEC-06) and unhandled thread exceptions (e.g. broken pipes during
`copyfileobj`/`send_json`, `server.py:1030`, `server.py:1083`) can reach stderr via
the stdlib default handler — tracebacks do not include local variable values, and no
code path prints calls/genotypes/sample objects to stdout/stderr.

### V-09 Upload & JSON intake bounds and cleanup

`Content-Length` is parsed and rejected when invalid/empty/>1 GiB *before* reading
the body, removing the just-created session dir (`server.py:1124-1134`); the body is
then streamed in 1 MiB chunks for exactly the declared length, with short uploads
rejected (`server.py:1136-1143`). Any import failure removes the whole session
directory (`server.py:1154-1156`). JSON bodies are capped at 16 MiB, negative lengths
rejected, non-dict/invalid JSON degrade to `{}` (`server.py:1107-1115`), and
`sessionId`/`sampleIndex`/`datasetId` are type/range-checked before use
(`server.py:196-201`, `server.py:1160-1168`, `server.py:456-458`). Caveat: oversized/
invalid bodies are not drained before responding (connection-level robustness, SEC-06).

### V-10 Path-traversal surface otherwise closed

Upload filename directory-stripping (`server.py:114-116`, probe-verified incl.
double-encoded `%2e%2e%2f`); ZIP member names used only for suffix/stem grouping and
error text, never as destinations (`server.py:330-343`, `server.py:377-386`);
analyze resolves datasets solely from the server-side session map by ID
(`server.py:1161-1166`) and dataset/sample indices are validated (`server.py:204-211`,
`server.py:456-458`); DB/panel paths are fixed constants (`server.py:22-26`); static
resolution as in V-04. Caveat: SEC-07 (Windows device-name edge cases).

### V-11 No persistence of DNA beyond the session directory; browser storage holds UI prefs only

Server-side report/session state is the in-memory `SESSIONS` map of paths/datasets
(`server.py:28`, `server.py:1150`); the only on-disk DNA persistence is the session
directory itself (SEC-03), which `.gitignore` excludes (`/.gitignore:2-3`
sessions/profiles, `.gitignore:4-6` provider/`*.zip` archives). A repo-wide grep of
`*.js` for `localStorage|sessionStorage|document.cookie|indexedDB|openDatabase`
found exactly six hits, all non-DNA UI preferences: theme (`theme.js:8`, `theme.js:26`,
written value constrained to `auto|light|dark` by `theme.js:3`, `theme.js:9`),
hide-negative flag as `'1'/'0'` (`app.js:59`, `app.js:143`), and language
(`language.js:120`, `language.js:126`). No sessionStorage/cookie/IndexedDB use exists
in the JS tree. Caveat: this grep covers persistence *mechanisms*; full data-flow
review of every JS feature belongs to the companion UI audit cells.

### V-12 SQL is parameterized; launcher stays loopback

SNPedia lookups bind values with generated `?` placeholders and never interpolate
user-derived strings (`server.py:517-525`); rsIDs reaching queries come from the
validated `rs\d+` parsers (`server.py:426`, `server.py:477`). `start-helix.bat`
passes no `--host`/`--allow-remote` (`start-helix.bat:28`), polls only
`http://127.0.0.1:4173/api/health` via `powershell -NoProfile`
(`start-helix.bat:30`), and opens only the loopback URL (`start-helix.bat:40`).
Caveats: SEC-10, SEC-16.

---

## Priority order for remediation (not applied — report only)

1. **SEC-01** — Keep `--allow-remote` off by default; if remote use is ever required,
   design TLS + authentication first (do not treat the current flag as a deployment
   mode for untrusted networks).
2. **SEC-02 + SEC-03** — Enforce session expiry on analyze, sweep orphan session
   dirs, delete the uploaded container after extraction, and tighten session-dir ACLs.
3. **SEC-04** — Add read timeouts and global session/byte/thread quotas; cap
   FAM/marker/call-map growth during parsing.
4. **SEC-05** — Add a per-session secret; protect reset-all.
5. **SEC-06…SEC-12** — Generic error messages + always-on security headers on error
   paths; Windows filename rules; set-based PLINK allele check; session locking +
   analyze-time BED size re-check; launcher version/integrity/health-marker checks;
   minimize `sample` payload; actual-bytes per-file ZIP cap + duplicate-stem rejection.
6. **SEC-13…SEC-16** — Record/accept guard asymmetries; trim CSP `img-src data:`;
   fix or explicitly reject IPv6 binds; read-only SQLite access with guaranteed close.

## Out of scope / residual notes

- `scripts/*` builders/extractors, the demo loader, and per-tab UI rendering were not
  audited here (companion cells); statements about `app.js`/`theme.js`/`language.js`
  are limited to the header/storage evidence cited.
- OS-level protections (Windows Firewall prompts, folder ACLs, disk encryption) and
  browser behavior were assumed, not tested in a live browser; no HTTP server was
  started against the real `data/sessions/` tree during this audit.
- Scientific-correctness issues (orientation, origins statistics, food/metabolism
  claim wording) are addressed by their own cells; SEC-08 notes only the
  security-adjacent validation defect found in passing.
