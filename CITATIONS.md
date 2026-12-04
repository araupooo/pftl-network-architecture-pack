# Citations

Every measured or specification-derived claim in this pack traces
to one of the sources below. All sources were read or verified live
on 2026-12-04 (WIB), or located in the pinned source checkout by the
harness. Labels in `reports/claim-index.md`: SECONDARY (figure from
the source, not re-measured), COMPUTED-FROM-PUBLISHED (arithmetic
on located formulas and constants), MEASURED (located and counted
by this pack's harness in the pinned source), UNTESTABLE (could not
be verified from the pinned source).

## Pinned source

1. postfiatl1v2, commit `719b949adf682bc5675045b649af1031f095ab7f`
   ("chore(lane-export): record pft-lane-export SP1 guest identity at
   e1bdf889e (#499)") —
   https://github.com/postfiatorg/postfiatl1v2
   — The pinned source for every MEASURED claim. The harness
   verifies the pin on every run by reading `.git/HEAD` as plain
   text (see `audit/run_audit.py` `read_head_sha`); it never runs
   git. Claims C01–C07, C09–C28, C30–C32, C34, C37–C45 (pipeline
   results).

## The chain's own generated inventory (COMPUTED-FROM-PUBLISHED)

2. `docs/runbooks/rpc-method-inventory.md` + `rpc-method-inventory.json`
   in the pinned tree — generated 2026-12-01 from git revision
   `e4be40e8cf03cd33dea9b61954d1c7ae6af8c369` (dirty tree), NOT from
   this pin. The harness tallies the committed JSON's 177 entries and
   posture counts and cross-checks the SDK constant count against the
   pinned tree (111 `METHOD_` constants in `crates/rpc_sdk/src`).
   Claims C33, C35, C36.

## Published baselines (SECONDARY)

3. libp2p gossipsub peer scoring —
   https://deepwiki.com/libp2p/go-libp2p-pubsub/4-peer-scoring-system,
   https://www.spark.money/glossary/gossipsub
   — GossipSub v1.1 scores every connected peer locally (P1
   time-in-mesh, P2 first-message deliveries, P3 mesh-delivery deficit,
   P3b sticky mesh-failure, P4 invalid messages, P5 application-specific,
   P6 IP colocation, P7 behaviour penalty); mesh degree defaults D=6,
   D_low=4, D_high=12. Baseline for G-S3, R6.
4. CometBFT / Tendermint peer exchange (PEX) and sentry architecture —
   https://docs.cosmos.network/cometbft/v0.38/spec/p2p/legacy-docs/Peer-Discovery,
   https://pkg.go.dev/github.com/KYVENetwork/cometbft/v100/p2p/pex
   — Seed nodes, persistent address book, PEX reactor (addresses only
   on solicited request), inbound 40 / outbound 10 defaults,
   `persistent_peers` always re-dialled, sentry nodes hiding the
   validator. Baseline for G-S1, R6.
5. XRPL peer protocol and Unique Node List (UNL) / Validator Lists
   (XLS-0045) —
   https://xls.xrpl.org/xls/XLS-0045-prepublish-validator-lists.html,
   https://xrpl.org/docs/infrastructure/configuration/server-modes/run-xrpld-as-a-validator
   — Custom binary protocol over TCP (peer port 51235); bootstrap from
   hardcoded validator addresses, `GET_PEERS` (max 50 per reply), DNS;
   UNL trust separate from transport; Validator Lists are signed,
   sequenced, expiring publications with a future effective date.
   Baseline for G-S7, R4.
