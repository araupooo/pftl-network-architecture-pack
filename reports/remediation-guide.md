# Remediation Guide — PFTL Network-Architecture and Agent-Integration

Pinned source: postfiatl1v2 @ `719b949a`. There are 8 severity-ranked
remediations (R1–R8).

All 132 harness checks PASSED (0 failed, 0 skipped); all 34 audit
self-tests PASSED; all 8 mutation tests DETECTED.

Severity is the pack's judgement from the harness evidence: HIGH
means an unauthenticated trigger or a systemic exposure with a
concrete exploit path; MEDIUM means a missing defence whose absence
is bounded by a compensating control; LOW means a process fix with no
live exposure. Each remediation names the failure mode(s) it fixes
and the claim(s) that justify it.

## R1 HIGH — Authenticate the fastswap new-round vote

- **Fixes:** F4
- **Justification:** `fastswap_new_round_vote` is the only unsigned
  remotely-enabled protocol mutation in the inventory: the request
  builder uses `RpcRequest::empty` with only `swap_id` + `target_round`
  (claim C37), posture `authorized_protocol_mutation_public`,
  `remote_enabled_by_default: true`. Any caller who can reach a
  validator's `rpc-serve` can trigger new-round votes for
  already-prepared swaps with no credential. The request is unsigned;
  the resulting vote IS durably signed by the validator
  (`sign_new_round_vote`, `crates/node/src/fastswap_service.rs:1635-1647`)
  and the handler already requires locally prepared swap state
  (`:691-706`) — so the exposure is the unauthenticated trigger, not a
  forged vote. Remote enablement is confirmed by the dispatch sites
  (`crates/node/src/rpc_cli.rs:4668`, allowlist `:4686-4690`).
  Commit-anchored justification:
  https://github.com/postfiatorg/postfiatl1v2/blob/719b949adf682bc5675045b649af1031f095ab7f/crates/rpc_sdk/src/protocol_requests.rs#L1650-L1658
- **Fix:** require explicitly authorised caller credentials on the
  new-round vote request (a caller signature over swap_id +
  target_round + a freshness bound, verified against an operator
  allowlist), or put `rpc-serve` behind an authenticated access
  boundary. Prepared-state evidence and the validator's own vote
  signature are protocol-validity controls, not caller
  authentication — the handler already requires prepared state, and
  the validator's signature authenticates the validator, not the
  requesting caller — so neither substitutes for caller credentials.
  Until then, do not expose `rpc-serve` on any interface an
  unauthenticated caller can reach — bind loopback behind the
  authenticated TLS edge, as the bind-host validator already requires
  for the transport listener. (Severity HIGH is the pack's
  trigger-based rubric for an unauthenticated remote trigger, not
  evidence of forgery or consensus compromise.)
- **Scope note:** `consensus_v2_timeout_vote` does NOT need this fix —
  it is already controlled-write-gated, requires the finality-submit
  switch, and the vote is durably signed by the validator (claims C38,
  C39, C40). Do not "fix" it by conflating it with the fastswap vote.

## R2 HIGH — Add TLS/Noise to validator P2P, or document the overlay requirement as a launch gate

- **Fixes:** F5, F6
- **Justification:** validator P2P is plain TCP + newline JSON; the
  codebase itself calls it "plaintext unauthenticated traffic" (claim
  C15) and no TLS library is referenced in the transport files (claim
  C16). The same long-lived ML-DSA-65 key signs every envelope, with
  no forward secrecy and no session keys (gap G-S2).
- **Fix:** either wrap the P2P channel in TLS 1.3 (rustls is already a
  dependency of `crates/node`, used for FastPay v2) or Noise, with the
  validator registry as the trust anchor for peer certificates; or
  make the private-overlay requirement a launch gate — refuse to start
  `transport-validator-serve` unless the bind host is loopback or a
  private overlay address AND the operator has attested the overlay
  (the bind-host validator already refuses public/wildcard binds; it
  should also refuse to run unprotected on a routable private address
  without an overlay attestation). Either way, add in-protocol key
  rotation (a session-key handshake) so a compromised long-lived key
  does not compromise all past traffic.

## R3 HIGH — Enforce peer diversity in the node or at admission

- **Fixes:** F1, F2
- **Justification:** the launch doc proposes ≤2 of 12 seats per
  hosting-provider family / ASN and ≤4 of 12 per country, but the doc
  "decides nothing" and the caps are enforced only by the offline
  preflight script (claim C46, gap G-S6). A concentrated topology
  partitions exactly like a network partition, and the node will not
  notice.
- **Fix:** move the preflight caps into the admission path — refuse a
  registry admission that would breach the provider/ASN or country
  caps (the governed `admit` operation is the right enforcement
  point), and add a startup warning (or refusal, behind a flag) when
  the loaded topology file breaches the caps. At minimum, publish
  the loaded topology's provider/ASN/country distribution on a
  public read method so concentration is visible before it matters.

## R4 MEDIUM — Signed registry/topology publication with expiry and simultaneous switch

- **Fixes:** F3, F6
- **Justification:** the registry and topology are local files with no
  topology-file distribution protocol (claim C51, gap G-S7); registry
  state propagates through committed blocks, but a stale local copy
  still rejects valid peers or accepts a rotated-out key, and registry
  ratification needs `ceil(4n/5)` under the launch proposal (gap G-S10
  — conditional on adoption, not a measured property of the pinned
  implementation), so a compromised key can linger in the registry.
  XRPL's Validator Lists (XLS-0045) are the published baseline: signed,
  sequenced, expiring publications with a future effective date so the
  network switches UNLs simultaneously (research report §5.3).
- **Fix:** publish the registry as a signed, sequenced document with
  an expiry and a future effective date; nodes fetch it from the fixed
  trusted URL, verify the publisher signature, and switch at the
  effective date. Refuse to vote with an expired registry. This turns
  distribution from an operator process into a protocol property.

## R5 MEDIUM — Sign the hello, or bind it to the envelope auth

- **Fixes:** F4
- **Justification:** the `TransportHello` carries no signature field
  (claim C09); hello validation checks topology_id, node id, and chain
  domain (claim C10) but the hello is an unauthenticated identity
  claim that leaks topology_id, height, and state root to any TCP peer
  before any signature is checked (gap G-S4).
- **Fix:** sign the hello with the validator key (the envelope auth
  machinery already exists — reuse `transport_auth_message` over the
  hello fields), or drop the standalone hello exchange and fold the
  hello fields into the first authenticated envelope. A hello alone
  grants nothing today, so this is defence-in-depth, not a live hole.

## R6 MEDIUM — Peer scoring, keepalive, and idempotent redial

- **Fixes:** F1, F3, F8
- **Justification:** no peer scoring, banning, or eclipse handling
  (0 hits, claim C24); no TCP keepalive on the P2P channel (0 hits,
  claim C26); no silent redial for non-idempotent votes — explicitly
  refused in code (claim C27). A dead peer is visible only indirectly
  via consensus symptoms (gap G-S12). Gossipsub's peer-scoring design
  (P1–P7, research report §5.1) is the published baseline for what
  scoring looks like; PFTL needs only the permissioned subset.
- **Fix:** add a minimal peer-health record (last successful contact,
  consecutive failures, votes received per height) and a keepalive on
  the P2P channel; evict or deprioritise peers past a failure
  threshold, and redial idempotent messages (health, batch-ack) while
  keeping the explicit no-redial rule for non-idempotent vote
  requests. Surface peer health on a public read method so operators
  see a dead peer at the transport layer instead of from consensus
  symptoms.

## R7 MEDIUM — Require mTLS on FastPay RPC v2 by default

- **Fixes:** F7
- **Justification:** TLS 1.3 server cert is required but the client CA
  is optional (claim C32); without it, any TLS client can reach the
  FastPay dispatch and only the signed order / quorum acks stand
  between the caller and the owned-lane methods (gap G-S9).
- **Fix:** make `tls_client_ca_path` mandatory by default (an explicit
  `--allow-no-client-auth` flag for devnets, logged loudly at startup)
  and issue per-client certificates to the known FastPay callers.
  The application-layer signatures stay as the authorisation — mTLS
  adds caller identity at the transport layer.

## R8 LOW — Generate the RPC inventory from the pinned revision in CI

- **Fixes:** F4
- **Justification:** the inventory doc + JSON were generated 2026-12-01
  from git revision e4be40e8 (dirty tree), not from this pin (claims
  C33, C36). A method added, removed, or re-postured between e4be40e8
  and 719b949a would not appear in the inventory — an unlisted
  remotely-enabled method would be invisible (gap G-S11).
- **Fix:** run the inventory generator in CI against the pinned
  commit on every merge to main, fail the run if the committed
  inventory differs from the freshly generated one, and record the
  generation revision in the JSON (it already does — keep it). The
  pack's harness already tallies the committed JSON and cross-checks
  the SDK constants against the pin; CI generation closes the loop.
