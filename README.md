# PFTL Network-Architecture and Agent-Integration Evidence Pack

Evidence, from static inspection of the pinned source, that the PFTL
validator network is a static, closed, registry-driven clique — plain
TCP with per-envelope ML-DSA-65 authentication, no peer discovery, no
peer scoring, and no TLS on validator P2P — and that its agent surfaces
are per-method authorised, not per-caller. Method: a stdlib-only Python
harness that locates and counts every cited value in the pinned
checkout. The chain code itself was never run; absence results are
measured greps over the transport trees, not deployed-behavior claims.

Pinned source: postfiatl1v2 @ `719b949a` ("chore(lane-export): record
pft-lane-export SP1 guest identity at e1bdf889e (#499)").

All 132 harness checks PASSED (0 failed, 0 skipped); all 34 audit
self-tests PASSED; all 8 mutation tests DETECTED.

## Headline findings

- The network is a static closed validator clique: every peer is named
  in a topology JSON file and a validator-registry JSON file. No DHT,
  no Kademlia, no libp2p, no gossipsub, no QUIC, no PEX — 0 discovery
  hits, 0 scoring hits, 0 API-key hits, 0 keepalive hits in the
  transport trees.
- Validator P2P is plain TCP, one JSON object per line. The codebase
  calls it "plaintext unauthenticated traffic"; no TLS library is
  referenced in the transport files. Protection is application-layer:
  topology/registry membership, per-envelope ML-DSA-65 signatures over
  a domain-bound auth message, payload-hash binding, 96-char health
  nonces. FastPay RPC v2 is the TLS 1.3 exception (3 methods, mTLS
  optional).
- BFT quorum is (2n/3)+1 — quorum 5 of 6 observed validators. View
  timeout 30 s, doubling per view to a 300 s cap; heartbeat block
  after 300 s idle.
- 177 methods in the inventory (93 read-only public, 12 public
  protocol mutations, 17 controlled-write gated, 9 owned-lane, 4
  privacy-alpha, 2 private-action, 40 operator/local-only, 0
  unclassified) — tallied from the committed inventory JSON (generated
  2026-12-01 from e4be40e8, dirty tree); 111 METHOD_ constants in
  `crates/rpc_sdk/src` cross-check the pin.
- The two vote RPCs differ in exposure, not in request signing — the
  pack's correction of its own first research pass: both requests are
  unsigned (`RpcRequest::empty`) and both resulting votes are durably
  signed by the validator, but `fastswap_new_round_vote` is remotely
  enabled by default while `consensus_v2_timeout_vote` is
  controlled-write-gated, NOT remotely enabled, and requires the
  operator's finality-submit switch. That is R1 (HIGH): authenticate
  the fastswap new-round vote.
- Placement caps (≤2 of 12 per provider, ≤4 of 12 per country) are
  proposed in docs and enforced only by the offline preflight script,
  not by the node. The registry and topology are local files; topology-file
  distribution is an operator process, not code, while registry state
  propagates through committed blocks.

## Contents

- `reports/research-report.md` — the research-first report, with the
  vote-RPC correction recorded (§2.3, §4.4) and every drifted line
  number corrected. (52 claims, 12 gaps, 8 failure modes, 8
  severity-ranked remediations.)
- `reports/claim-index.md` — 52 claims (C01–C52), 3 UNTESTABLE claims
  (C48, C51, C52).
- `reports/inventory.md` — the pack inventory.
- `reports/failure-modes.md` — 8 failure modes (F1–F8).
- `reports/gap-analysis.md` — 12 gaps.
- `reports/remediation-guide.md` — 8 severity-ranked remediations
  (R1–R8), R1 cited as a commit-anchored permalink.
- `audit/` — the stdlib-only harness (`run_audit.py`,
  `parameters.py`, `selftest.py`).
- `outputs/` — the deterministic outputs (`results.json`,
  `inventory.txt`, `provenance.json`, `selftest.log`, `audit.log`).
- `scripts/` — the pipeline (`run_all.sh`, `clean_reproduce.sh`,
  `make_manifests.sh`, `verify_digests.sh`, `check_claims.py`,
  `check_narrative.py`, `sync_narrative.py`, `mutation_tests.py`).

## Reproduce

```sh
bash scripts/run_all.sh          # full pipeline (needs the pinned checkout)
bash scripts/clean_reproduce.sh  # fresh-temp-copy proof (REPRODUCIBLE)
sh scripts/verify_digests.sh     # verify the three SHA-256 manifests
```

The harness reads the pinned checkout as text only (never runs git,
never builds or imports chain code). Resolve it via `NETARCH_SOURCE_DIR`,
`.source/postfiatl1v2`, or `/tmp/pftl1v2` at pin `719b949a`. If `/tmp`
is full, set `NETARCH_TMPDIR` to a scratch directory with room before
running `clean_reproduce.sh` (the mutation fixture is ~30 MB).
