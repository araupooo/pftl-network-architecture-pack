# PFTL Network-Architecture and Agent-Integration — Research Report

Date: 2026-12-04. Research phase + build verification; pack built
2026-12-04. No repo created, nothing submitted.

Pipeline state: All 132 harness checks PASSED (0 failed, 0 skipped);
all 34 audit self-tests PASSED; all 8 mutation tests DETECTED.
Harness: `audit/run_audit.py` (stdlib only, reads the pinned
checkout as text). Every file:line citation below was re-verified
against the pinned checkout during the build; line numbers that
drifted from the first research pass are corrected here and flagged
`[CORRECTED]`.

## 0. Pinned source

- **Pinned commit:** `719b949adf682bc5675045b649af1031f095ab7f` — verified by reading
  `/tmp/pftl1v2/.git/refs/heads/main` as plain text (value `719b949adf682bc5675045b649af1031f095ab7f`).
  Commit subject: `chore(lane-export): record pft-lane-export SP1 guest identity at e1bdf889e (#499)`.
  Parent commit: `e1bdf889` (#497, Orchard circuit gates).
- **Method:** all file:line citations below were verified with `grep -n` / `read` on the local
  checkout. No `git` command was run inside the checkout; files were read as text only.

### Delta 719b949a vs e1bdf889 — network impact

- The commit message says the change records the `pft-lane-export` SP1 guest identity at
  `e1bdf889e`. Textual evidence in the tree: the only "SP1 guest" mentions are doc comments
  in `crates/ordering_fast/src/consensus_v2.rs:1522` and `:1557` ("Every validator, observer
  and SP1 guest must apply the same rule…"), plus the `external-lane-export` CLI surface
  (`crates/node/src/main_parts/runtime_helpers.rs:828-851`, `crates/node/src/main_parts/cli_dispatch_parts/group_04.rs:1690`)
  and its tests (`crates/node/src/tests/external_lane_export_tests.rs`,
  `crates/node/src/tests/external_lane_export_proof_tests.rs`).
- The string `lane-export` / `lane_export` does **not** occur in `crates/network/src/` or in
  `crates/node/src/transport_runtime.rs`; its single occurrence in the transport files is
  `crates/node/src/transport_protocol.rs:2118`, a proposal-payload field
  (`external_lane_export_root`) carried inside consensus messages, not transport code.
- The guest identity itself is recorded by the release process, not by a code storage site:
  `docs/release-process.md:77` — "Record the lane export guest identity first" — and
  `programs/pft-lane-export/releases.json` (the `verifier_pins` record). No Rust code stores
  a `guest_identity` value (0 hits for `guest_identity` in `*.rs` under `crates/` + `tools/`).
  [CORRECTED] An earlier draft claimed the string does not occur anywhere in the tree; it
  does occur in docs (release-process, status reports, handoffs) about SP1 guest builds.
  What could not be located from text search alone is the exact record the #499 change
  writes — the code storage site, if one exists, was not found.
- **Conclusion [ANALISIS]:** the #499 delta is network/transport-neutral — it touches lane-export
  bookkeeping, not peer discovery, framing, auth, or RPC. **Exact file diff UNVERIFIED:**
  no diff was computed (git commands inside the checkout are out of scope for this research).

## 1. Validator topology

There is no dynamic peer discovery. The network is a **closed, statically configured
validator set**: every peer is named in a topology JSON file and a validator-registry JSON
file, both read from the local data directory at startup. No DHT, no Kademlia, no libp2p,
no gossipsub, no QUIC, no PEX — the harness grep for `kademlia|dht|quic|gossip|libp2p|pex`
across `crates/network/src/` + the transport files + `validator_loop.rs` returns 0 hits
(claim C04; the one unrelated gossip mention found in the first pass lives in
`tools/pfusdc-sol-capture/src/live.rs`, outside the transport trees).

| Item | Location | What the code does |
| --- | --- | --- |
| Node roles: validator (votes) vs read-replica (non-voting) | `crates/node/src/rpc_read_cache.rs:11-16` (`RpcServeProfile`: `Standard`, `PrivateReplica`, `PublicReplica`); `:30` `is_replica()`; `:375-425` replica invariants | Replica profile never loads a consensus key, never opens a signer socket, never starts the consensus loop; passing signer flags fails closed (`rpc_replica_signer_forbidden`); replica must bind loopback only (`rpc_replica_bind_forbidden`); replica refuses key material in its data dir. "Observer" appears only in a doc comment (`crates/ordering_fast/src/consensus_v2.rs:1522`) — not a code role. |
| Topology type | `crates/network/src/lib.rs:27-35` (`NetworkTopology`: `topology_id`, `chain_id`, `genesis_hash`, `protocol_version`, `peers: Vec<PeerInfo>`); `:18-25` (`PeerInfo`: `node_id`, `host`, `p2p_port`, `rpc_port`, `p2p_address`) | The whole network is one struct: a peer list plus chain domain. `topology_id` is a hash of the canonical serialisation (`:166-180`). |
| Topology construction | `crates/network/src/lib.rs:87-99` `local_topology()`; `:100-106` `remote_topology()`; `:113-160` `topology_from_hosts()` | `local_topology` builds `validator-{index}` peers on `127.0.0.1` from a count; `remote_topology` takes an explicit host list. P2P ports step by 2 from `DEFAULT_BASE_PORT` (`:8`, `26_650`); RPC ports step by 1 from `rpc_base_port` (or p2p+1). Port collisions on a host are rejected (`:140-148`). |
| Multiaddr format | `crates/network/src/lib.rs:205-213` `multiaddr()` | Formats `/ip4/{addr}/tcp/{port}`, `/ip6/…`, or `/dns4/{host}/tcp/{port}` — libp2p-style address strings, but no libp2p stack consumes them; they are opaque address labels. |
| Topology loading | `crates/node/src/transport_protocol.rs:41-46` `read_topology_file()`; `:19-40` `read_bounded_transport_text()` | Reads the topology JSON from a file path, capped at 8 MiB (`MAX_TRANSPORT_LOCAL_JSON_BYTES`, `:15`). Every transport/serve/dial command takes `--topology-file`. |
| Validator registry | `crates/node/src/transport_protocol.rs:398-405` `read_transport_validator_registry()`; `crates/node/src/lifecycle_queries.rs:8` (`VALIDATOR_REGISTRY_FILE = "validator_registry.json"`) | Registry is a local JSON file in the data dir; it is the source of truth for envelope-auth public keys. |
| Registry operations | `crates/consensus_cobalt/src/core_types.rs:1040-1044` (`VALIDATOR_REGISTRY_OP_ADMIT/REMOVE/SUSPEND/REACTIVATE/ROTATE_KEY`) | Five governed registry mutations. Admission is a governed process, not a network handshake. |
| Admission policy | `crates/consensus_cobalt/src/validator_admission_policy.rs:33-152` [CORRECTED: struct at :33, not :1-7] | `ValidatorAdmissionPolicy` with `controlled_testnet_v1()` (`:49`); actions admit/hold/reject; evidence fields include reliability, accountability, operator manifest, domain control, operator group, release manager, key management, funding source, rho score, Cobalt linkedness. |
| Registry ratification quorum | `docs/architecture/launch-topology-thresholds.md` §1 (proposal, 2026-09-01) | At genesis minimum `n_S ≥ 12`: ratification quorum `q_S = ceil(4·n_S/5) = 10`; blocking threshold `n_S − q_S + 1 = 3` seats can stall registry evolution. **Proposal, not adopted code** — the doc states "This document decides nothing." (`:10`). |
| Observed fleet size | `docs/validators/overview.md:57` | "All six observed validators run the binary published as v0.5.0-devnet2" (reviewed 2026-11-30). |
| Genesis / bootstrapping | No genesis/bootstrapping code found in `crates/network` or `crates/node/src/transport_*` | A node starts from its local data dir + topology file + registry file. Genesis and launch are specified in docs (`docs/architecture/l1v2-testnet-genesis-and-launch-spec.md`, `docs/architecture/genesis-registry-proposal-path.md`); no in-tree bootstrap protocol, seed list, or DHT exists. Search terms run: `bootstrap`, `seed peer`, `peer discover`, `discover peer` — only FastSwap/Arc governance "bootstrap" hits, unrelated to peer discovery. |
| Peer dial (outbound) | `crates/node/src/transport_runtime.rs:120-160` [CORRECTED: was 122-162] `transport_dial()`; `crates/node/src/transport_protocol.rs:2219-2237` `connect_transport_stream()` | Looks the target up in the topology file (`topology.peer(&to)`, rejects unknown ids), `TcpStream::connect_timeout` to `host:p2p_port`, sends a hello, reads and validates the peer hello, rejects if `received.node_id != to`. One-shot CLI probe, not a persistent connection. |
| Peer listen (inbound) | `crates/node/src/transport_runtime.rs:71-119` [CORRECTED: was 72-118] `transport_listen()` | Binds the local peer's `p2p_port` (host from topology or `--bind-host`, validated by `validate_controlled_transport_bind_host`), accepts exactly `--max-peers` connections (`max_peers == 0` rejected), reads + validates one hello per connection, replies with its own hello. One-shot CLI probe. |
| Hello handshake | `crates/node/src/transport_cli.rs:142-153` (`TransportHello`: `schema`, `topology_id`, `node_id`, `chain_id`, `genesis_hash`, `protocol_version`, `state_root`, `block_height`, `block_tip_hash` — private struct, fields not `pub`); `crates/node/src/transport_protocol.rs:741-760` `transport_hello()` / `write_transport_hello()`; `:1109-1139` `validate_transport_hello()` | Hello exchange asserts same `topology_id`, peer `node_id` present in topology, and matching `chain_id`/`genesis_hash`/`protocol_version`. **The hello itself carries no signature** — it is an unauthenticated identity claim; authentication happens per envelope (see §6). |
| Persistent validator service | `crates/node/src/transport_runtime.rs:922-961` `transport_validator_serve()` / `transport_validator_serve_inner()` | The long-running service: binds p2p port, accepts up to `--max-connections` per pass (`crates/node/src/validator_loop.rs:53`, `DEFAULT_NODE_SERVE_CONNECTIONS_PER_PASS = 100_000`), handles batch/vote/proposal/health connections in threads, keeps one join handle per connection. A returning validator pulls missed blocks before voting (`catch_up_on_start: true`, `:972`, comment `:946` "A validator coming back pulls the blocks it missed before it votes"). |
| Connection lifecycle: timeouts | `crates/node/src/transport_protocol.rs:728-739` `set_stream_timeout()`; `crates/node/src/transport_runtime.rs:1019` (in-flight `TcpStream` map) | Per-stream socket timeouts from `--timeout-ms`. No keepalive/heartbeat at the TCP layer — the harness grep for `keepalive|keep_alive` in transport files returns 0 hits (the RPC `keep_alive` flag lives in the RPC files, not the transport files). No redial loop for votes: `crates/node/src/transport_runtime.rs:3521` — "must not silently redial and resend a non-idempotent vote request." |
| Connection lifecycle: peer limits | `crates/node/src/transport_runtime.rs:75-79` (`--max-peers must be positive`); `:96-97` accept loop bounded by `max_peers`; `crates/node/src/transport_runtime.rs:922` `--max-connections` for the serve loop | Count-based caps only. No per-IP limit, no peer scoring, no banning, no eviction — the harness grep for `ban|peer.?score|scoring|eclipse` in transport/network files returns 0 hits. |
| Peer churn / stale peers | No peer-churn handling in transport code | Peers only enter/leave via governed registry updates (admit/remove/suspend/reactivate/rotate_key, §1 above) plus a new topology file. Authenticated transport health probes exist (`transport_authenticated_peer_health`, `crates/node/src/transport_runtime.rs:3262`; the peer-certified batch loop re-checks quorum health every 2 s, `:6137-6182`, clears the readiness file and logs a warning when health degrades, and pauses progress until health returns; health requests reconnect after a cached-stream failure, `:3164-3199`). There is no stale-peer expiry, no dynamic peer eviction, and no continuous per-peer scoring in the transport layer. Stale registry state is bounded only by the registry's own governance: a stale/rotated key is rejected because envelope auth checks the key against the local registry file (`crates/node/src/transport_protocol.rs:56-110`, see §6). |

## 2. Message and consensus transport

Wire format: **plain TCP, one JSON object per line** (`crates/node/src/transport_protocol.rs:639-726`
`read_transport_line()` / `read_rpc_line()`; `TcpStream`/`TcpListener` throughout
`transport_runtime.rs`). No TLS, no Noise, no framing beyond newline-delimited JSON
(see §6 for the one exception: FastPay RPC v2 is TLS 1.3).

### 2.1 Message inventory (topics)

All topic/schema constants in `crates/node/src/transport_cli.rs:1-34`; envelope structs
in `crates/node/src/transport_cli.rs:142-645`. The harness counts 8 `TRANSPORT_*_TOPIC`
constants.

| Topic / message | Schema / struct | Location | What flows |
| --- | --- | --- | --- |
| `validator_loop_tx_share` | `postfiat-transport-batch-v1` (`TransportBatchEnvelope`, `:186-198`) | `crates/node/src/validator_loop.rs:117` (topic); `crates/node/src/transport_cli.rs:6` (`TRANSPORT_BATCH_TOPIC = "transparent_batch"`) | A validator that admits a signed transaction pushes it, in mempool order, to **every peer** so any later proposer can include it (`crates/node/src/validator_loop.rs:6-11`). |
| `block_vote_request` | `postfiat-transport-block-vote-request-v1` (`TransportBlockVoteRequestEnvelope`, `:208-225`) | `crates/node/src/transport_cli.rs:7-9` | Proposer asks peers to vote on a block at (height, view); carries `batch_json`, `proposal_json`, optional `timeout_certificate_json`, optional `consensus_v2` vote request. |
| `block_proposal_request` / `block_proposal_response` | `postfiat-transport-block-proposal-request-v1` / `-response-v1` | `crates/node/src/transport_cli.rs:10-15` | Proposal fetch/response (a validator that missed a proposal asks a peer for it). |
| `validator_health_request` / `validator_health_response` | `postfiat-transport-health-request-v1` / `-response-v2` (`TransportHealthRequestEnvelope` / `TransportHealthResponseEnvelope`, `:305-325`) | `crates/node/src/transport_cli.rs:16-19`; validation `crates/node/src/transport_protocol.rs:308-382` | Health probe: 96-lowercase-hex nonce, payload-hash binding, ML-DSA-65 envelope auth; response carries `capabilities` + the responder's `TransportHello` (height/root). |
| `late_vote_relay` | `postfiat-transport-late-vote-relay-v1` / `-ack-v1` | `crates/node/src/transport_cli.rs:23-25`; validation `crates/node/src/transport_protocol.rs:198-236` | Relays votes that arrived after the round closed, so they are recorded on-chain (feeds the per-height attendance / uptime record). |
| `block_clock_fields_request` | `postfiat-transport-block-clock-fields-…-v1` | `crates/node/src/transport_cli.rs:30-34`; validation `crates/node/src/transport_protocol.rs:237-281` | Requests block clock fields from a peer. |
| `transparent_batch` (batch) | `postfiat-transport-batch-v1`, ack `postfiat-transport-batch-ack-v1` | `crates/node/src/transport_cli.rs:2-6` | Shielded/transparent batch delivery with optional `certificate_json` (certified batches). |
| `transport-validator-node` block loop | — | `crates/node/src/validator_loop.rs:1-27` (module doc), `:3048` `run_transport_validator_node_cli()` | The validator loop: propose when proposer for (height, view) and txs are waiting (up to `--max-block-transactions`); propose an **empty heartbeat block** after 5 idle minutes; view-change on timeout (below). |

### 2.2 Consensus message path

| Item | Location | What the code does |
| --- | --- | --- |
| BFT quorum | `crates/ordering_fast/src/lib.rs:345-353` `bft_quorum_threshold()` | `quorum = (2·n/3) + 1`. Used by consensus-v2 certificate checks (`crates/ordering_fast/src/consensus_v2.rs:82-93,629,644-665`). Distinct from the registry ratification quorum `ceil(4n/5)` (§1). |
| Proposer selection | `crates/ordering_fast/src/lib.rs:355-…` `leader_for_view()` | Deterministic leader per (height, view). |
| View timeout | `crates/node/src/validator_loop.rs:43-47` (`DEFAULT_HEARTBEAT_INTERVAL_MS = 300_000`; `DEFAULT_VIEW_TIMEOUT_MS = 30_000`; `DEFAULT_MAX_VIEW_TIMEOUT_MS = 300_000`); `:176-177` `validator_loop_view_timeout_ms()` | View timeout is `min(base · 2^min(view,16), max)` — doubles each view, capped at 300 s. View-0 timeout 30 s is "well above one certified round (live rounds took 6.7 to 21.1 s on 28 November)" (`:44-45`). |
| Timeout vote / view change | `crates/node/src/validator_loop.rs:12-26` (module doc) | A validator expecting a block (txs waiting, heartbeat due, or view > 0) that sees none finalised within the view timeout signs a consensus-v2 timeout vote for (height, view) and sends it to every peer. Any validator holding a **quorum of timeout votes** aggregates the timeout certificate, moves to view+1, and forwards the certificate; the view+1 proposer proposes with it. |
| Timeout-vote quorum check | `crates/node/src/validator_loop.rs:2060-2068` | Timeout certificate accepted when `votes.len() >= quorum` for the same (height, view). |
| Heartbeat | `crates/node/src/validator_loop.rs:40,55,1247-1263,1520` | Empty heartbeat block after `DEFAULT_HEARTBEAT_INTERVAL_MS` (300 s) idle; heartbeat file refreshed at least every 1 s; `rpc-serve` treats the loop as running while the heartbeat file is younger than 60 s (`VALIDATOR_LOOP_STALE_AFTER_MS`, `:59` [CORRECTED: was :60-63]). |
| Prepare/precommit & locks | `crates/node/src/validator_loop.rs:27` | "The consensus rules (prepare/precommit, durable locks, timeout certificates) are untouched: this module only decides when to call them." |
| Vote exchange errors | `crates/node/src/transport_runtime.rs:3405` `TransportVoteExchangeError`; `:3702` `PeerVotePhase`; `:4233` `BlockVoteObservation`; `:4306` `RoundBlockVoteRecordInput` | Vote-request/response bookkeeping; vote records are persisted under `transport-votes/` (`crates/node/src/validator_loop_tests.rs:187,401`). |
| Catch-up (returning / lagging node) | `crates/node/src/rpc_cli.rs:5214-5750` `rpc_catch_up*()`; `crates/node/src/transport_runtime.rs:946-972` | `rpc-catch-up --follow` pulls new blocks from a source RPC, applies each only with its certificate, checks tip and state root after every block; a source behind must show a block the replica holds, another tip ends the run with an error. Served by the raw TCP follower endpoint (port 27700, `docs/rpc/overview.md`). |
| RPC ports (observed) | `docs/rpc/overview.md` (public devnet-2 reads, 2026-11-30); `ops/validator-rpc/README.md` | Public read servers: `https://rpc.testnet.postfiat.org/l1v2/rpc` and `https://archive.testnet.postfiat.org/l1v2/rpc`; raw TCP follower `192.248.151.4:27700` and `96.30.195.78:27700`. Replica units: private `27650`, public `27651`; HTTP edge `8650`; TLS proxy `443`. `crates/node/src/validator_top.rs:23` `DEFAULT_TOP_RPC_PORT: u16 = 27650`. |

### 2.3 RPC surface (node binary)

`postfiat-node rpc-serve` — plain TCP, one JSON request per line; `postfiat-node rpc` is the
client. Dispatch in `crates/node/src/rpc_cli.rs` / `crates/node/src/rpc_dispatch.rs`;
serve loop in `crates/node/src/rpc_serve_runtime.rs`. Code-derived method inventory:
`docs/runbooks/rpc-method-inventory.md` (generated 2026-12-01 from Rust SDK constants,
node dispatch, remote allowlist, Python client): **177 methods observed** — 93 read-only
public, 12 public cryptographically authorised protocol mutations, 17 controlled-write
gated, 4 privacy-alpha gated, 2 private-action admission, 9 owned-lane (switchable),
40 operator/local-only, 0 unclassified; "The generator fails closed if a newly observed
method lacks an explicit posture."

**Provenance warning:** the inventory doc + JSON were generated 2026-12-01 from git
revision `e4be40e8cf03cd33dea9b61954d1c7ae6af8c369` (dirty tree), NOT from this pin
`719b949a` (`docs/runbooks/rpc-method-inventory.json`: `generated_utc`
`2026-12-01T10:04:43Z`, `git.revision`, `git.dirty: true`). The harness tallies the
committed JSON's entries (177 methods, posture tallies — a MEASURED tally of the
committed document) and cross-checks the SDK constant count against the pinned tree
(111 distinct `METHOD_` constants in `crates/rpc_sdk/src`, 108 of them in
`protocol_requests.rs` — matching the inventory's 111 `sdk_constant: true`). The
semantic claim "the pin exposes 177 methods" is therefore SECONDARY
(COMPUTED-FROM-PUBLISHED), never MEASURED against the pin. The doc summary counts
(177/93/12/17) agree with the JSON tallies the harness computed.

| RPC class | Examples | Auth / gating |
| --- | --- | --- |
| Read-only public (93) | `status`, `blocks`, `account`, `account_tx`, `validators`, `manifests`, `fee`, `tx`, `receipts`, `block_attendance`, `block_vote_records` | No caller auth. Served by replicas too. |
| Controlled write, gated (17) | `mempool_submit_signed_transfer` (+ `_finality` variants), `mempool_submit_signed_payment_v2`, `…_asset_transaction`, `…_escrow_transaction`, `…_offer_transaction`, `consensus_v2_timeout_vote`, `shield_batch_finality` | Disabled unless the operator enables the exact flag (`--allow-mempool-submit`, `--allow-mempool-submit-finality`, `--allow-orchard-batch-create`). Signed transactions; signature, fee, sequence checked at mempool admission. Per-peer + global rate limits, per-peer concurrency caps, process-per-request child isolation (`crates/node/src/rpc_cli.rs:94-141` `RpcServeOptions` / `RpcServeReport`). |
| Public protocol mutations (12) | `fastswap_apply`, `fastswap_commit`, `fastswap_new_round_vote`, `fastlane_exit`, `fastlane_asset_control_*` | **Remotely reachable by default**, but each authorises itself with a signed intent, phase certificate, policy command, or quorum certificate (`docs/rpc/overview.md:69`, "Authenticated protocol mutation"; `docs/rpc/methods.md`). Exception: `fastswap_new_round_vote` is an **unsigned** request for an already-prepared swap — "an unsigned RPC request; other methods require signed intents…" (`docs/runbooks/rpc-method-inventory.md:9-14`). |
| Owned lane (9, switchable) | `owned_sign_v3`, `owned_apply_v3` (+ legacy `owned_apply`/`owned_unwrap_apply`) | Signed, state-validated FastPay methods, enabled by default; `--disable-owned-lane` is the emergency off-switch (`docs/rpc/overview.md`). |
| Operator / local-only (40) | `apply_batch`, `bridge_pause`, `batch_transfer`, `asset_orchard_swap_create` | Not remote methods at all. |

**[CORRECTED — the vote-RPC conflation]** An earlier draft of this report claimed that
`consensus_v2_timeout_vote` is likewise an unsigned, remotely-enabled request dispatchable
via `crates/node/src/rpc_cli.rs:1233,1342-1350,4668`. That is wrong. Those dispatch sites
are fastswap sites, and the two methods differ in exposure, not in request signing: both
requests are unsigned (`RpcRequest::empty`), both resulting votes are durably signed by
the validator — the fastswap request is remotely enabled by default, the timeout request
requires the operator's finality-submit switch.

- `fastswap_new_round_vote` — posture `authorized_protocol_mutation_public`,
  `remote_enabled_by_default: true`, inventory notes "unsigned request for an
  already-prepared swap; active validator persists and signs its recovery vote". The
  request builder (`crates/rpc_sdk/src/protocol_requests.rs:1650-1658`) builds
  `RpcRequest::empty(...)` with only `swap_id` + `target_round` — no signature field.
  The unsigned-REQUEST + remotely-enabled-by-default claim is solid ONLY for this
  method as a remote trigger: the resulting vote is durably signed by the validator
  (`sign_new_round_vote`, `crates/node/src/fastswap_service.rs:1635-1647`), and the
  handler refuses a vote before prepare (`:691-706`, "FastSwap new-round vote before
  prepare").
- `consensus_v2_timeout_vote` — posture `controlled_write_gated`,
  `remote_enabled_by_default: false`, `requires_finality_submit_switch: true`,
  `node_dispatch: false`, inventory notes EMPTY (no "unsigned" note). It is a member
  of the finality-gated method set (`RPC_FINALITY_TIMEOUT_VOTE_METHOD`,
  `crates/node/src/finality_view_recovery.rs:1`; `is_mempool_submit_signed_transfer_finality_method`,
  `crates/node/src/rpc_cli.rs:2618`), so the operator's `--allow-mempool-submit-finality`
  switch must be on for the RPC to be accepted at all. And the vote itself is
  **durably signed by the validator**: the RPC handler creates the vote via
  `create_rpc_finality_timeout_vote` (`finality_view_recovery.rs:358`) and the event
  records "validator durably signed a consensus-v2 timeout vote" (`:464-468`); the
  signing bytes come from `consensus_v2_timeout_vote_signing_bytes`
  (`crates/ordering_fast/src/consensus_v2.rs:468`), signed by the validator signer
  (`crates/node/src/validator_signer_guard.rs:1294`); the in-tree test is named
  `consensus_v2_timeout_vote_rpc_is_finality_gated_and_durably_signed`
  (`crates/node/src/main_parts/tests/rpc_serve_request_tests.rs:438`).
  The timeout-vote REQUEST is also unsigned — the in-tree test builds it with
  `RpcRequest::empty` (`:529`) — so the real contrast is the exposure gate, not
  signed-vs-unsigned: the fastswap request is remotely enabled by default, the
  timeout request requires the operator's finality-submit switch. The gate is an
  operator exposure control, not caller authentication.
  An unauthenticated caller cannot forge a timeout vote — the validator signs its own
  vote, and only when its operator enabled the finality-submit switch. The failure
  mode in §4.4 is reframed accordingly: the unauthenticated trigger is the fastswap
  new-round vote, not the timeout vote.

## 3. Agent-integration endpoints

"Agent" here means three distinct things in this tree; they are not one surface.

| Surface | What it exposes | Who can call it | Auth model | Location |
| --- | --- | --- | --- | --- |
| `postfiat-node rpc-serve` (read RPC) | 93 public read methods (§2.3) + HTTPS edge `/l1v2/rpc` (JSON POST) and `/l1v2/healthz` | Anyone who can reach the edge / replica | **None** — reads are unauthenticated by design; exposure is controlled by which methods the profile serves, not by caller identity. | `crates/node/src/rpc_serve_runtime.rs`; `ops/validator-rpc/README.md` (edge: `postfiat-rpc-http-edge.service` port 8650; TLS proxy `postfiat-rpc-public-edge.service` + `Caddyfile.public-rpc`, TLS 1.3 on 443). |
| `postfiat-node rpc-serve` (write RPC) | Signed mempool submit, Orchard batch create, private-action admission, FastSwap/FastLane mutations (§2.3) | Anyone reaching the validator's own `rpc-serve` (replicas cannot serve writes) | **Per-method, not per-caller:** signed transactions (owner signatures), quorum certificates, policy commands; operator flags gate the write paths; per-peer/global rate limits. No API key, no bearer token, no allowlist — the harness grep for `api.?key|bearer|Authorization` in `crates/node/src/rpc_*.rs` and transport files returns 0 hits. | `crates/node/src/rpc_cli.rs:94-141`; `docs/rpc/write-policy.md`; `docs/runbooks/public-rpc-operator-policy.md`. |
| FastPay RPC v2 (direct TLS 1.3 binary protobuf) | 3 methods: `METHOD_OWNED_SIGN_V3 = 1`, `METHOD_OWNED_APPLY_V3_FAST = 2`, `METHOD_OWNED_APPLY_V3_FULL = 3` | Any TLS client that can connect | TLS 1.3 server cert required; **mTLS optional** (`tls_client_ca_path: Option<…>` — without it, `with_no_client_auth()`). Application auth is the signed owned-transfer order / quorum of durable apply acks, not the TLS layer. 128 max concurrent connections, 300 s idle timeout, per-IP token-bucket rate limit 200/s burst 400. | `crates/node/src/fastpay_rpc_v2.rs:1-8` (doc header, TLS 1.3) [CORRECTED: was :7], `:31-46` (constants), `:935-946` (`FastPayRpcV2ServerConfig`), `:947-993` (`build_fastpay_v2_tls_server_config`), `:1216-1226` (`spawn_fastpay_rpc_v2_tls_listener`), `:995-1155` (dispatch). Spawned alongside `rpc-serve` (`crates/node/src/rpc_serve_runtime.rs:24-38`). |
| Transport CLI (`postfiat-node transport-*`) | 18 distinct `transport-*` command strings in `crates/node/src/main_parts/cli_dispatch.rs` (harness-counted), including `transport-listen`, `transport-dial`, `transport-batch-listen`, `transport-batch-serve`, `transport-batch-send`, `transport-block-vote-listen`, `transport-validator-serve`, `transport-block-vote-request`, `transport-certified-batch-round`, `transport-peer-certified-batch-round`, `transport-peer-certified-mempool-round`, `transport-certified-batch-loop`, `transport-peer-certified-batch-loop`, `transport-peer-certified-private-egress-loop`, `transport-validator-node` (the 15 named in the first research pass) plus `transport-certified-send-outbox-resume/verify/witness` | Local operator (shell access to the validator host) | Local CLI; the node signs with the validator key file (`validator_keys.json`, 0600-enforced) or via `--finality-signer-socket`. No network auth of its own — it speaks the same envelope-authenticated transport. | `crates/node/src/main_parts/cli_dispatch.rs:436-463` (dispatch); `crates/node/src/transport_runtime.rs`; `crates/node/src/transport_cli.rs`. |
| `validator-signer-serve` (external signer) | Signing service over a Unix socket; signs in place of the key file | Local processes on the validator host | Unix-socket **peer-UID checks**, no key-file fallback in socket mode (`docs/validators/overview.md:79-83`); `--finality-signer-socket` replaces `--finality-key-file` / `--finality-proposal-key-file` (`crates/node/src/main_parts/cli_dispatch_parts/group_03.rs:386-405`); `refuse_key_file_in_socket_mode` (`crates/node/src/transport_protocol.rs:74` [CORRECTED: was :73]). | `crates/node/src/validator_signer.rs`; `crates/node/src/validator_signer_guard.rs`; dispatch `crates/node/src/main_parts/cli_dispatch.rs:467`. |
| Governance agent (LLM ruleset pipeline) | Local, file-based: reads frozen evidence snapshots + gate reports under `docs/governance/agent/`, generates deterministic rulesets, guarded-apply candidates, inference receipts; model id `Qwen/Qwen3.6-27B-FP8` | Local operator / test harness | **None — not a network service.** No listener, no endpoint, no auth; it is a CLI/test module that reads/writes report files. The harness confirms 0 `TcpListener`/`TcpStream` hits in `governance_agent.rs` + `governance_agent_parts/`. | `crates/node/src/governance_agent.rs:1` (`DEFAULT_GOVERNANCE_AGENT_DIR = "docs/governance/agent"`); `crates/node/src/governance_agent_parts/gate_entrypoints.rs`. |
| Task Node validator binding | Binds a Task Node account to an L1 validator: Task Node issues a challenge (exact UTF-8, no newline/trimming/JSON), the validator signs it with ML-DSA-65 under context `postfiat-l1-v2/tasknode-validator-binding/v1`; Task Node verifies the signature against the public L1 registry key | Task Node (challenge issuer) + validator operator (proof producer) | Challenge-response signature; registry key is the trust anchor — "Require proof.ml_dsa_public_key EXACTLY matches the registry key… Never trust a caller-supplied key alone." Registry fetched from fixed trusted HTTPS URL only, no redirects, ≤1 MiB, freshness ≤3600 s old / ≤60 s future. | `tools/tasknode-validator-binding/CONTRACT-l1-validators.md`; canonical registry `https://research.goodalexander.com:18443/l1-registry/registry.json`; helper binary SHA-256 `63c5e3d5…aeca` (see contract). |
| Constrained signer (bridge relays) | `tools/postfiat-signer/postfiat_signer.py`: signs bounded JSON requests over an owner-only Unix socket with an encrypted Ethereum keystore | Local bridge-relay processes | Owner-only Unix socket; chain/route-digest/target-contract/function-selector/kind/value/fee/rolling-budget/idempotency checks; at most 4,096 durable idempotency records, fails closed at capacity; never accepts an RPC URL or policy override from a request. | `tools/postfiat-signer/README.md`. |
| `wallet-proxy` message protocol + server | Node `ws`-based message envelopes (X-Wing ML-KEM-768 inside `@noble/post-quantum` 0.7.1; see ML-KEM pack) for wallet ↔ node traffic, served by an HTTP/WebSocket server | Wallet clients | Per-message cryptographic envelopes; mutation dispatch requires an authenticated principal and an allowed browser Origin (`httpMutationAuthentication`, `acquireMutationAdmission`, `websocketOriginAllowed`). The package has only a `test` script and no `express` dependency, but it IS a server: `http.createServer` (`wallet-proxy/server.js:1338`), `WebSocketServer` (`:1367`), `server.listen` when invoked directly (`:1843`). [CORRECTED: the first pass called it "a library, not a server" — wrong.] | `wallet-proxy/server.js`; `wallet-proxy/package.json` (deps `@noble/post-quantum 0.7.1`, `ws ^8.23.1`). |
| Rust + Python RPC SDKs | `crates/rpc_sdk/src/` (incl. `fastswap_client.rs`, `fastswap_tcp.rs`, `wallet_sdk.rs`, `protocol_requests.rs`); Python client `python/postfiat_rpc/` | Any client developer | Same per-method auth as the RPC surface (signed requests; no SDK-level credential). | `crates/rpc_sdk/src/lib.rs`; `docs/rpc/methods.md:362-367` (source anchors). |
| `tools/` operator CLIs | `pft-lane-export-prover` (SP1), `postfiat-signer`, `tasknode-validator-binding`, `pfusdc-sol-relay`, `nav-reserve-proof`, `x402-facilitator`, etc. | Local operators | Local tools; each carries its own bounded auth (see signer/binding rows). | `tools/` (20 entries [CORRECTED: was 19], harness-counted). |

## 4. Failure modes

### 4.1 Network partition

- **What happens:** no quorum ⇒ no finalisation. Consensus needs `(2n/3)+1` votes
  (`crates/ordering_fast/src/lib.rs:345-353`); a side holding fewer than quorum cannot
  certify a block. The side that *does* hold quorum keeps finalising; the minority side
  stalls, its validators keep timing out views and signing timeout votes.
- **Recovery path (in code):** view timeout doubles per view (`min(base·2^min(v,16), max)`,
  `crates/node/src/validator_loop.rs:176-177`) up to 300 s, so a partitioned minority burns
  views slowly rather than spinning; when the partition heals, the timeout-certificate
  mechanism moves everyone to view+1 and the new proposer proposes with the certificate
  (`crates/node/src/validator_loop.rs:12-26`). A returning validator pulls missed blocks
  before voting (`crates/node/src/transport_runtime.rs:946-972`).
- **Liveness bound:** with 6 observed validators, quorum is 5 — any 2 validators down or
  partitioned stalls finalisation. Registry evolution is stricter: 3 seats can stall
  ratification (`docs/architecture/launch-topology-thresholds.md` §1).
- **What does NOT exist:** no partition detector, no "minority mode" read-only fallback,
  no automatic reconfiguration. A replica more than `--max-replica-lag-blocks` behind
  refuses reads with `replica_lagging` (`docs/specs/validator-rpc-profiles-v1.md:393`).

### 4.2 Eclipse

- **Can a node be isolated by attacker-controlled peers?** In the current design the attack
  surface is small *because* there is no peer discovery: a validator only talks to the
  peers listed in its topology file, and only accepts hellos/envelopes from node ids in
  that topology (`crates/node/src/transport_protocol.rs:1109-1139`) whose envelope
  signatures verify against the local registry (`:143-197`). An attacker cannot inject
  itself into a validator's peer set without (a) editing the victim's topology/registry
  files (local-host compromise) or (b) a governed registry admission (quorum ratification).
- **What is missing:** there is **no peer-diversity enforcement in code**. The launch
  doc *proposes* caps — ≤2 of 12 seats per hosting-provider family / ASN, ≤4 of 12 per
  country, ≥4 distinct countries (`docs/architecture/launch-topology-thresholds.md` §2.1-2.2)
  — but the doc states it "decides nothing" (`:10`) and the caps are enforced only by an offline
  preflight script (`python/postfiat_rpc/placement_preflight.py`), not by the node.
  The harness confirms no placement-cap enforcement exists in `crates/node/src/`.
  There is no IP-colocation penalty (cf. gossipsub P6), no peer scoring, no banning.
- **Residual risk:** if the operator's topology file concentrates peers on one provider/ASN
  (or the registry does), a provider-level outage partitions the set exactly as a network
  partition (§4.1). The node itself will not notice or route around it — there is no
  alternate peer to fall back to, because the peer set is the topology file.

### 4.3 Peer churn

- **Join/leave:** only via governed registry ops (admit/remove/suspend/reactivate/rotate_key,
  `crates/consensus_cobalt/src/core_types.rs:1040-1044`) + distributing a new topology file.
  No in-protocol join, no address advertisement, no peer exchange.
- **Stale peers:** authenticated transport health probes exist
  (quorum-level, in the peer-certified batch loop), but the transport
  layer has no stale-peer expiry and no eviction. A dead peer is simply never dialled successfully; a validator that stops
  voting is visible only indirectly (missing votes → timeout votes → view changes;
  `block_vote_records` / `block_attendance` public reads expose per-height attendance,
  `docs/rpc/methods.md`).
- **Peer scoring/banning:** **not found.** The harness grep for `ban|peer.?score|scoring|eclipse`
  in `crates/network/src/` + the transport files returns 0 hits. The only "score" in the
  admission path is the offline deterministic admission score (diversity sub-score weight
  10/100, `docs/architecture/launch-topology-thresholds.md` §2.1).
- **Reconnect:** no automatic redial for non-idempotent messages (explicitly refused,
  `crates/node/src/transport_runtime.rs:3521`). Tx-share and timeout votes are re-sent by
  the validator loop on its own timers, not by a connection manager.

### 4.4 Unauthenticated agent calls

**[CORRECTED]** The first research pass conflated the two vote RPCs. The corrected
finding, verified by the harness (`vote/*` checks, all PASS):

- **Read RPC (93 methods):** unauthenticated by design. Impact is bounded to reads, but
  note `block_vote_records` / `block_attendance` expose per-validator voting behaviour,
  and `validators`/`manifests` expose the active registry — reconnaissance is free.
- **Unsigned protocol mutation reachable by default (the sharpest finding):**
  `fastswap_new_round_vote` accepts an **unsigned RPC request** that causes the
  validator to persist and sign its recovery vote for an already-prepared swap
  (`docs/runbooks/rpc-method-inventory.md:9-14`; request builder
  `crates/rpc_sdk/src/protocol_requests.rs:1650-1658`, `RpcRequest::empty`;
  dispatchable via `crates/node/src/rpc_cli.rs:1233,1342-1350,4668`). An
  unauthenticated caller who can reach a validator's `rpc-serve` can trigger
  new-round votes. The damage is bounded by protocol rules (a new-round vote needs
  prepared swap state; the validator signs its own recovery vote), but the trigger
  itself requires no credential.
- **`consensus_v2_timeout_vote` is NOT in that class:** it is `controlled_write_gated`,
  `remote_enabled_by_default: false`, requires the operator's
  `--allow-mempool-submit-finality` switch, and the vote is durably signed by the
  validator's own key (see §2.3). An unauthenticated caller cannot trigger timeout
  votes through this RPC unless the operator enabled the finality-submit switch —
  and even then the caller supplies only the request; the validator signs its own
  vote. The earlier "unauthenticated caller can trigger timeout votes" framing is
  withdrawn.
- **Signed-but-public mutations:** FastSwap/FastLane methods are remotely enabled but
  self-authorising (signed intent / certificate / policy command). A caller without the
  right signature cannot use them — the signature *is* the auth.
- **Gated writes:** mempool submit / Orchard batch create / private-action admission are
  off unless the operator enables the exact flag; the public edge refuses them regardless.
- **Transport hello:** unauthenticated identity claim (no signature), but a hello alone
  grants nothing — every envelope after it must carry a valid ML-DSA-65 signature from a
  registry key (`crates/node/src/transport_protocol.rs:143-197`).
- **FastPay RPC v2 without mTLS:** if the operator omits `tls_client_ca_path`, any TLS
  client can connect; authorisation then rests solely on the signed order / quorum acks.
  No API key exists anywhere on the RPC surface (harness grep, 0 hits).

### 4.5 Stale peer state

- **Stale registry:** the registry is a local file (`validator_registry.json`); each node
  has its own copy. Envelope auth verifies the signer's key **against the local copy**
  (`crates/node/src/transport_protocol.rs:87-96,168-176`). If a node's copy is stale
  (key rotated but file not updated), it rejects valid peers and/or accepts a rotated-out
  key until the file is refreshed. There is no registry-sync protocol; distribution is
  an operator/governance process (registry updates are ratified, then files are
  distributed — the mechanism is not in the transport code).
- **Stale topology:** same shape — a stale topology file means dialling dead hosts and
  rejecting new peers (hello validation requires the peer id to be in the local topology,
  `crates/node/src/transport_protocol.rs:1123-1128`). `topology_id` is a hash of the
  topology contents, so two nodes with different topology files fail hello validation
  against each other (`:1120-1122`).
- **Stale replica state:** bounded by design — a replica more than `--max-replica-lag-blocks`
  behind refuses reads with `replica_lagging`; catch-up verifies every block's certificate
  and tip/root (`crates/node/src/rpc_cli.rs:5214-5750`); weekly full audit re-verifies the
  whole state and the replica refuses reads until an audit passes
  (`ops/validator-rpc/README.md:13`).

## 5. Published baselines (verified live 2026-12-04)

### 5.1 libp2p gossipsub peer scoring

GossipSub v1.1 scores every connected peer locally as a weighted sum of topic and global
components: P1 time-in-mesh (rewards sustained participation), P2 first-message deliveries,
P3 mesh-delivery deficit (quadratic penalty for slow/under-delivering mesh peers), P3b sticky
mesh-failure penalty, P4 invalid messages (quadratic penalty), plus P5 application-specific,
P6 IP colocation, and P7 behaviour penalty. Scores drive thresholds: below the gossip
threshold a peer's gossip is suppressed; below publish/graylist thresholds it is
progressively cut off. Mesh degree is bounded (defaults D=6, D_low=4, D_high=12; Ethereum
uses 8/6/12). The contrast with PFTL is total: gossipsub is a permissionless, dynamic,
score-driven mesh; PFTL is a permissioned, static, registry-driven clique with no scoring
at all — which removes the whole class of score-manipulation attacks but also removes any
adaptive response to a misbehaving peer.
Sources: https://deepwiki.com/libp2p/go-libp2p-pubsub/4-peer-scoring-system,
https://www.spark.money/glossary/gossipsub.

### 5.2 CometBFT / Tendermint peer exchange (PEX) and sentry architecture

CometBFT nodes discover peers through seed nodes (crawler-mode full nodes that return only
a top percentile of best-known peers, then disconnect) plus a persistent address book and
the PEX reactor, which gossips peer addresses only in response to a solicited request
(unsolicited address lists are rejected; one request per ensure-peers period). Config caps
inbound (default 40) and outbound (default 10) peers, with `persistent_peers` always
re-dialled (exponential backoff) and `unconditional_peer_ids` bypassing limits. Validators
are expected to accept **no** inbound connections and hide behind sentry nodes that never
report the validator's address in PEX — the sentry pattern, plus disabling PEX on the
validator, is the primary eclipse/DDoS defence. PFTL's static topology file is the
limiting case of this model: the "persistent peers" list is the *entire* peer set, PEX is
absent, and there is no sentry tier — the validator's p2p port is the only peer surface,
protected only by bind-host validation and envelope signatures.
Sources: https://docs.cosmos.network/cometbft/v0.38/spec/p2p/legacy-docs/Peer-Discovery,
https://pkg.go.dev/github.com/KYVENetwork/cometbft/v100/p2p/pex.

### 5.3 XRPL peer protocol and Unique Node List (UNL)

XRPL runs a custom binary protocol over TCP (default peer port 51235) with three discovery
mechanisms: bootstrap from hardcoded validator addresses, a `GET_PEERS` peer-exchange
(max 50 peers per reply), and DNS resolution. Consensus trust is separate from transport:
each server is configured with a UNL — the set of validators it trusts — and only UNL
members' validations count toward the 80% supermajority; a validator not on anyone's UNL
still relays and validates but has no say. Validator Lists (XLS-0045) are signed,
sequenced, expiring publications with a future effective date so the network switches UNLs
simultaneously; an expired UNL leaves a node unable to fully validate. PFTL's registry
plays the UNL's role (membership = trust), but with two differences: PFTL's registry is a
local file with no signed publication, expiry, or simultaneous-switch mechanism, and PFTL
folds transport membership and consensus trust into the same list, whereas XRPL keeps peer
connectivity (anyone may connect) distinct from UNL trust.
Sources: https://xls.xrpl.org/xls/XLS-0045-prepublish-validator-lists.html,
https://xrpl.org/docs/infrastructure/configuration/server-modes/run-xrpld-as-a-validator.

## 6. Transport security

- **Validator P2P transport: plaintext, unauthenticated at the transport layer.**
  Plain TCP + newline-delimited JSON (`crates/node/src/transport_protocol.rs:639-726`).
  The codebase says so explicitly in the bind-host validator:
  "transport listener host `{host}` would expose plaintext unauthenticated traffic;
  direct public and wildcard binds are disabled, so bind to loopback behind an
  authenticated TLS edge or to a private overlay address"
  (`crates/node/src/transport_protocol.rs:2252-2262`). The same check gates `rpc-serve`
  (`crates/node/src/rpc_cli.rs:4233-4243`). No TLS, no Noise on this path — `rustls` is
  a dependency of `crates/node` (`crates/node/Cargo.toml:67-68`) but is used only for
  the FastPay v2 server and HTTPS clients (reqwest `rustls-tls`), not for validator P2P.
  The harness confirms 0 TLS-library references in the transport files.
- **What protects the plaintext channel instead (all application-layer):**
  (a) topology/registry membership — only listed node ids are accepted
  (`crates/node/src/transport_protocol.rs:1109-1139`);
  (b) per-envelope ML-DSA-65 signatures over a domain-bound auth message
  (`transport_auth_message`, `:383-397`; sign `:56-110`, verify `:143-197`), with the
  signer key checked against the local registry and algorithm pinned to ML-DSA-65;
  (c) payload binding — `verify_message_payload()` (`crates/network/src/lib.rs:249-268`)
  re-derives the payload hash and message id from the domain (chain_id, genesis_hash,
  protocol_version) + topic + payload, so a frame cannot be replayed across chains or
  topics;
  (d) health-request nonces (96 lowercase hex, `:308-337`);
  (e) private-key file permissions enforced (0600-style checks,
  `:408-449` `validate_transport_private_file_permissions`);
  (f) the external signer path (`validator-signer-serve`) signs in place with Unix-socket
  peer-UID checks and no key-file fallback.
- **FastPay RPC v2 is the TLS exception:** TLS 1.3 (`rustls` + `ring`), server cert
  mandatory, mTLS client-CA optional (`crates/node/src/fastpay_rpc_v2.rs:947-993`).
- **Public edge:** browser/client-facing TLS is provided by the deployment, not the node:
  Caddy TLS 1.3 on 443 → HTTP edge (loopback, port 8650) → `rpc-serve` on loopback
  (`ops/validator-rpc/README.md`).
- **No forward secrecy, no session keys, no key rotation on the wire** for validator P2P:
  the same long-lived ML-DSA-65 validator key signs every envelope; rotation is a
  governed registry operation (`rotate_key`), not a protocol handshake. No Noise-style
  handshake exists.

## 7. Unverified / not found

- **Exact #499 diff:** UNVERIFIED (no git commands run inside the checkout, per task
  compliance). Network-neutral conclusion is [ANALISIS] from textual evidence (§0).
- **`rpc-serve` default port:** there is none — `rpc-serve` requires an
  explicit `--port` flag (`crates/node/src/main_parts/cli_dispatch_parts/group_03.rs:329`); omission produces `missing --port` (`crates/node/src/main_parts/runtime_helpers.rs:353-357`). Observed ports come from docs/ops (27650 private
  replica, 27651 public replica, 27700 raw TCP follower, 8650 HTTP edge).
- **Genesis/bootstrapping protocol:** no dynamic network peer-bootstrap
  protocol was identified in the inspected transport paths (harness grep
  for `bootstrap|peer.?exchange|address.?advertis` returns 0 hits); local
  genesis creation and verification code exists (`init` / `init_consensus_v2`,
  `crates/node/src/lifecycle_queries.rs:326,350`; `create_governance_genesis_bundle`,
  `crates/node/src/governance.rs:2579`). [CORRECTED: the first pass said genesis is a doc/spec process, not in-tree code — wrong.]
- **Peer discovery / DHT / gossip / PEX / QUIC / libp2p:** NOT FOUND (harness greps
  return 0 hits in the transport trees; only unrelated hits outside them).
- **Peer scoring / banning / eviction / eclipse mitigation in code:** NOT FOUND (harness
  greps return 0 hits).
- **API keys / bearer tokens / caller allowlists on any RPC or transport surface:**
  NOT FOUND (harness grep returns 0 hits).
- **Keepalive / TCP heartbeat on the P2P channel:** NOT FOUND — only consensus-level
  heartbeat blocks (300 s) and the RPC `keep_alive` flag (in RPC files, not transport).
- **Automatic redial / reconnect manager:** NOT FOUND — explicitly refused for
  non-idempotent vote requests (`crates/node/src/transport_runtime.rs:3521`).
- **A "full node" / "observer" role in code:** NOT FOUND as a runnable mode — only
  validator (`standard` profile) and read-replica (`private-replica` /
  `public-replica`) profiles exist (`crates/node/src/rpc_read_cache.rs:11-16`).
- **Registry distribution/sync protocol:** topology-file distribution is
  NOT FOUND — how a new topology file reaches every node is an operator
  process, not code. Registry STATE is a different matter: it propagates
  through committed blocks — `storage_commit.rs` writes the registry file
  as a compatibility mirror of the authenticated transactional value, and
  catch-up handles registry changes from applied blocks
  (`crates/node/src/rpc_cli.rs:5384-5408`); the transport authentication path
  reads the local registry mirror. [CORRECTED: the first pass reduced the
  registry to an operator-distributed file with no code path — wrong.]
- **"SP1 guest identity" storage location:** the identity is recorded by the release
  process (`docs/release-process.md:77`, `programs/pft-lane-export/releases.json`); no
  Rust code stores a `guest_identity` value (0 hits in `*.rs`), so the exact record the
  #499 change writes could not be located from text search alone. [CORRECTED — the
  first pass claimed the string occurs nowhere in the tree; it occurs in docs about
  SP1 guest builds.]
- **Live baseline details** (gossipsub P5–P7 weights, CometBFT default PEX periods, XRPL
  peer message types) are as reported by the linked primary sources on 2026-12-04; the
  pack build should re-verify any number it cites against those sources at build time.

## 8. Build verification (harness evidence)

- Pipeline: All 132 harness checks PASSED (0 failed, 0 skipped); all 34 audit
  self-tests PASSED; all 8 mutation tests DETECTED. See `outputs/results.json`,
  `outputs/audit.log`, `outputs/selftest.log`, `outputs/inventory.txt`.
- Absence greps (harness-measured, transport trees): 0 discovery hits,
  0 scoring hits, 0 API-key hits, 0 keepalive hits.
- RPC inventory: 177 methods in the inventory (93 read-only public, 12 public
  protocol mutations, 17 controlled-write gated, 9 owned-lane, 4 privacy-alpha,
  2 private-action, 40 operator/local-only, 0 unclassified) — tallied from the
  committed JSON (generated 2026-12-01 from e4be40e8, dirty tree); 111 METHOD_
  constants in `crates/rpc_sdk/src` (108 in `protocol_requests.rs`).
- Vote RPCs: fastswap_new_round_vote is unsigned + remotely enabled by default;
  consensus_v2_timeout_vote is controlled_write_gated, not remotely enabled,
  requires the finality-submit switch, and is durably signed by the validator.
- Counts tallied by the harness at run time: 8 transport topics, 18 transport
  CLI subcommands, 20 tools/ entries, 6 observed validators (quorum 5).
- The 8 mutations (base-port rename, quorum-formula change, plaintext-quote
  deletion, RPC-count flip, fastswap-posture flip, timeout-vote-gate flip,
  envelope-registry-check removal, SDK-count flip) are all DETECTED by the
  harness in a fresh process.
