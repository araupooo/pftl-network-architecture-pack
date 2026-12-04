# Gap Analysis — PFTL Network-Architecture and Agent-Integration

Pinned source: postfiatl1v2 @ `719b949a`. There are 12 gaps (G-S1–G-S12).

All 119 harness checks PASSED (0 failed, 0 skipped); all 34 audit
self-tests PASSED; all 8 mutation tests DETECTED.

Each gap names the claim(s) that establish it and the failure mode(s)
it feeds. "Measured" means the harness counted or located it; "doc"
means it is stated in a document in the tree.

### G-S1 — No peer discovery: the peer set is the topology file

- **What:** there is no DHT, Kademlia, gossip, libp2p, QUIC, or PEX
  anywhere in the transport trees (0 hits, claim C04). A validator
  only talks to the peers listed in its local topology file.
- **Consequence:** membership changes require distributing new files
  to every node; a node cannot discover a replacement peer when one
  dies. Feeds F1 (partition) and F2 (eclipse via concentration).
- **Scope:** by design (permissioned clique), not an oversight — but
  the design has no compensating mechanism for peer loss.

### G-S2 — Plaintext P2P: no TLS/Noise, no forward secrecy, no session keys

- **What:** validator P2P is plain TCP + newline JSON; the codebase
  calls it "plaintext unauthenticated traffic" (claim C15); no TLS
  library is referenced in the transport files (0 hits, claim C16).
  The same long-lived ML-DSA-65 validator key signs every envelope;
  rotation is a governed registry operation, not a protocol handshake.
- **Consequence:** anyone on the path reads every frame and can
  replay the transport bytes (envelope auth limits what a replay can
  achieve — see §6 of the research report). Feeds F5 (plaintext
  interception) and F6 (key compromise).

### G-S3 — No peer scoring, banning, keepalive, or redial

- **What:** no peer scoring, banning, or eclipse handling in the
  transport trees (0 hits, claim C24); no TCP keepalive on the P2P
  channel (0 hits, claim C26); no silent redial for non-idempotent
  votes — explicitly refused in code (claim C27).
- **Consequence:** a misbehaving peer is never penalised, a dead peer
  is never evicted, and a dropped vote is never re-sent by the
  transport layer. The only feedback is indirect (missing votes →
  timeout votes → view changes). Feeds F3 (peer churn) and F8 (dead
  peer invisible).

### G-S4 — Unsigned hello: identity claim precedes authentication

- **What:** the `TransportHello` carries no signature field (claim
  C09); hello validation checks topology_id, node id, and chain
  domain (claim C10) but a hello alone is an unauthenticated identity
  claim — authentication happens per envelope, after the hello.
- **Consequence:** a hello grants nothing by itself, but the handshake
  leaks the node's topology_id, height, and state root to any TCP
  peer before any signature is checked. Feeds F4 (unauthenticated
  agent calls) at the reconnaissance level.

### G-S5 — Unsigned fastswap new-round vote, remotely enabled by default

- **What:** `fastswap_new_round_vote` is an unsigned RPC request
  (`RpcRequest::empty`, only `swap_id` + `target_round`) with posture
  `authorized_protocol_mutation_public` and `remote_enabled_by_default:
  true` (claim C37). It is the only unsigned remotely-enabled
  protocol mutation in the inventory.
- **Consequence:** any caller who can reach a validator's `rpc-serve`
  can trigger new-round votes for already-prepared swaps, with no
  credential. Damage is bounded by prepared state and by the fact
  that the validator signs its own recovery vote — but the trigger
  itself is free. Feeds F4. Remediation R1.

### G-S6 — No peer-diversity enforcement in code

- **What:** the launch doc proposes ≤2 of 12 seats per
  hosting-provider family / ASN and ≤4 of 12 per country, but the doc
  "decides nothing" and the caps are enforced only by the offline
  preflight script (claim C46). The harness confirms no placement-cap
  enforcement exists in `crates/node/src/`.
- **Consequence:** a topology file that concentrates peers on one
  provider/ASN partitions the set exactly like a network partition,
  and the node will not notice or route around it. Feeds F2.

### G-S7 — Stale registry / stale topology: local files, topology distribution is operator-only

- **What:** the registry and topology are local files per node, and
  there is no topology-file distribution protocol in code (claim C51
  — UNTESTABLE as a code search, confirmed by absence). Registry STATE
  is a different matter: it propagates through committed blocks
  (`storage_commit.rs` writes the registry file as a compatibility
  mirror of the authenticated transactional value; catch-up handles
  registry changes, `rpc_cli.rs:5384-5408`); the transport
  authentication path reads the local registry mirror. Envelope
  auth checks the key against the node's own local registry copy.
- **Consequence:** a stale copy rejects valid peers and/or accepts a
  rotated-out key until an operator refreshes the file; two nodes
  with different topology files fail hello validation against each
  other (`topology_id` is a content hash). Feeds F3 (stale peer state).

### G-S8 — No partition detector or minority-mode fallback

- **What:** no partition detector, no minority-mode read-only
  fallback, no automatic reconfiguration exists in the transport or
  consensus code (research report §4.1). A replica more than
  `--max-replica-lag-blocks` behind refuses reads with
  `replica_lagging` (claim C29, SECONDARY).
- **Consequence:** a minority side stalls silently, burning views
  slowly (view timeout doubles to 300 s) until the partition heals.
  Feeds F1.

### G-S9 — FastPay RPC v2 without mTLS: any TLS client can connect

- **What:** TLS 1.3 server cert is required but the client CA is
  optional (`tls_client_ca_path: Option<…>`; without it,
  `with_no_client_auth()`) — claim C32. Authorisation then rests
  solely on the signed owned-transfer order / quorum of durable
  apply acks.
- **Consequence:** an unauthenticated TLS client can reach the
  FastPay dispatch and probe it; only the application-layer
  signatures stand between the caller and the owned-lane methods.
  Feeds F7.

### G-S10 — Registry ratification is stricter than consensus

- **What:** registry ratification quorum is `ceil(4n/5)` (10 of 12 at
  genesis minimum) while consensus quorum is `(2n/3)+1` (5 of 6
  observed) — research report §1, proposal doc. **This is conditional
  on adoption, not a measured property of the pinned implementation:**
  the thresholds doc states "This document decides nothing", and the
  code's own quorum enforcement is the activation-dependent BFT
  governance quorum (`consensus_artifacts.rs:3725-3736`). If the
  proposal were adopted, three seats could stall registry evolution.
- **Consequence:** membership changes (admit/remove/rotate_key) can
  stall while consensus still finalises, leaving a compromised or
  dead key in the registry longer than the chain is down. Feeds F3
  and F6.

### G-S11 — RPC inventory generated from another revision

- **What:** the inventory doc + JSON were generated 2026-12-01 from
  git revision e4be40e8 (dirty tree), not from this pin (claims C33,
  C36 — COMPUTED-FROM-PUBLISHED). The harness tallies the committed
  document and cross-checks the SDK constants against the pin (111),
  but the 177-method semantic claim about the pin is SECONDARY.
- **Consequence:** a method added, removed, or re-postured between
  e4be40e8 and 719b949a would not appear in the inventory; the pack's
  RPC counts are only as fresh as the generator's last run. Feeds F4
  (an unlisted remotely-enabled method would be invisible).

### G-S12 — Dead-peer visibility is indirect only

- **What:** authenticated transport health probes exist (quorum-level,
  in the peer-certified batch loop), but the transport layer has no
  stale-peer expiry and no eviction (research report §4.3). A
  validator that stops voting is visible only indirectly: missing
  votes → timeout votes → view changes, exposed via the public
  `block_vote_records` / `block_attendance` reads.
- **Consequence:** operators learn a peer died from consensus
  symptoms, not from a per-peer transport alert; there is no metric
  and no automatic response at the peer level. The batch loop does
  clear its readiness file, log degraded health, and pause progress
  when quorum health fails — but that is quorum-level, not per-peer.
  Feeds F3 and F8.
