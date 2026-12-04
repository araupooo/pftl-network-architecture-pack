# Inventory — PFTL Network-Architecture and Agent-Integration Evidence Pack

Pinned source: postfiatl1v2 @ `719b949a` ("chore(lane-export): record
pft-lane-export SP1 guest identity at e1bdf889e (#499)").

All 132 harness checks PASSED (0 failed, 0 skipped); all 34 audit
self-tests PASSED; all 8 mutation tests DETECTED.

## What the pack contains

- `audit/parameters.py` — the pin, the RPC-inventory generation
  provenance (2026-12-01, e4be40e8, dirty tree), the explicit
  SOURCE_FILES inventory (46 files; additional files are read for the
  scoped tree searches), the no-discovery / no-scoring / no-API-key /
  no-keepalive grep scopes, and the EXPECTED tables (ports, timeouts,
  quorum, FastPay limits, inventory counts, the two vote-RPC postures,
  binding-contract sizes, placement caps).
- `audit/run_audit.py` — the harness: pin checks, table checks,
  topology checks, hello/envelope checks, plaintext checks, consensus
  checks, absence greps, replica checks, FastPay checks, RPC-inventory
  re-derivation, the two vote-RPC checks, agent-surface checks,
  placement checks, and lane-export checks. Writes
  `outputs/results.json`, `outputs/inventory.txt`, and
  `outputs/provenance.json`. Deterministic: no timestamps, no
  randomness, no absolute paths; `PYTHONHASHSEED=0`.
- `audit/selftest.py` — 34 self-tests for the harness primitives
  (BFT quorum model, view-timeout model, struct-field parsing,
  `find_line`/`grep_tree` helpers, inventory tally, `read_head_sha`
  fixtures).
- `reports/research-report.md` — the research-first report this pack
  was built from, with the vote-RPC correction recorded (§2.3, §4.4)
  and every drifted line number corrected (`[CORRECTED]` flags).
- `reports/claim-index.md` — 52 claims (C01–C52), 3 UNTESTABLE claims
  (C48, C51, C52).
- `reports/failure-modes.md` — 8 failure modes (F1–F8).
- `reports/gap-analysis.md` — 12 gaps.
- `reports/remediation-guide.md` — 8 severity-ranked remediations (R1–R8).

## Network inventory (measured)

The network is a static, closed, registry-driven validator clique.
There is no dynamic peer discovery: the harness grep for
`kademlia|dht|quic|gossip|libp2p|pex` across `crates/network/src/` +
the transport files + `validator_loop.rs` returns 0 discovery hits,
0 scoring hits, 0 API-key hits, 0 keepalive hits.

- Topology: one `NetworkTopology` struct (topology_id, chain_id,
  genesis_hash, protocol_version, peers) plus `PeerInfo` (node_id,
  host, p2p_port, rpc_port, p2p_address). `DEFAULT_BASE_PORT` is
  26_650; p2p ports step by 2, rpc ports step by 1 (or p2p+1);
  collisions on a host are rejected. Topology/registry JSON reads
  are capped at 8 MiB; transport frames at 4 MiB.
- Transport topics: 8 transport topics (transparent_batch,
  block_vote_request, block_proposal_request, block_proposal_response,
  validator_health_request, validator_health_response, late_vote_relay,
  block_clock_fields_request).
- Transport CLI: 18 transport CLI subcommands, 20 tools/ entries.
- Consensus: BFT quorum (2n/3)+1 — quorum 5 of 6 observed validators.
  View timeout 30 s, doubling per view to a 300 s cap; heartbeat block
  after 300 s idle; the loop is treated as running while its heartbeat
  file is younger than 60 s.
- Transport security: plain TCP, one JSON object per line. The
  codebase calls it "plaintext unauthenticated traffic"
  (`crates/node/src/transport_protocol.rs:2252-2262`). No TLS library
  is referenced in the transport files (0 hits). Protection is
  application-layer: topology/registry membership, per-envelope
  ML-DSA-65 signatures over a domain-bound auth message, payload-hash
  binding, 96-char health nonces, 0600 key-file checks, and the
  external signer over a Unix socket with peer-UID checks.
- FastPay RPC v2 is the TLS exception: TLS 1.3, 3 methods
  (owned_sign_v3 = 1, owned_apply_v3_fast = 2, owned_apply_v3_full = 3),
  128 max concurrent connections, 300 s idle timeout, 200/s burst 400,
  mTLS optional.

177 methods in the inventory (93 read-only public, 12 public protocol
mutations, 17 controlled-write gated, 9 owned-lane, 4 privacy-alpha,
2 private-action, 40 operator/local-only, 0 unclassified) — tallied
from the committed inventory JSON, which was generated 2026-12-01
from git revision e4be40e8 (dirty tree), NOT from this pin. The
harness cross-checks the SDK constant count against the pinned tree:
111 distinct `METHOD_` constants in `crates/rpc_sdk/src` (108 in
`protocol_requests.rs`), matching the inventory's 111 `sdk_constant`.
The inventory marks 114 methods remote_enabled_by_default and 137
node_dispatch.

The two vote RPCs differ in exposure, not in request signing. Both
requests are unsigned (`RpcRequest::empty`): fastswap_new_round_vote
is remotely enabled by default, while consensus_v2_timeout_vote is
controlled_write_gated, NOT remotely enabled by default, requires the
operator's finality-submit switch, and both resulting votes are durably
signed by the validator (the fastswap vote via `sign_new_round_vote`,
the timeout vote via `create_rpc_finality_timeout_vote`; the in-tree
test is named `consensus_v2_timeout_vote_rpc_is_finality_gated_and_durably_signed`).

Agent surfaces: 18 transport CLI subcommands; the governance agent is
local/file-based (no listener); the Task Node binding contract uses
context `postfiat-l1-v2/tasknode-validator-binding/v1` with a 1952-byte
public key and a 3309-byte signature, registry freshness ≤3600 s old /
≤60 s future; the constrained signer is owner-only over a Unix socket
with at most 4,096 durable idempotency records; wallet-proxy includes
an HTTP/WebSocket server (`http.createServer`, `WebSocketServer`,
`server.listen` when invoked directly) whose mutation dispatch requires
an authenticated principal and an allowed browser Origin.

Placement caps (≤2 of 12 seats per hosting-provider family, ≤4 of 12
per country) are proposed in docs and enforced only by the offline
preflight script, not by the node — the harness confirms no
placement-cap enforcement exists in `crates/node/src/`.

## Deterministic outputs

- `outputs/results.json` — the full harness result (132 checks).
- `outputs/inventory.txt` — the one-page inventory (this file's
  machine-readable twin).
- `outputs/provenance.json` — pin, inventory generation provenance,
  counts, absence tallies.
- `outputs/selftest.log` — the 34 self-test transcript.
- `outputs/audit.log` — the 132-check harness transcript.

All five reproduce byte-for-byte across runs (see
`scripts/clean_reproduce.sh`).
