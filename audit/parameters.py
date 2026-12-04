"""Expected values and source inventory for the PFTL
network-architecture and agent-integration harness.

Every value in EXPECTED was established from the pinned source
(postfiatl1v2 @ 719b949a) during the research phase (see
reports/research-report.md) and is CHECKED against the source by
audit/run_audit.py — the harness counts and locates the actual
values in the code and compares them with this table, so a drifted
source fails the audit instead of silently agreeing with stale
expectations.

Usage: imported by audit/run_audit.py and audit/selftest.py.
Stdlib only. No network access.
"""

from __future__ import annotations

REPO = "postfiatorg/postfiatl1v2"
REPO_URL = "https://github.com/postfiatorg/postfiatl1v2"
PIN = "719b949adf682bc5675045b649af1031f095ab7f"
PIN_SHORT = "719b949a"
PIN_SUBJECT = ("chore(lane-export): record pft-lane-export SP1 guest "
               "identity at e1bdf889e (#499)")
PIN_PARENT = "e1bdf889ee4fca04b5008b5d180a9f40c409411d"
PIN_PARENT_SHORT = "e1bdf889"

# Provenance of the pin facts above (established 4 Dec 2026 by the
# operator: fresh clone, HEAD == PIN, subject match). The harness
# verifies the pin on every run by reading .git/HEAD as plain text
# (see audit/run_audit.py read_head_sha); it never runs git.
# The 719b949a vs e1bdf889 exact diff was NOT independently verified
# (git commands inside the checkout are out of scope); the pack pins
# 719b949a and records that limitation in
# reports/research-report.md section 0 (it is not one of the
# numbered UNTESTABLE claims). The absence of peer-discovery /
# scoring / API-key symbols in the transport trees IS a measured
# grep result (claims C04-C07).

# The RPC inventory doc + JSON were generated 2026-12-01 from git
# revision e4be40e8cf03cd33dea9b61954d1c7ae6af8c369 (dirty tree),
# NOT from this pin. The harness tallies the committed JSON's
# entries (a MEASURED tally of the committed document) and
# cross-checks the SDK constant count against the pinned tree
# (111 METHOD_ constants in crates/rpc_sdk/src); the semantic
# claim "the pin exposes 177 methods" is SECONDARY
# (COMPUTED-FROM-PUBLISHED), never MEASURED against the pin.
INVENTORY_GENERATED_UTC = "2026-12-01T10:04:43Z"
INVENTORY_GIT_REVISION = "e4be40e8cf03cd33dea9b61954d1c7ae6af8c369"
INVENTORY_GIT_DIRTY = True
INVENTORY_SCHEMA = "postfiat-rpc-method-inventory-v2"

# Explicit source-file inventory (relative to the pinned checkout).
# The pin check requires these files; a missing file fails its
# check. Additional files are read for the scoped tree searches
# (grep_tree over the NO_*_SCOPE lists below).
SOURCE_FILES = [
    "crates/network/src/lib.rs",
    "crates/ordering_fast/src/lib.rs",
    "crates/ordering_fast/src/consensus_v2.rs",
    "crates/node/src/lib.rs",
    "crates/node/src/transport_protocol.rs",
    "crates/node/src/transport_runtime.rs",
    "crates/node/src/transport_cli.rs",
    "crates/node/src/validator_loop.rs",
    "crates/node/src/rpc_cli.rs",
    "crates/node/src/rpc_dispatch.rs",
    "crates/node/src/rpc_serve_runtime.rs",
    "crates/node/src/rpc_read_cache.rs",
    "crates/node/src/fastpay_rpc_v2.rs",
    "crates/node/src/finality_view_recovery.rs",
    "crates/node/src/validator_signer_guard.rs",
    "crates/node/src/validator_top.rs",
    "crates/node/src/fastswap_service.rs",
    "crates/node/src/storage_commit.rs",
    "crates/node/src/consensus_artifacts.rs",
    "crates/node/src/governance.rs",
    "crates/node/src/main_parts/runtime_helpers.rs",
    "crates/node/src/main_parts/cli_dispatch_parts/group_03.rs",
    "crates/node/src/lifecycle_queries.rs",
    "crates/node/src/governance_agent.rs",
    "crates/node/src/validator_signer.rs",
    "crates/node/src/main_parts/cli_dispatch.rs",
    "crates/node/src/main_parts/tests/rpc_serve_request_tests.rs",
    "crates/consensus_cobalt/src/core_types.rs",
    "crates/consensus_cobalt/src/validator_admission_policy.rs",
    "crates/rpc_sdk/src/protocol_requests.rs",
    "crates/node/Cargo.toml",
    "docs/runbooks/rpc-method-inventory.md",
    "docs/runbooks/rpc-method-inventory.json",
    "docs/validators/overview.md",
    "docs/rpc/overview.md",
    "docs/rpc/methods.md",
    "docs/architecture/launch-topology-thresholds.md",
    "docs/specs/validator-rpc-profiles-v1.md",
    "docs/release-process.md",
    "programs/pft-lane-export/releases.json",
    "python/postfiat_rpc/placement_preflight.py",
    "tools/tasknode-validator-binding/CONTRACT-l1-validators.md",
    "tools/postfiat-signer/README.md",
    "wallet-proxy/package.json",
    "wallet-proxy/server.js",
    "ops/validator-rpc/README.md",
]

# Scopes for the absence greps (grep_tree accepts files and dirs).
NO_DISCOVERY_SCOPE = [
    "crates/network/src",
    "crates/node/src/transport_cli.rs",
    "crates/node/src/transport_protocol.rs",
    "crates/node/src/transport_runtime.rs",
    "crates/node/src/validator_loop.rs",
]
NO_SCORING_SCOPE = [
    "crates/network/src",
    "crates/node/src/transport_cli.rs",
    "crates/node/src/transport_protocol.rs",
    "crates/node/src/transport_runtime.rs",
]
NO_APIKEY_SCOPE = [
    "crates/node/src/rpc_cli.rs",
    "crates/node/src/rpc_dispatch.rs",
    "crates/node/src/rpc_serve_runtime.rs",
    "crates/node/src/transport_cli.rs",
    "crates/node/src/transport_protocol.rs",
    "crates/node/src/transport_runtime.rs",
]
NO_KEEPALIVE_SCOPE = [
    "crates/network/src",
    "crates/node/src/transport_cli.rs",
    "crates/node/src/transport_protocol.rs",
    "crates/node/src/transport_runtime.rs",
]

EXPECTED = {
    # Network topology (crates/network/src/lib.rs).
    "base_port": 26_650,
    "topology_fields": ["topology_id", "chain_id", "genesis_hash",
                        "protocol_version", "peers"],
    "peer_fields": ["node_id", "host", "p2p_port", "rpc_port",
                    "p2p_address"],
    "json_cap_bytes": 8 * 1024 * 1024,
    "frame_cap_bytes": 4 * 1024 * 1024,
    # Transport topics (crates/node/src/transport_cli.rs).
    "topic_constants": 8,
    "topics": ["transparent_batch", "block_vote_request",
               "block_proposal_request", "block_proposal_response",
               "validator_health_request", "validator_health_response",
               "late_vote_relay", "block_clock_fields_request"],
    # Transport CLI subcommands (cli_dispatch.rs): 18 distinct
    # "transport-*" command strings in the file (the research
    # report's §3 list names 15 of them; the other 3 are
    # transport-certified-send-outbox-* commands).
    "transport_subcommand_strings": 18,
    "transport_subcommands_report": [
        "transport-listen", "transport-dial",
        "transport-batch-listen", "transport-batch-serve",
        "transport-batch-send", "transport-block-vote-listen",
        "transport-validator-serve", "transport-block-vote-request",
        "transport-certified-batch-round",
        "transport-peer-certified-batch-round",
        "transport-peer-certified-mempool-round",
        "transport-certified-batch-loop",
        "transport-peer-certified-batch-loop",
        "transport-peer-certified-private-egress-loop",
        "transport-validator-node"],
    # Consensus (ordering_fast + validator_loop).
    # quorum = (2n/3) + 1; for n = 6 observed validators, quorum = 5.
    "quorum_n6": 5,
    "validators_observed": 6,
    "view_timeout_ms": 30_000,
    "max_view_timeout_ms": 300_000,
    "heartbeat_interval_ms": 300_000,
    "loop_stale_after_ms": 60_000,
    "serve_connections_per_pass": 100_000,
    # FastPay RPC v2 (crates/node/src/fastpay_rpc_v2.rs).
    "fastpay_methods": {"METHOD_OWNED_SIGN_V3": 1,
                        "METHOD_OWNED_APPLY_V3_FAST": 2,
                        "METHOD_OWNED_APPLY_V3_FULL": 3},
    "fastpay_max_connections": 128,
    "fastpay_idle_timeout_secs": 300,
    "fastpay_rate_limit_per_sec": 200.0,
    "fastpay_rate_burst": 400.0,
    # RPC inventory (docs/runbooks/rpc-method-inventory.json) —
    # tallies of the COMMITTED document (generated 2026-12-01 from
    # e4be40e8, dirty tree). See the header note: SECONDARY for the
    # pin, MEASURED as a tally of the committed doc.
    "inventory_counts": {
        "total_methods": 177,
        "read_only_public": 93,
        "authorized_protocol_mutation_public": 12,
        "controlled_write_gated": 17,
        "privacy_alpha_gated": 4,
        "private_action_gated": 2,
        "owned_lane_gated": 9,
        "operator_or_local_only": 40,
        "sdk_only_or_unknown": 0,
    },
    # SDK method-name constants counted from the pinned tree.
    "sdk_method_consts_total": 111,
    "sdk_method_consts_protocol_requests": 108,
    "inventory_sdk_constant_true": 111,
    "inventory_node_dispatch_true": 137,
    "inventory_remote_enabled": 114,
    # The two vote RPCs (the correction — see
    # reports/research-report.md section 4.4 and the claim index).
    "fastswap_vote": {
        "posture": "authorized_protocol_mutation_public",
        "remote_enabled_by_default": True,
        "requires_finality_submit_switch": False,
        "node_dispatch": False,
        "notes": ("unsigned request for an already-prepared swap; "
                  "active validator persists and signs its recovery "
                  "vote"),
    },
    "timeout_vote": {
        "posture": "controlled_write_gated",
        "remote_enabled_by_default": False,
        "requires_finality_submit_switch": True,
        "node_dispatch": False,
        "notes": "",
    },
    # Task Node validator binding contract.
    "binding_context": "postfiat-l1-v2/tasknode-validator-binding/v1",
    "binding_pubkey_bytes": 1952,
    "binding_signature_bytes": 3309,
    "binding_freshness_old_secs": 3600,
    "binding_freshness_future_secs": 60,
    "binding_registry_max_bytes": 1_048_576,
    # Placement preflight caps (docs/architecture/launch-topology-
    # thresholds.md §2.1-2.2; proposal, enforced offline only).
    "placement_provider_cap": 2,
    "placement_country_cap": 4,
    "placement_seats": 12,
    # tools/ entries (directory listing count).
    "tools_entries": 20,
    # Constrained signer (tools/postfiat-signer/README.md).
    "signer_idempotency_records": 4096,
    # Replica lag flag default example (docs/specs/validator-rpc-
    # profiles-v1.md:447).
    "replica_lag_example": 5,
}
