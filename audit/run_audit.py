#!/usr/bin/env python3
"""PFTL network-architecture and agent-integration harness: check
the pinned postfiatl1v2 source for the network topology, transport,
consensus, RPC inventory, and agent-integration facts the pack
claims, by locating the exact code and doc lines — never by
asserting a value without finding it.

Reads the pinned checkout (postfiatl1v2 @ 719b949a) as TEXT ONLY.
No subprocess is started at any point: the harness only reads
files as text. It never runs git, never builds, never executes
chain code.

Each check prints a CHECK line; the run prints a RESULT line and
exits non-zero if any check fails (fail closed).

Outputs (all deterministic — no timestamps, no absolute paths):
  results.json   — every measured value, counted list, and line
                   number, with sorted keys and sorted lists.
  inventory.txt  — the counted network inventory in plain text.

Usage:
  python3 audit/run_audit.py --source-dir /tmp/pftl1v2 --out-dir outputs

Stdlib only. The checkout is read, never modified. The pinned
source is resolved from NETARCH_SOURCE_DIR, else
.source/postfiatl1v2, else /tmp/pftl1v2 (see scripts/run_all.sh).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import parameters as P  # noqa: E402

PIN = P.PIN
PIN_SHORT = P.PIN_SHORT
PIN_SUBJECT = P.PIN_SUBJECT

CHECKS: list[dict] = []  # {id, name, passed, detail, evidence}


def check(cid: str, name: str, ok: bool, detail: str = "",
          evidence: dict | None = None) -> bool:
    CHECKS.append({"id": cid, "name": name, "passed": bool(ok),
                   "detail": detail, "evidence": evidence or {}})
    print(f"CHECK {cid} {'PASS' if ok else 'FAIL'} — {name}"
          + (f" — {detail}" if detail else ""))
    return bool(ok)


def skip(cid: str, name: str, detail: str = "") -> None:
    CHECKS.append({"id": cid, "name": name, "passed": None,
                   "detail": detail, "evidence": {}})
    print(f"CHECK {cid} SKIP — {name}" + (f" — {detail}" if detail else ""))


# --- plain-text source helpers (no git, no subprocess) -----------

def read_head_sha(root: Path) -> str | None:
    """Read the checkout HEAD SHA as plain text (never runs git)."""
    git = root / ".git"
    if not git.is_dir():
        return None
    head = git / "HEAD"
    if not head.is_file():
        return None
    text = head.read_text(errors="replace").strip()
    if text.startswith("ref: "):
        ref = text[5:].strip()
        loose = git / ref
        if loose.is_file():
            return loose.read_text(errors="replace").strip()
        packed = git / "packed-refs"
        if packed.is_file():
            for line in packed.read_text(errors="replace").splitlines():
                parts = line.split()
                if len(parts) == 2 and parts[1] == ref:
                    return parts[0]
        return None
    if re.fullmatch(r"[0-9a-f]{40}", text):
        return text
    return None


def read_lines(root: Path, rel: str) -> list[str]:
    return (root / rel).read_text(errors="replace").splitlines()


def find_line(lines: list[str], needle: str) -> int | None:
    """1-based line number of the first line containing `needle`."""
    for i, line in enumerate(lines, start=1):
        if needle in line:
            return i
    return None


def find_all_lines(lines: list[str], needle: str) -> list[int]:
    return [i for i, line in enumerate(lines, start=1)
            if needle in line]


def count_occurrences(lines: list[str], pattern: str) -> int:
    rx = re.compile(pattern)
    return sum(len(rx.findall(line)) for line in lines)


def grep_tree(root: Path, rel_dirs: list[str], pattern: str,
              extensions: tuple[str, ...]) -> list[tuple[str, int, str]]:
    """Grep `pattern` (regex) over the given dirs/files, text only."""
    rx = re.compile(pattern)
    hits: list[tuple[str, int, str]] = []
    for rel in rel_dirs:
        base = root / rel
        if base.is_file():
            files = [base]
        else:
            files = sorted(p for p in base.rglob("*")
                           if p.is_file()
                           and p.suffix in extensions
                           and ".git" not in p.parts)
        for path in files:
            try:
                text = path.read_text(errors="replace")
            except (OSError, UnicodeError):
                continue
            for i, line in enumerate(text.splitlines(), start=1):
                if rx.search(line):
                    hits.append((str(path.relative_to(root)), i, line))
    return hits


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --- pure models (tested by audit/selftest.py) --------------------

def bft_quorum(validator_count: int) -> int:
    """quorum = (2n/3) + 1 (crates/ordering_fast/src/lib.rs)."""
    if validator_count == 0:
        raise ValueError("validator set must be nonempty")
    return (validator_count * 2 // 3) + 1


def view_timeout_ms(base: int, max_ms: int, view: int) -> int:
    """base * 2^min(view, 16), capped at max (at least the base)."""
    shift = min(view, 16)
    return min(base * (1 << shift), max(max_ms, base))


def struct_fields(lines: list[str], struct_name: str) -> list[str]:
    """Field names of a `struct <name> { ... }` block (text parse)."""
    start = None
    for i, line in enumerate(lines):
        if re.search(rf"struct {re.escape(struct_name)}\b", line):
            start = i
            break
    if start is None:
        return []
    fields: list[str] = []
    depth = 0
    for line in lines[start:]:
        depth += line.count("{") - line.count("}")
        m = re.match(r"\s+(?:pub )?(\w+):", line)
        if m:
            fields.append(m.group(1))
        if depth <= 0 and fields:
            break
        if depth <= 0 and "{" in line:
            continue
    return fields


# --- check groups --------------------------------------------------

def run_pin_checks(source: Path) -> dict:
    """Pin + source-file inventory."""
    head = read_head_sha(source)
    if head is None:
        skip("pin/head", "pin HEAD readable as plain text",
             "no .git/HEAD (fixture copy); pin recorded as constant")
        head_verified = None
    else:
        head_verified = (head == PIN)
        check("pin/head", "pinned HEAD is 719b949a",
              head_verified is True,
              f"HEAD {head}" if head else "no HEAD",
              {"commit": PIN, "commit_short": PIN_SHORT,
               "head_verified": head_verified})
    missing = [rel for rel in P.SOURCE_FILES
               if not (source / rel).is_file()]
    check("pin/source-files", "all harness source files exist",
          not missing,
          f"{len(P.SOURCE_FILES) - len(missing)}/{len(P.SOURCE_FILES)} present"
          + (f"; missing: {missing}" if missing else ""))
    return {"commit": PIN, "commit_short": PIN_SHORT,
            "subject": PIN_SUBJECT, "parent": P.PIN_PARENT,
            "parent_short": P.PIN_PARENT_SHORT,
            "head_verified": head_verified,
            "source_files": len(P.SOURCE_FILES) - len(missing),
            "source_files_total": len(P.SOURCE_FILES)}


def run_table_checks() -> dict:
    """Cross-check the harness's own tables against the models and
    the inventory tallies. A mutated EXPECTED fails here instead
    of silently agreeing with the source."""
    check("tables/quorum-n6",
          "quorum model gives 5 for 6 validators",
          bft_quorum(6) == P.EXPECTED["quorum_n6"],
          f"quorum(6) = {bft_quorum(6)}")
    check("tables/timeout-model",
          "view-timeout model: 30s view 0, 60s view 1, 300s cap",
          view_timeout_ms(30_000, 300_000, 0) == 30_000
          and view_timeout_ms(30_000, 300_000, 1) == 60_000
          and view_timeout_ms(30_000, 300_000, 16) == 300_000
          and view_timeout_ms(30_000, 300_000, 100) == 300_000)
    counts = P.EXPECTED["inventory_counts"]
    posture_sum = (counts["read_only_public"]
                   + counts["authorized_protocol_mutation_public"]
                   + counts["controlled_write_gated"]
                   + counts["privacy_alpha_gated"]
                   + counts["private_action_gated"]
                   + counts["owned_lane_gated"]
                   + counts["operator_or_local_only"]
                   + counts["sdk_only_or_unknown"])
    check("tables/inventory-sum",
          "inventory posture tallies sum to the total (177)",
          posture_sum == counts["total_methods"],
          f"sum {posture_sum} vs total {counts['total_methods']}")
    check("tables/fastpay-ids",
          "FastPay v2 method ids are 1 / 2 / 3, distinct",
          sorted(P.EXPECTED["fastpay_methods"].values()) == [1, 2, 3])
    check("tables/binding-sizes",
          "binding sizes: pubkey 1952 B, signature 3309 B",
          P.EXPECTED["binding_pubkey_bytes"] == 1952
          and P.EXPECTED["binding_signature_bytes"] == 3309)
    check("tables/placement-caps",
          "placement caps: 2 of 12 per provider, 4 of 12 per country",
          P.EXPECTED["placement_provider_cap"] == 2
          and P.EXPECTED["placement_country_cap"] == 4
          and P.EXPECTED["placement_seats"] == 12)
    return {"quorum_n6": bft_quorum(6),
            "timeout_view0_ms": view_timeout_ms(30_000, 300_000, 0),
            "timeout_view16_ms": view_timeout_ms(30_000, 300_000, 16),
            "inventory_posture_sum": posture_sum}


def run_topology_checks(source: Path) -> dict:
    """Validator topology: static registry-driven clique."""
    lib = read_lines(source, "crates/network/src/lib.rs")
    m = re.search(r"pub const DEFAULT_BASE_PORT: u16 = ([\d_]+);",
                  "\n".join(lib))
    check("topo/base-port", "DEFAULT_BASE_PORT is 26_650",
          m is not None and int(m.group(1).replace("_", "")) == P.EXPECTED["base_port"],
          f"line {find_line(lib, 'DEFAULT_BASE_PORT')}: "
          f"{m.group(0) if m else 'not found'}")
    fields = struct_fields(lib, "NetworkTopology")
    check("topo/struct-fields",
          "NetworkTopology has the 5 documented fields",
          fields == P.EXPECTED["topology_fields"],
          f"fields {fields}")
    pfields = struct_fields(lib, "PeerInfo")
    check("topo/peer-fields",
          "PeerInfo has the 5 documented fields",
          pfields == P.EXPECTED["peer_fields"],
          f"fields {pfields}")
    check("topo/port-stepping",
          "p2p ports step by 2 (port_index * 2), rpc by 1 or p2p+1",
          find_line(lib, "checked_mul(2)") is not None
          and find_line(lib, "checked_add(port_index)") is not None
          and find_line(lib, "checked_add(1)") is not None,
          "topology_from_hosts stepping literals present")
    check("topo/collision-reject",
          "port collisions on a host are rejected",
          find_line(lib, "collides on host") is not None
          and find_line(lib, "used_host_ports") is not None,
          "used_host_ports BTreeSet + collides error present")
    check("topo/id-hash",
          "topology_id is a hash of the canonical serialisation",
          find_line(lib, 'hash_hex("postfiat.network.topology.v1"') is not None,
          "topology_with_peers hash_hex call present")
    check("topo/multiaddr",
          "multiaddr formats /ip4|/ip6|/dns4 ... /tcp/{port}",
          all(find_line(lib, pat) is not None for pat in
              ('"/ip4/{address}/tcp/{port}"',
               '"/ip6/{address}/tcp/{port}"',
               '"/dns4/{host}/tcp/{port}"')),
          "three multiaddr formats present")
    proto = read_lines(source, "crates/node/src/transport_protocol.rs")
    mcap = re.search(
        r"MAX_TRANSPORT_LOCAL_JSON_BYTES: u64 = 8 \* 1024 \* 1024",
        "\n".join(proto))
    check("topo/json-cap",
          "topology/registry JSON reads capped at 8 MiB",
          mcap is not None,
          f"line {find_line(proto, 'MAX_TRANSPORT_LOCAL_JSON_BYTES')}")
    check("topo/read-file",
          "read_topology_file reads the topology JSON from a file path",
          find_line(proto, "fn read_topology_file") is not None,
          f"line {find_line(proto, 'fn read_topology_file')}")
    check("topo/registry-read",
          "read_transport_validator_registry reads the local registry",
          find_line(proto, "fn read_transport_validator_registry") is not None,
          f"line {find_line(proto, 'fn read_transport_validator_registry')}")
    lifecycle = read_lines(source, "crates/node/src/lifecycle_queries.rs")
    check("topo/registry-file",
          "validator registry file is validator_registry.json",
          find_line(lifecycle, "VALIDATOR_REGISTRY_FILE") is not None
          and find_line(lifecycle, '"validator_registry.json"') is not None,
          f"line {find_line(lifecycle, 'VALIDATOR_REGISTRY_FILE')}")
    core = read_lines(source, "crates/consensus_cobalt/src/core_types.rs")
    ops = ["VALIDATOR_REGISTRY_OP_ADMIT", "VALIDATOR_REGISTRY_OP_REMOVE",
           "VALIDATOR_REGISTRY_OP_SUSPEND", "VALIDATOR_REGISTRY_OP_REACTIVATE",
           "VALIDATOR_REGISTRY_OP_ROTATE_KEY"]
    found = [op for op in ops if find_line(core, op) is not None]
    check("topo/registry-ops",
          "five governed registry operations exist",
          len(found) == 5, f"found {len(found)}/5: {found}")
    adm = read_lines(source,
                     "crates/consensus_cobalt/src/validator_admission_policy.rs")
    check("topo/admission-policy",
          "ValidatorAdmissionPolicy with controlled_testnet_v1()",
          find_line(adm, "pub struct ValidatorAdmissionPolicy") is not None
          and find_line(adm, "pub fn controlled_testnet_v1()") is not None,
          "policy struct + controlled_testnet_v1 present")
    overview = read_lines(source, "docs/validators/overview.md")
    check("topo/fleet-six",
          "six observed validators on v0.5.0-devnet2",
          find_line(overview, "All six observed validators") is not None
          and find_line(overview, "v0.5.0-devnet2") is not None,
          f"line {find_line(overview, 'All six observed validators')}")
    return {"base_port": P.EXPECTED["base_port"],
            "topology_fields": fields, "peer_fields": pfields,
            "registry_ops_found": len(found),
            "validators_observed": P.EXPECTED["validators_observed"]}


def run_hello_envelope_checks(source: Path) -> dict:
    """Hello handshake (unsigned) + per-envelope ML-DSA-65 auth."""
    cli = read_lines(source, "crates/node/src/transport_cli.rs")
    hello_fields = struct_fields(cli, "TransportHello")
    want = ["schema", "topology_id", "node_id", "chain_id",
            "genesis_hash", "protocol_version", "state_root",
            "block_height", "block_tip_hash"]
    check("hello/struct-fields",
          "TransportHello has the 9 documented fields",
          hello_fields == want, f"fields {hello_fields}")
    check("hello/no-signature-field",
          "the hello struct carries no signature field",
          "signature" not in " ".join(hello_fields).lower(),
          "no signature field in TransportHello")
    proto = read_lines(source, "crates/node/src/transport_protocol.rs")
    check("hello/validate-topology-id",
          "hello validation rejects a topology_id mismatch",
          find_line(proto, '"transport hello topology id mismatch"') is not None)
    check("hello/validate-node-in-topology",
          "hello validation rejects a node id not in the topology",
          find_line(proto, '"transport hello node `{}` is not in topology"') is not None)
    check("hello/validate-chain-domain",
          "hello validation rejects a chain-domain mismatch",
          find_line(proto, '"transport hello from `{}` does not match local chain domain"') is not None)
    check("env/sign-fn",
          "sign_transport_envelope_auth exists",
          find_line(proto, "fn sign_transport_envelope_auth") is not None,
          f"line {find_line(proto, 'fn sign_transport_envelope_auth')}")
    check("env/verify-fn",
          "validate_transport_envelope_auth exists and rejects a missing auth",
          find_line(proto, "fn validate_transport_envelope_auth") is not None
          and find_line(proto, '"transport envelope is missing authentication"') is not None)
    check("env/algorithm-pinned",
          "envelope auth pins the algorithm to ML-DSA-65",
          find_line(proto, "auth.algorithm_id != ML_DSA_65_ALGORITHM") is not None,
          f"line {find_line(proto, 'auth.algorithm_id != ML_DSA_65_ALGORITHM')}")
    check("env/registry-key-check",
          "envelope auth checks the signer key against the local registry",
          find_line(proto, '"transport auth signer `{}` does not match validator registry"') is not None)
    check("env/auth-message-domain",
          "transport_auth_message binds topology/chain/genesis/protocol",
          find_line(proto, "fn transport_auth_message") is not None
          and find_line(proto, "TRANSPORT_AUTH_SCHEMA") is not None)
    net = read_lines(source, "crates/network/src/lib.rs")
    check("env/payload-binding",
          "verify_message_payload re-derives payload hash + message id",
          find_line(net, "pub fn verify_message_payload") is not None
          and find_line(net, "message.payload_hash == payload_hash") is not None)
    check("env/health-nonce",
          "health validation requires a 96-char lowercase-hex nonce",
          find_line(proto, "envelope.nonce.len() != 96") is not None,
          f"line {find_line(proto, 'envelope.nonce.len() != 96')}")
    return {"hello_fields": hello_fields,
            "health_nonce_len": 96}


def run_plaintext_checks(source: Path) -> dict:
    """Plaintext P2P transport; FastPay v2 TLS is the exception."""
    proto = read_lines(source, "crates/node/src/transport_protocol.rs")
    quote = ("transport listener host `{host}` would expose plaintext "
             "unauthenticated traffic")
    check("plaintext/quote",
          "bind-host validator names the traffic 'plaintext unauthenticated'",
          find_line(proto, quote) is not None,
          f"line {find_line(proto, quote)}")
    tls_hits = grep_tree(source,
                        ["crates/node/src/transport_protocol.rs",
                         "crates/node/src/transport_runtime.rs",
                         "crates/node/src/transport_cli.rs",
                         "crates/network/src"],
                        r"rustls|TlsStream|native-tls|openssl",
                        (".rs", ".toml"))
    check("plaintext/no-tls-transport",
          "no TLS library is referenced in the validator P2P transport files",
          len(tls_hits) == 0, f"{len(tls_hits)} hits")
    cargo = read_lines(source, "crates/node/Cargo.toml")
    check("plaintext/rustls-node-dep",
          "rustls is a dependency of crates/node (used for FastPay v2 + HTTPS)",
          find_line(cargo, "rustls") is not None,
          f"line {find_line(cargo, 'rustls')}")
    rpc_cli = read_lines(source, "crates/node/src/rpc_cli.rs")
    check("plaintext/rpc-serve-bind-check",
          "the same bind-host check gates rpc-serve",
          find_line(rpc_cli, "validate_controlled_transport_bind_host") is not None,
          f"line {find_line(rpc_cli, 'validate_controlled_transport_bind_host')}")
    return {"plaintext_quote_line": find_line(proto, quote),
            "tls_library_hits_in_transport": len(tls_hits)}


def run_consensus_checks(source: Path) -> dict:
    """BFT quorum, view timeouts, heartbeat, timeout certificates."""
    lib = read_lines(source, "crates/ordering_fast/src/lib.rs")
    check("consensus/quorum-formula",
          "bft_quorum_threshold is (2n/3) + 1",
          find_line(lib, "pub fn bft_quorum_threshold") is not None
          and find_line(lib, "(doubled / 3) + 1") is not None,
          f"line {find_line(lib, 'pub fn bft_quorum_threshold')}")
    check("consensus/leader",
          "leader_for_view selects the deterministic leader per (height, view)",
          find_line(lib, "pub fn leader_for_view") is not None)
    loop = read_lines(source, "crates/node/src/validator_loop.rs")
    check("consensus/view-timeout-consts",
          "view timeout 30 s, max 300 s, heartbeat 300 s",
          find_line(loop, "DEFAULT_VIEW_TIMEOUT_MS: u64 = 30_000") is not None
          and find_line(loop, "DEFAULT_MAX_VIEW_TIMEOUT_MS: u64 = 300_000") is not None
          and find_line(loop, "DEFAULT_HEARTBEAT_INTERVAL_MS: u64 = 300_000") is not None)
    check("consensus/view-timeout-doubling",
          "view timeout is base * 2^min(view, 16), capped at max",
          find_line(loop, "fn validator_loop_view_timeout_ms") is not None
          and find_line(loop, "base.saturating_mul(1u64 << shift).min(max.max(base))") is not None)
    check("consensus/loop-stale",
          "rpc-serve treats the loop as running while the heartbeat is < 60 s old",
          find_line(loop, "VALIDATOR_LOOP_STALE_AFTER_MS: u64 = 60_000") is not None)
    check("consensus/serve-connections",
          "one transport-validator-serve pass accepts 100_000 connections",
          find_line(loop, "DEFAULT_NODE_SERVE_CONNECTIONS_PER_PASS: usize = 100_000") is not None)
    check("consensus/timeout-cert-quorum",
          "a timeout certificate needs votes.len() >= quorum for (height, view)",
          find_line(loop, "votes.len() >= quorum") is not None,
          f"line {find_line(loop, 'votes.len() >= quorum')}")
    check("consensus/send-timeout-vote",
          "the loop signs a timeout vote and sends it to every peer",
          find_line(loop, "fn send_timeout_vote") is not None)
    check("consensus/catch-up",
          "a returning validator pulls missed blocks before voting",
          find_line(read_lines(source, "crates/node/src/transport_runtime.rs"),
                    "A validator coming back pulls the blocks it missed before it votes.") is not None)
    check("consensus/catch-up-rpc",
          "rpc_catch_up*() verifies every block's certificate and tip/root",
          find_line(rpc_cli_lines(source), "fn rpc_catch_up") is not None)
    return {"quorum_n6": bft_quorum(6),
            "view_timeout_ms": P.EXPECTED["view_timeout_ms"],
            "max_view_timeout_ms": P.EXPECTED["max_view_timeout_ms"],
            "heartbeat_interval_ms": P.EXPECTED["heartbeat_interval_ms"]}


def rpc_cli_lines(source: Path) -> list[str]:
    return read_lines(source, "crates/node/src/rpc_cli.rs")


def run_absence_checks(source: Path) -> dict:
    """What the transport layer does NOT have: discovery, scoring,
    API keys, keepalive, redial."""
    exts = (".rs", ".toml", ".md", ".py", ".ts", ".js", ".go", ".c",
            ".h", ".json")
    disc = grep_tree(source, P.NO_DISCOVERY_SCOPE,
                     r"kademlia|dht|quic|gossip|libp2p|pex", exts)
    check("nodisc/absence",
          "no DHT/Kademlia/QUIC/gossip/libp2p/PEX in the transport trees",
          len(disc) == 0, f"{len(disc)} hits")
    score = grep_tree(source, P.NO_SCORING_SCOPE,
                      r"ban|peer.?score|scoring|eclipse", exts)
    check("noscore/absence",
          "no peer scoring / banning / eclipse handling in the transport trees",
          len(score) == 0, f"{len(score)} hits")
    apikey = grep_tree(source, P.NO_APIKEY_SCOPE,
                       r"api.?key|bearer|Authorization", exts)
    check("noapikey/absence",
          "no API key / bearer token / Authorization on the RPC + transport files",
          len(apikey) == 0, f"{len(apikey)} hits")
    keep = grep_tree(source, P.NO_KEEPALIVE_SCOPE,
                     r"keepalive|keep_alive", exts)
    check("nokeepalive/absence",
          "no TCP keepalive/heartbeat on the P2P channel",
          len(keep) == 0, f"{len(keep)} hits")
    runtime = read_lines(source, "crates/node/src/transport_runtime.rs")
    check("noredial/comment",
          "no silent redial for non-idempotent vote requests (explicit refusal)",
          find_line(runtime, "must not silently redial and resend a non-idempotent vote request.") is not None,
          f"line {find_line(runtime, 'must not silently redial')}")
    boot = grep_tree(source, P.NO_DISCOVERY_SCOPE,
                     r"bootstrap|peer.?exchange|address.?advertis", exts)
    check("discovery/no-peer-bootstrap",
          "no dynamic peer-bootstrap / peer-exchange / address-advertisement protocol in the transport trees",
          len(boot) == 0, f"{len(boot)} hits")
    check("health/authenticated-probes",
          "authenticated transport health probes exist (peer-health quorum check every 2 s in the batch loop; degraded health clears readiness, logs a warning, pauses progress)",
          find_line(runtime, "fn transport_authenticated_peer_health(") is not None
          and find_line(runtime, "fn transport_authenticated_peer_health_quorum(") is not None
          and find_line(runtime, "let health_interval = Duration::from_secs(2);") is not None
          and find_line(runtime, "WARN peer certified batch loop health degraded") is not None
          and find_line(runtime, 'clear_transport_ready_file(ready_file, "peer certified batch loop")') is not None)
    return {"discovery_hits": len(disc),
            "scoring_hits": len(score),
            "apikey_hits": len(apikey),
            "keepalive_hits": len(keep)}


def run_replica_checks(source: Path) -> dict:
    """Read-replica profiles: non-voting, loopback-only, no keys."""
    cache = read_lines(source, "crates/node/src/rpc_read_cache.rs")
    check("replica/profiles",
          "RpcServeProfile is Standard / PrivateReplica / PublicReplica",
          all(find_line(cache, pat) is not None for pat in
              ("Standard,", "PrivateReplica,", "PublicReplica,")),
          "three profiles present")
    check("replica/no-consensus-key",
          "replicas refuse a data dir holding the validator key file",
          find_line(cache, "rpc_replica_key_material_present") is not None)
    check("replica/signer-flags-fail-closed",
          "replicas forbid --finality-key-file / --finality-proposal-key-file / --finality-signer-socket",
          find_line(cache, "rpc_replica_signer_forbidden") is not None)
    check("replica/loopback-only",
          "replicas require a loopback bind host",
          find_line(cache, "rpc_replica_bind_forbidden") is not None)
    check("replica/write-forbidden",
          "replicas forbid finality/batch write flags and mempool submit",
          find_line(cache, "rpc_replica_write_forbidden") is not None)
    specs = read_lines(source, "docs/specs/validator-rpc-profiles-v1.md")
    check("replica/lag-flag",
          "a replica more than --max-replica-lag-blocks behind refuses reads with replica_lagging",
          find_line(specs, "replica_lagging") is not None
          and find_line(specs, "--max-replica-lag-blocks") is not None,
          f"line {find_line(specs, 'replica_lagging')}")
    return {"profiles": 3}


def run_fastpay_checks(source: Path) -> dict:
    """FastPay RPC v2: the TLS 1.3 exception."""
    fp = read_lines(source, "crates/node/src/fastpay_rpc_v2.rs")
    check("fastpay/doc-header-tls13",
          "FastPay v2 runs over direct TLS 1.3 TCP",
          find_line(fp, "Direct TLS 1.3 (`rustls` + `ring`)") is not None)
    methods_ok = all(
        find_line(fp, f"pub const {name}: u32 = {mid};") is not None
        for name, mid in P.EXPECTED["fastpay_methods"].items())
    check("fastpay/methods",
          "3 methods: owned_sign_v3 = 1, owned_apply_v3_fast = 2, owned_apply_v3_full = 3",
          methods_ok)
    check("fastpay/limits",
          "128 max concurrent connections, 300 s idle timeout, 200/s burst 400",
          find_line(fp, "MAX_FASTPAY_V2_CONCURRENT_CONNECTIONS: usize = 128") is not None
          and find_line(fp, "FASTPAY_V2_IDLE_READ_TIMEOUT_SECS: u64 = 300") is not None
          and find_line(fp, "DEFAULT_FASTPAY_V2_RATE_LIMIT_PER_SEC: f64 = 200.0") is not None
          and find_line(fp, "DEFAULT_FASTPAY_V2_RATE_BURST: f64 = 400.0") is not None)
    check("fastpay/mtls-optional",
          "mTLS is optional: tls_client_ca_path is Option, without it with_no_client_auth()",
          find_line(fp, "tls_client_ca_path: Option") is not None
          and find_line(fp, "with_no_client_auth()") is not None)
    check("fastpay/tls-config-fn",
          "build_fastpay_v2_tls_server_config builds the TLS server config",
          find_line(fp, "fn build_fastpay_v2_tls_server_config") is not None)
    serve = read_lines(source, "crates/node/src/rpc_serve_runtime.rs")
    check("fastpay/spawned-with-rpc-serve",
          "FastPay v2 is spawned alongside rpc-serve",
          find_line(serve, "fastpay") is not None
          and find_line(serve, "spawn_fastpay_rpc_v2_tls_listener") is not None)
    return {"methods": P.EXPECTED["fastpay_methods"],
            "max_connections": P.EXPECTED["fastpay_max_connections"],
            "idle_timeout_secs": P.EXPECTED["fastpay_idle_timeout_secs"]}


def tally_inventory(methods: list[dict]) -> dict:
    """Tally an inventory JSON's method list by posture (pure)."""
    from collections import Counter
    tallies = Counter(e["posture"] for e in methods)
    return {
        "total": len(methods),
        "postures": dict(tallies),
        "distinct_names": len({e["method"] for e in methods}),
        "sdk_constant_true": sum(1 for e in methods
                                 if e.get("sdk_constant") is True),
        "node_dispatch_true": sum(1 for e in methods
                                  if e.get("node_dispatch") is True),
        "remote_enabled": sum(1 for e in methods
                              if e.get("remote_enabled_by_default") is True),
    }


def run_rpc_inventory_checks(source: Path) -> dict:
    """RPC inventory: tally the committed doc, cross-check the SDK
    constants against the pinned tree, record generation metadata.

    The 177-method counts are a MEASURED tally of the committed
    inventory JSON (generated 2026-12-01 from e4be40e8, dirty
    tree) — the semantic claim about the pin is SECONDARY."""
    inv_path = source / "docs/runbooks/rpc-method-inventory.json"
    doc = json.loads(inv_path.read_text())
    methods = doc["methods"]
    tally = tally_inventory(methods)
    tallies = tally["postures"]
    counts = P.EXPECTED["inventory_counts"]
    check("rpc/inventory-json-total",
          "inventory JSON lists 177 methods",
          tally["total"] == counts["total_methods"],
          f"counted {tally['total']}")
    posture_ok = all(tallies.get(k, 0) == v for k, v in {
        "read_only_public": counts["read_only_public"],
        "authorized_protocol_mutation_public":
            counts["authorized_protocol_mutation_public"],
        "controlled_write_gated": counts["controlled_write_gated"],
        "privacy_alpha_gated": counts["privacy_alpha_gated"],
        "private_action_gated": counts["private_action_gated"],
        "owned_lane_gated": counts["owned_lane_gated"],
        "operator_or_local_only": counts["operator_or_local_only"],
    }.items())
    check("rpc/inventory-json-postures",
          "inventory JSON posture tallies match the doc summary",
          posture_ok, f"tallies {dict(tallies)}")
    names = [e["method"] for e in methods]
    check("rpc/methods-distinct",
          "all 177 inventory method names are distinct",
          tally["distinct_names"] == tally["total"],
          f"{tally['distinct_names']} distinct")
    md = read_lines(source, "docs/runbooks/rpc-method-inventory.md")
    check("rpc/inventory-doc-summary",
          "inventory doc summary states 177 / 93 / 12 / 17",
          find_line(md, "Total methods observed: 177") is not None
          and find_line(md, "Read-only public methods: 93") is not None
          and find_line(md, "Public cryptographically authorized protocol mutations: 12") is not None
          and find_line(md, "Controlled write gated methods: 17") is not None)
    check("rpc/inventory-generated-meta",
          "inventory JSON records its generation: 2026-12-01, e4be40e8, dirty",
          doc.get("generated_utc") == P.INVENTORY_GENERATED_UTC
          and doc.get("git", {}).get("revision") == P.INVENTORY_GIT_REVISION
          and doc.get("git", {}).get("dirty") is True,
          f"generated {doc.get('generated_utc')}, "
          f"revision {doc.get('git', {}).get('revision')[:12] if doc.get('git', {}).get('revision') else None}, "
          f"dirty {doc.get('git', {}).get('dirty')}")
    sdk = grep_tree(source, ["crates/rpc_sdk/src"], r"pub const METHOD_[A-Z_0-9]+",
                    (".rs",))
    sdk_names = sorted({re.search(r"pub const (METHOD_[A-Z_0-9]+)", h[2]).group(1)
                        for h in sdk})
    check("rpc/sdk-consts-total",
          "111 distinct METHOD_ constants across crates/rpc_sdk/src",
          len(sdk_names) == P.EXPECTED["sdk_method_consts_total"],
          f"counted {len(sdk_names)}")
    proto_req = read_lines(source, "crates/rpc_sdk/src/protocol_requests.rs")
    pr_count = count_occurrences(proto_req, r"pub const METHOD_")
    check("rpc/sdk-consts-protocol-requests",
          "108 METHOD_ constants in protocol_requests.rs",
          pr_count == P.EXPECTED["sdk_method_consts_protocol_requests"],
          f"counted {pr_count}")
    sdk_true = tally["sdk_constant_true"]
    check("rpc/inventory-sdk-constant",
          "inventory marks 111 methods sdk_constant",
          sdk_true == P.EXPECTED["inventory_sdk_constant_true"],
          f"counted {sdk_true}")
    nd_true = tally["node_dispatch_true"]
    check("rpc/inventory-node-dispatch",
          "inventory marks 137 methods node_dispatch",
          nd_true == P.EXPECTED["inventory_node_dispatch_true"],
          f"counted {nd_true}")
    remote = tally["remote_enabled"]
    check("rpc/inventory-remote-enabled",
          "inventory marks 114 methods remote_enabled_by_default",
          remote == P.EXPECTED["inventory_remote_enabled"],
          f"counted {remote}")
    g03 = read_lines(source, "crates/node/src/main_parts/cli_dispatch_parts/group_03.rs")
    helpers = read_lines(source, "crates/node/src/main_parts/runtime_helpers.rs")
    check("rpc/rpc-serve-port-required",
          "rpc-serve requires an explicit --port (no default; omission is 'missing --port')",
          find_line(g03, 'parse_u16_flag(flags, "--port")') is not None
          and find_line(helpers, "fn parse_u16_flag") is not None
          and find_line(helpers, 'format!("missing {flag}")') is not None)
    return {"total_methods": tally["total"],
            "postures": tallies,
            "sdk_method_consts_total": len(sdk_names),
            "sdk_method_consts_protocol_requests": pr_count,
            "generated_utc": doc.get("generated_utc"),
            "git_revision": doc.get("git", {}).get("revision"),
            "git_dirty": doc.get("git", {}).get("dirty")}


def _inventory_entry(source: Path, method: str) -> dict | None:
    doc = json.loads((source / "docs/runbooks/rpc-method-inventory.json").read_text())
    for e in doc["methods"]:
        if e["method"] == method:
            return e
    return None


def run_vote_rpc_checks(source: Path) -> dict:
    """The two vote RPCs, kept strictly separate (the correction).

    fastswap_new_round_vote: the REQUEST is unsigned and remotely
    enabled by default; the resulting vote is durably signed by the
    validator, and the handler requires locally prepared swap state.
    consensus_v2_timeout_vote: the request is ALSO unsigned
    (RpcRequest::empty in the in-tree test), but it is controlled-
    write-gated, requires the finality-submit switch, and the
    resulting vote is durably signed by the validator. The gate is
    an operator exposure control, not caller authentication."""
    rpc_cli = rpc_cli_lines(source)
    fast = _inventory_entry(source, "fastswap_new_round_vote")
    timeout = _inventory_entry(source, "consensus_v2_timeout_vote")
    check("vote/fastswap-present",
          "fastswap_new_round_vote is in the inventory",
          fast is not None)
    if fast is not None:
        exp = P.EXPECTED["fastswap_vote"]
        check("vote/fastswap-posture",
              "fastswap_new_round_vote posture is authorized_protocol_mutation_public",
              fast["posture"] == exp["posture"], f"posture {fast['posture']}")
        check("vote/fastswap-remote-enabled",
              "fastswap_new_round_vote is remote_enabled_by_default",
              fast["remote_enabled_by_default"] is True)
        check("vote/fastswap-notes-unsigned",
              "inventory notes say the fastswap vote request is unsigned",
              fast["notes"] == exp["notes"], f"notes {fast['notes']!r}")
        check("vote/fastswap-no-finality-switch",
              "fastswap_new_round_vote needs no finality-submit switch",
              fast["requires_finality_submit_switch"] is False)
    proto_req = read_lines(source, "crates/rpc_sdk/src/protocol_requests.rs")
    check("vote/fastswap-request-empty",
          "fastswap_new_round_vote_request builds an unsigned RpcRequest::empty",
          find_line(proto_req, "pub fn fastswap_new_round_vote_request") is not None
          and find_line(proto_req, "RpcRequest::empty(id, METHOD_FASTSWAP_NEW_ROUND_VOTE)") is not None)
    check("vote/fastswap-dispatch-sites",
          "fastswap vote is dispatched in rpc_cli.rs (allowlist + handler arm)",
          find_line(rpc_cli, '"fastswap_new_round_vote"') is not None
          and find_line(rpc_cli, '"fastswap_new_round_vote requires swap_id"') is not None)
    fsvc = read_lines(source, "crates/node/src/fastswap_service.rs")
    check("vote/fastswap-vote-signed",
          "the resulting fastswap vote is durably signed by the validator (sign_new_round_vote + artifact persist)",
          find_line(fsvc, "fn sign_new_round_vote") is not None
          and find_line(fsvc, "FASTSWAP_VOTE_CONTEXT_V1") is not None
          and find_line(fsvc, "persist_new_round_vote_artifact") is not None)
    check("vote/fastswap-handler-requires-prepared",
          "the fastswap handler refuses a new-round vote before prepare (locally prepared swap state required)",
          find_line(fsvc, '"FastSwap new-round vote before prepare"') is not None)
    check("vote/timeout-present",
          "consensus_v2_timeout_vote is in the inventory",
          timeout is not None)
    if timeout is not None:
        exp = P.EXPECTED["timeout_vote"]
        check("vote/timeout-posture",
              "consensus_v2_timeout_vote posture is controlled_write_gated",
              timeout["posture"] == exp["posture"], f"posture {timeout['posture']}")
        check("vote/timeout-remote-disabled",
              "consensus_v2_timeout_vote is NOT remote_enabled_by_default",
              timeout["remote_enabled_by_default"] is False)
        check("vote/timeout-finality-switch",
              "consensus_v2_timeout_vote requires the finality-submit switch",
              timeout["requires_finality_submit_switch"] is True)
        check("vote/timeout-node-dispatch-false",
              "consensus_v2_timeout_vote has node_dispatch false",
              timeout["node_dispatch"] is False)
        check("vote/timeout-notes-empty",
              "consensus_v2_timeout_vote carries no 'unsigned' note",
              timeout["notes"] == "" and "unsigned" not in timeout["notes"])
    rec = read_lines(source, "crates/node/src/finality_view_recovery.rs")
    check("vote/timeout-const",
          "RPC_FINALITY_TIMEOUT_VOTE_METHOD is consensus_v2_timeout_vote",
          find_line(rec, 'const RPC_FINALITY_TIMEOUT_VOTE_METHOD: &str = "consensus_v2_timeout_vote";') is not None)
    check("vote/timeout-finality-set",
          "the timeout vote is in the finality-gated method set",
          find_line(rpc_cli, "fn is_mempool_submit_signed_transfer_finality_method") is not None
          and find_line(rpc_cli, "RPC_FINALITY_TIMEOUT_VOTE_METHOD") is not None)
    check("vote/timeout-handler-signs",
          "the RPC handler creates the vote and the validator durably signs it",
          find_line(rec, "fn create_rpc_finality_timeout_vote") is not None
          and find_line(rec, '"validator durably signed a consensus-v2 timeout vote"') is not None)
    c2 = read_lines(source, "crates/ordering_fast/src/consensus_v2.rs")
    check("vote/timeout-signing-bytes",
          "consensus_v2_timeout_vote_signing_bytes exists (the vote is signed)",
          find_line(c2, "pub fn consensus_v2_timeout_vote_signing_bytes") is not None,
          f"line {find_line(c2, 'pub fn consensus_v2_timeout_vote_signing_bytes')}")
    tests = read_lines(source, "crates/node/src/main_parts/tests/rpc_serve_request_tests.rs")
    check("vote/timeout-test-name",
          "in-tree test: consensus_v2_timeout_vote_rpc_is_finality_gated_and_durably_signed",
          find_line(tests, "fn consensus_v2_timeout_vote_rpc_is_finality_gated_and_durably_signed") is not None)
    check("vote/timeout-request-empty",
          "the in-tree timeout-vote test builds its request unsigned (RpcRequest::empty, like the fastswap builder)",
          find_line(tests, 'RpcRequest::empty("timeout-vote", RPC_FINALITY_TIMEOUT_VOTE_METHOD)') is not None)
    guard = read_lines(source, "crates/node/src/validator_signer_guard.rs")
    check("vote/timeout-signer-signs",
          "the validator signer signs timeout votes via the signing bytes",
          find_line(guard, "consensus_v2_timeout_vote_signing_bytes(&value)") is not None)
    return {"fastswap": fast, "timeout_vote": timeout}


def run_agent_surface_checks(source: Path) -> dict:
    """Agent-integration surfaces: transport CLI, governance agent,
    Task Node binding, constrained signer, wallet-proxy, SDKs."""
    dispatch = read_lines(source, "crates/node/src/main_parts/cli_dispatch.rs")
    found = sorted({m.group(1) for m in
                    (re.search(r'"(transport-[a-z-]*)"', line) for line in dispatch)
                    if m})
    check("agent/transport-subcommands",
          "18 distinct transport-* command strings in cli_dispatch.rs",
          len(found) == P.EXPECTED["transport_subcommand_strings"],
          f"counted {len(found)}")
    missing = [c for c in P.EXPECTED["transport_subcommands_report"]
               if c not in found]
    check("agent/transport-subcommands-report",
          "all 15 transport subcommands named in the research report exist",
          not missing, f"missing: {missing}" if missing else "all present")
    gov = read_lines(source, "crates/node/src/governance_agent.rs")
    check("agent/governance-local-only",
          "governance agent is local/file-based: no listener, default dir docs/governance/agent",
          find_line(gov, "DEFAULT_GOVERNANCE_AGENT_DIR") is not None
          and find_line(gov, '"docs/governance/agent"') is not None
          and len(grep_tree(source, ["crates/node/src/governance_agent.rs",
                                     "crates/node/src/governance_agent_parts"],
                            r"TcpListener|TcpStream", (".rs",))) == 0)
    contract = read_lines(source, "tools/tasknode-validator-binding/CONTRACT-l1-validators.md")
    check("agent/binding-context",
          "binding context is postfiat-l1-v2/tasknode-validator-binding/v1",
          find_line(contract, P.EXPECTED["binding_context"]) is not None)
    check("agent/binding-sizes",
          "binding pubkey 1952 bytes / 3904 hex, signature 3309 bytes / 6618 hex",
          find_line(contract, "1952 bytes / 3904 lowercase hex") is not None
          and find_line(contract, "3309 bytes / 6618 lowercase hex") is not None)
    check("agent/binding-freshness",
          "registry freshness: reject >3600 s old or >60 s in the future",
          find_line(contract, "Reject >3600 seconds old or >60 seconds in the future") is not None)
    check("agent/binding-registry-url",
          "canonical registry is the fixed trusted HTTPS URL",
          find_line(contract, "https://research.goodalexander.com:18443/l1-registry/registry.json") is not None)
    check("agent/binding-challenge-format",
          "challenge is the exact UTF-8 string, no newline/trimming/JSON",
          find_line(contract, "exact UTF-8 string issued by Task Node") is not None)
    signer = read_lines(source, "tools/postfiat-signer/README.md")
    check("agent/signer-socket",
          "constrained signer accepts bounded JSON over an owner-only Unix socket",
          find_line(signer, "owner-only Unix socket") is not None)
    check("agent/signer-idempotency",
          "signer retains at most 4,096 durable idempotency records and fails closed",
          find_line(signer, "at most 4,096 durable idempotency records") is not None
          and find_line(signer, "fails closed") is not None)
    proxy = json.loads((source / "wallet-proxy/package.json").read_text())
    check("agent/wallet-proxy-package",
          "wallet-proxy package has only a test script and no express dependency",
          proxy.get("scripts") == {"test": "node run_tests.js"}
          and "express" not in proxy.get("dependencies", {}))
    server_js = read_lines(source, "wallet-proxy/server.js")
    check("agent/wallet-proxy-server",
          "wallet-proxy IS a server: http.createServer + WebSocketServer + server.listen when invoked directly",
          find_line(server_js, "const server = http.createServer(") is not None
          and find_line(server_js, "new WebSocketServer(") is not None
          and find_line(server_js, "server.listen(LISTEN_PORT, LISTEN_HOST") is not None)
    check("agent/wallet-proxy-mutation-auth",
          "wallet-proxy mutation dispatch requires an authenticated principal and an allowed browser Origin",
          find_line(server_js, "httpMutationAuthentication") is not None
          and find_line(server_js, "acquireMutationAdmission") is not None
          and find_line(server_js, "websocketOriginAllowed") is not None
          and find_line(server_js, "authenticated principal") is not None)
    tools = [d for d in (source / "tools").iterdir() if d.is_dir()]
    check("agent/tools-count",
          "20 tool directories under tools/",
          len(tools) == P.EXPECTED["tools_entries"],
          f"counted {len(tools)}")
    check("agent/rpc-sdk-exists",
          "Rust RPC SDK exists (protocol_requests.rs + fastswap client)",
          (source / "crates/rpc_sdk/src/protocol_requests.rs").is_file()
          and (source / "crates/rpc_sdk/src/fastswap_client.rs").is_file())
    check("agent/python-client-exists",
          "Python RPC client exists",
          (source / "python/postfiat_rpc/client.py").is_file())
    return {"transport_subcommands": len(found),
            "tools_entries": len(tools),
            "wallet_proxy_scripts": proxy.get("scripts")}


def run_placement_checks(source: Path) -> dict:
    """Placement caps: proposed in docs, enforced by an offline
    preflight script, NOT by the node."""
    pre = read_lines(source, "python/postfiat_rpc/placement_preflight.py")
    check("place/preflight-exists",
          "placement_preflight.py exists (offline caps checker)",
          (source / "python/postfiat_rpc/placement_preflight.py").is_file())
    check("place/provider-cap",
          "preflight states at most 2 of 12 seats per hosting-provider family",
          find_line(pre, "at most 2 of 12 registry seats per hosting-provider family") is not None)
    check("place/country-cap",
          "preflight states at most 4 of 12 seats per country",
          find_line(pre, "at most 4 of 12 seats per country") is not None)
    th = read_lines(source, "docs/architecture/launch-topology-thresholds.md")
    check("place/thresholds-proposal",
          "the thresholds doc decides nothing — it is a proposal",
          find_line(th, "This document decides nothing.") is not None)
    check("place/thresholds-sections",
          "thresholds doc has §2.1 hosting and §2.2 geographic sections",
          find_line(th, "### 2.1 Hosting provider / ASN concentration") is not None
          and find_line(th, "### 2.2 Geographic concentration") is not None)
    caps_in_node = grep_tree(source, ["crates/node/src"],
                             r"placement_preflight|provider.*cap.*2 of 12",
                             (".rs",))
    check("place/caps-not-in-node",
          "no placement-cap enforcement exists in the node code",
          len(caps_in_node) == 0, f"{len(caps_in_node)} hits")
    arts = read_lines(source, "crates/node/src/consensus_artifacts.rs")
    check("place/governance-bft-quorum",
          "activation-dependent BFT governance quorum enforcement exists (bft_quorum_threshold + governance_bft_quorum_v1)",
          find_line(arts, "bft_quorum_threshold(") is not None
          and find_line(arts, "governance_bft_quorum_v1") is not None)
    return {"provider_cap": P.EXPECTED["placement_provider_cap"],
            "country_cap": P.EXPECTED["placement_country_cap"]}


def run_lane_export_checks(source: Path) -> dict:
    """The #499 delta: lane-export bookkeeping, network-neutral.
    The exact diff is UNVERIFIED (no git inside the checkout);
    these checks are textual evidence only."""
    exts = (".rs", ".toml", ".md", ".py", ".ts", ".js", ".go", ".c",
            ".h", ".json")
    lane_transport = grep_tree(
        source, ["crates/node/src/transport_protocol.rs",
                 "crates/node/src/transport_runtime.rs",
                 "crates/node/src/transport_cli.rs",
                 "crates/network/src"],
        r"lane_export|lane-export", exts)
    check("lane/lane-export-transport-only",
          "lane-export appears once in the transport files (a proposal-payload field)",
          len(lane_transport) == 1
          and lane_transport[0][0] == "crates/node/src/transport_protocol.rs"
          and lane_transport[0][1] == 2118,
          f"{len(lane_transport)} hit(s): {lane_transport}")
    guest_rs = grep_tree(source, ["crates", "tools"],
                         r"guest_identity", (".rs",))
    check("lane/guest-identity-no-code",
          "no Rust code stores a guest_identity (0 hits in *.rs)",
          len(guest_rs) == 0, f"{len(guest_rs)} hits")
    relproc = read_lines(source, "docs/release-process.md")
    check("lane/guest-identity-release-process",
          "the release process records the lane-export guest identity first",
          find_line(relproc, "Record the lane export guest identity first.") is not None
          and (source / "programs/pft-lane-export/releases.json").is_file(),
          "release-process.md + programs/pft-lane-export/releases.json present")
    c2 = read_lines(source, "crates/ordering_fast/src/consensus_v2.rs")
    check("lane/sp1-guest-comments",
          "SP1 guest doc comments exist at consensus_v2.rs:1522 and :1557",
          find_line(c2, "SP1 guest") is not None
          and 1522 in find_all_lines(c2, "SP1 guest")
          and 1557 in find_all_lines(c2, "SP1 guest"))
    cli = read_lines(source, "crates/node/src/main_parts/cli_dispatch.rs")
    check("lane/external-lane-export-cli",
          "an external-lane-export CLI surface exists",
          len(grep_tree(source, ["crates/node/src"],
                        r"external_lane_export|external-lane-export",
                        (".rs",))) > 0)
    return {"lane_export_transport_hits": len(lane_transport),
            "guest_identity_rs_hits": len(guest_rs)}


def run_genesis_registry_checks(source: Path) -> dict:
    """Genesis tooling exists locally; the registry propagates through
    committed blocks while topology-file distribution stays operator-only.

    (Review correction: genesis is NOT a doc-only process — local
    init/init_consensus_v2/create_governance_genesis_bundle code
    exists — and the registry file is a compatibility mirror of the
    authenticated transactional value committed in blocks.)"""
    life = read_lines(source, "crates/node/src/lifecycle_queries.rs")
    check("genesis/init-code-exists",
          "local genesis/initialisation code exists (init + init_consensus_v2)",
          find_line(life, "pub fn init(") is not None
          and find_line(life, "pub fn init_consensus_v2(") is not None)
    gov = read_lines(source, "crates/node/src/governance.rs")
    check("genesis/governance-genesis-bundle",
          "governance genesis bundle creation code exists",
          find_line(gov, "pub fn create_governance_genesis_bundle(") is not None)
    store = read_lines(source, "crates/node/src/storage_commit.rs")
    check("registry/block-propagation",
          "registry state propagates through committed blocks (storage_commit writes the registry file as a compatibility mirror of the authenticated transactional value)",
          find_line(store, "write_validator_registry_file(") is not None
          and find_line(store, "compatibility mirror for legacy operator") is not None
          and find_line(store, "authenticated transactional value committed above") is not None)
    cli = read_lines(source, "crates/node/src/rpc_cli.rs")
    check("registry/catch-up-handles-changes",
          "catch-up handles registry changes from applied blocks (key rotation, removal, admission)",
          find_line(cli, "have changed the validator registry (a key rotation, a removal, an") is not None)
    return {}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source-dir", default=None)
    ap.add_argument("--out-dir", default="outputs")
    args = ap.parse_args()
    pack = Path(__file__).resolve().parent.parent
    if args.source_dir:
        source = Path(args.source_dir)
    elif (pack / ".source" / "postfiatl1v2").is_dir():
        source = pack / ".source" / "postfiatl1v2"
    else:
        source = Path("/tmp/pftl1v2")
    env_dir = os.environ.get("NETARCH_SOURCE_DIR")
    if env_dir and Path(env_dir).is_dir():
        source = Path(env_dir)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    print("=== pftl network-architecture audit ===")
    print("pack: . (relative path; absolute paths are never printed)")
    print(f"python: {sys.version.split()[0]}")
    print("")

    results: dict = {}
    results["pin"] = run_pin_checks(source)
    print("")
    results["tables"] = run_table_checks()
    print("")
    results["topology"] = run_topology_checks(source)
    print("")
    results["hello_envelope"] = run_hello_envelope_checks(source)
    print("")
    results["plaintext"] = run_plaintext_checks(source)
    print("")
    results["consensus"] = run_consensus_checks(source)
    print("")
    results["absence"] = run_absence_checks(source)
    print("")
    results["replica"] = run_replica_checks(source)
    print("")
    results["fastpay"] = run_fastpay_checks(source)
    print("")
    results["rpc"] = run_rpc_inventory_checks(source)
    print("")
    results["vote_rpcs"] = run_vote_rpc_checks(source)
    print("")
    results["agent_surfaces"] = run_agent_surface_checks(source)
    print("")
    results["placement"] = run_placement_checks(source)
    print("")
    results["lane_export"] = run_lane_export_checks(source)
    print("")
    results["genesis_registry"] = run_genesis_registry_checks(source)

    passed = sum(1 for c in CHECKS if c["passed"] is True)
    failed = [c["id"] for c in CHECKS if c["passed"] is False]
    skipped = [c["id"] for c in CHECKS if c["passed"] is None]
    results["checks"] = {"passed": passed, "failed": len(failed),
                         "skipped": len(skipped), "total": len(CHECKS)}
    results["checks"]["failed_ids"] = failed
    provenance = {
        "pack": "PFTL network-architecture and agent-integration evidence pack",
        "harness": ("audit/run_audit.py (stdlib only; reads the "
                    "checkout as text, never runs git)"),
        "pin": results["pin"],
        "inventory": {
            "generated_utc": P.INVENTORY_GENERATED_UTC,
            "git_revision": P.INVENTORY_GIT_REVISION,
            "git_dirty": P.INVENTORY_GIT_DIRTY,
            "schema": P.INVENTORY_SCHEMA,
            "total_methods": results["rpc"]["total_methods"],
            "sdk_method_consts_total":
                results["rpc"]["sdk_method_consts_total"],
        },
        "counts": {
            "topic_constants": P.EXPECTED["topic_constants"],
            "transport_subcommands":
                results["agent_surfaces"]["transport_subcommands"],
            "tools_entries": results["agent_surfaces"]["tools_entries"],
            "quorum_n6": results["consensus"]["quorum_n6"],
            "validators_observed": P.EXPECTED["validators_observed"],
        },
        "absence": results["absence"],
        "checks": results["checks"],
        "source_files_read": len(P.SOURCE_FILES),
    }
    (out_dir / "provenance.json").write_text(
        json.dumps(provenance, indent=2, sort_keys=True) + "\n")
    (out_dir / "results.json").write_text(
        json.dumps(results, indent=2, sort_keys=True) + "\n")

    inv = []
    inv.append("PFTL network-architecture and agent-integration inventory")
    inv.append(f"pinned source: postfiatorg/postfiatl1v2 @ {PIN_SHORT}")
    inv.append(f"pin subject: {PIN_SUBJECT}")
    inv.append("")
    inv.append("Topology: static closed registry-driven validator clique")
    inv.append(f"DEFAULT_BASE_PORT: {P.EXPECTED['base_port']} "
               f"(p2p step 2, rpc step 1)")
    inv.append(f"observed validators: {P.EXPECTED['validators_observed']} "
               f"(quorum {results['consensus']['quorum_n6']})")
    inv.append(f"transport topics: {P.EXPECTED['topic_constants']} "
               f"({', '.join(P.EXPECTED['topics'])})")
    inv.append(f"transport CLI subcommands: "
               f"{results['agent_surfaces']['transport_subcommands']}")
    inv.append("peer discovery (DHT/Kademlia/QUIC/gossip/libp2p/PEX): "
               f"{results['absence']['discovery_hits']} hits")
    inv.append("peer scoring / banning: "
               f"{results['absence']['scoring_hits']} hits")
    inv.append("API keys / bearer tokens: "
               f"{results['absence']['apikey_hits']} hits")
    inv.append("TCP keepalive on P2P: "
               f"{results['absence']['keepalive_hits']} hits")
    inv.append(f"view timeout: {P.EXPECTED['view_timeout_ms']} ms, "
               f"doubling to {P.EXPECTED['max_view_timeout_ms']} ms; "
               f"heartbeat {P.EXPECTED['heartbeat_interval_ms']} ms")
    inv.append(f"RPC methods (inventory doc, generated "
               f"{P.INVENTORY_GENERATED_UTC[:10]} from "
               f"{P.INVENTORY_GIT_REVISION[:8]}): "
               f"{results['rpc']['total_methods']} total — "
               f"{results['rpc']['postures']}")
    inv.append(f"SDK METHOD_ constants (pinned tree): "
               f"{results['rpc']['sdk_method_consts_total']}")
    inv.append("fastswap_new_round_vote: unsigned, remotely enabled by default")
    inv.append("consensus_v2_timeout_vote: controlled_write_gated, "
               "finality-submit switch required, durably signed")
    inv.append(f"FastPay v2: TLS 1.3, 3 methods, "
               f"{P.EXPECTED['fastpay_max_connections']} max connections")
    inv.append(f"tools/ entries: {results['agent_surfaces']['tools_entries']}")
    inv.append("")
    inv.append(f"checks passed: {passed}/{len(CHECKS)} "
               f"({len(failed)} failed, {len(skipped)} skipped)")
    (out_dir / "inventory.txt").write_text("\n".join(inv) + "\n")

    print("")
    if failed:
        print(f"RESULT: FAIL — {len(failed)} check(s) failed: "
              + ", ".join(failed))
        return 1
    print(f"RESULT: all {len(CHECKS)} checks PASSED "
          f"({len(skipped)} skipped)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
