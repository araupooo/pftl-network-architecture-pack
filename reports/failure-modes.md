# Failure Modes — PFTL Network-Architecture and Agent-Integration

Pinned source: postfiatl1v2 @ `719b949a`. There are 8 failure modes
(F1–F8).

All 119 harness checks PASSED (0 failed, 0 skipped); all 34 audit
self-tests PASSED; all 8 mutation tests DETECTED.

Each failure mode states the trigger, what the code does, what does
not exist, and the gap(s) it realises. Claims are cited per mode.

## F1 Network partition — quorum loss stalls finalisation

- **Trigger:** any 2 of the 6 observed validators down or partitioned
  (quorum is 5, claim C18).
- **What the code does:** consensus needs `(2n/3)+1` votes; a side
  holding fewer than quorum cannot certify a block. The minority side
  stalls, its validators keep timing out views and signing timeout
  votes (claims C20, C21). View timeout doubles per view to a 300 s
  cap (claim C19), so a partitioned minority burns views slowly rather
  than spinning. When the partition heals, the timeout-certificate
  mechanism moves everyone to view+1 and the new proposer proposes
  with the certificate.
- **What does NOT exist:** no partition detector, no minority-mode
  read-only fallback, no automatic reconfiguration (gap G-S8). A
  replica more than `--max-replica-lag-blocks` behind refuses reads
  with `replica_lagging` (claim C29).
- **Gaps:** G-S1, G-S8. **Remediations:** R3, R6.

## F2 Eclipse via topology concentration

- **Trigger:** the operator's topology file (or registry) concentrates
  peers on one hosting provider / ASN / country.
- **What the code does:** a validator only talks to the peers in its
  topology file (claim C04) and only accepts hellos/envelopes from
  node ids in that topology whose envelope signatures verify against
  the local registry (claims C10, C12). An attacker cannot inject
  itself into a validator's peer set without editing the victim's
  files or a governed registry admission.
- **What does NOT exist:** no peer-diversity enforcement in code
  (claim C46, gap G-S6); no IP-colocation penalty, no peer scoring,
  no banning (claim C24). The node will not notice or route around a
  provider-level outage — there is no alternate peer to fall back to,
  because the peer set is the topology file.
- **Gaps:** G-S1, G-S6. **Remediations:** R3.

## F3 Stale peer state — registry / topology drift

- **Trigger:** a key rotates (or a peer is admitted/removed) and one
  node's local registry/topology file is not refreshed; or two nodes
  run different topology files.
- **What the code does:** envelope auth verifies the signer's key
  against the node's own local registry copy (claim C12); hello
  validation requires the peer id to be in the local topology and the
  `topology_id` to match (claim C10) — `topology_id` is a hash of the
  topology contents (claim C05), so different files fail validation
  against each other.
- **What does NOT exist:** no topology-file distribution protocol in
  code (claim C51); registry state propagates through committed blocks,
  not through a sync protocol of its own (gap G-S7); no stale-peer
  expiry, no eviction (gap G-S12); registry ratification needs
  `ceil(4n/5)` under the launch proposal (gap G-S10 — conditional on
  adoption, not a measured property of the pinned implementation), so
  membership changes can stall while consensus still finalises.
- **Gaps:** G-S7, G-S10, G-S12. **Remediations:** R4, R6.

## F4 Unauthenticated agent calls — the fastswap vote trigger

- **Trigger:** an unauthenticated caller reaches a validator's
  `rpc-serve` and calls `fastswap_new_round_vote`.
- **What the code does:** the request is unsigned
  (`RpcRequest::empty`, only `swap_id` + `target_round`) and the
  method is remotely enabled by default (claim C37). The validator
  persists and signs its recovery vote for the already-prepared swap.
  Damage is bounded by prepared swap state and by the fact that the
  validator signs its own vote — but the trigger itself requires no
  credential.
- **What does NOT exist:** no caller auth of any kind on the RPC
  surface — no API key, no bearer token, no allowlist (claim C25);
  reads are unauthenticated by design (93 methods), so
  `block_vote_records` / `block_attendance` expose per-validator
  voting behaviour for free.
- **Corrected scope:** `consensus_v2_timeout_vote` is NOT in this
  class — it is controlled-write-gated, not remotely enabled, requires
  the operator's finality-submit switch, and the vote is durably
  signed by the validator (claims C38, C39, C40). An unauthenticated
  caller cannot trigger timeout votes through it while the
  finality-submit switch is disabled; when enabled, a reachable caller
  can request a vote subject to the handler's parent, height, view and
  signing-safety checks — and the request itself is unsigned, like the
  fastswap request, so the gate is an operator exposure control, not
  caller authentication.
- **Gaps:** G-S4, G-S5, G-S11. **Remediations:** R1, R8.

## F5 Plaintext interception on the P2P channel

- **Trigger:** an attacker on the path between two validators
  (same LAN, compromised overlay, hostile transit).
- **What the code does:** validator P2P is plain TCP + newline JSON
  (claim C15); no TLS library is referenced in the transport files
  (claim C16). The attacker reads every frame.
- **What protects the channel instead:** topology/registry membership
  (claims C10, C12), per-envelope ML-DSA-65 signatures over a
  domain-bound auth message (claim C13), payload-hash binding (claim
  C13), 96-char health nonces (claim C14). A replayed frame cannot
  cross chains or topics, and a forged envelope fails the registry
  key check — but the attacker still learns heights, roots, votes,
  and batch contents.
- **What does NOT exist:** no forward secrecy, no session keys, no key
  rotation on the wire (gap G-S2).
- **Gaps:** G-S2. **Remediations:** R2.

## F6 Validator key compromise — long-lived signing key

- **Trigger:** a validator's ML-DSA-65 key file (or the external
  signer socket) is compromised.
- **What the code does:** the same key signs every envelope; rotation
  is a governed registry operation (`rotate_key`), not a protocol
  handshake (gap G-S2). The external signer signs in place with
  Unix-socket peer-UID checks and no key-file fallback (claim C43
  area; `validator-signer-serve`).
- **What does NOT exist:** no session keys, no forward secrecy, no
  in-protocol rotation; registry ratification needs `ceil(4n/5)` under
  the launch proposal (gap G-S10 — conditional on adoption), so
  rotating a compromised key out can stall while consensus still
  finalises. Key-file permissions are enforced
  (0600-style checks, `validate_transport_private_file_permissions`).
- **Gaps:** G-S2, G-S10. **Remediations:** R2, R4.

## F7 FastPay RPC v2 without mTLS

- **Trigger:** the operator omits `tls_client_ca_path` when spawning
  FastPay RPC v2, and an unauthenticated TLS client connects.
- **What the code does:** TLS 1.3 server cert is required, but the
  client CA is optional (claim C32). Application auth is the signed
  owned-transfer order / quorum of durable apply acks, not the TLS
  layer. Limits: 128 max concurrent connections, 300 s idle timeout,
  per-IP token-bucket 200/s burst 400 (claim C31).
- **What does NOT exist:** no caller identity at the TLS layer without
  mTLS; the dispatch is reachable by any TLS client that can connect.
- **Gaps:** G-S9. **Remediations:** R7.

## F8 Peer churn — dead peer invisible to the transport layer

- **Trigger:** a validator stops voting (crash, network loss, key
  rotation without file refresh).
- **What the code does:** authenticated transport health probes exist
  (quorum-level, in the peer-certified batch loop — gap G-S12), but the
  transport layer has no stale-peer expiry and no eviction; no peer
  scoring or banning (claim C24); no silent redial for non-idempotent
  votes (claim C27). Tx-share and timeout votes are re-sent by the
  validator loop on its own timers, not by a connection manager.
- **What does NOT exist:** no alert, no metric, and no automatic
  response at the peer level. The operator learns a peer died from
  consensus symptoms (missing votes → timeout votes → view changes),
  visible only indirectly via the public `block_vote_records` /
  `block_attendance` reads. (The batch loop's readiness-clearing and
  degraded-health warning are quorum-level, not per-peer.)
- **Gaps:** G-S3, G-S12. **Remediations:** R6.
