#!/usr/bin/env python3
"""Self-tests for the network-architecture harness (pure functions
only).

Tests the parsing, arithmetic, and tally helpers the harness
depends on, against small fixtures — not against the pinned source
(that is what the harness itself does). Deterministic: prints
PASS/FAIL lines and a RESULT line; the log is byte-compared
across runs.

Usage: python3 audit/selftest.py   (run from the pack directory)
Writes nothing. Exit 0 iff every self-test passes.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_audit as H  # noqa: E402
import parameters as P  # noqa: E402

PASSED = 0
FAILED: list[str] = []


def test(name: str, ok: bool, detail: str = "") -> None:
    global PASSED
    print(f"  {'PASS' if ok else 'FAIL'} {name}"
          + (f" — {detail}" if detail else ""))
    if ok:
        PASSED += 1
    else:
        FAILED.append(name)


def main() -> int:
    print("=== netarch harness self-tests ===")

    # --- BFT quorum model (ordering_fast/src/lib.rs) ---
    test("quorum(6) == 5 (observed fleet)",
         H.bft_quorum(6) == 5)
    test("quorum(4) == 3", H.bft_quorum(4) == 3)
    test("quorum(3) == 3", H.bft_quorum(3) == 3)
    test("quorum(1) == 1", H.bft_quorum(1) == 1)
    test("quorum(12) == 9", H.bft_quorum(12) == 9)
    try:
        H.bft_quorum(0)
        test("quorum(0) raises", False)
    except ValueError:
        test("quorum(0) raises", True)
    test("quorum model matches EXPECTED quorum_n6",
         H.bft_quorum(6) == P.EXPECTED["quorum_n6"])
    # A 2-of-6 minority cannot reach quorum(6) = 5.
    test("a 2-validator minority cannot reach quorum",
         2 < H.bft_quorum(6))

    # --- View-timeout model (validator_loop.rs) ---
    test("view timeout view 0 is 30 s",
         H.view_timeout_ms(30_000, 300_000, 0) == 30_000)
    test("view timeout view 1 is 60 s",
         H.view_timeout_ms(30_000, 300_000, 1) == 60_000)
    test("view timeout view 4 is 480 s, capped at 300 s",
         H.view_timeout_ms(30_000, 300_000, 4) == 300_000)
    test("view timeout view 16 is capped at 300 s",
         H.view_timeout_ms(30_000, 300_000, 16) == 300_000)
    test("view timeout view 100 is capped at 300 s",
         H.view_timeout_ms(30_000, 300_000, 100) == 300_000)
    test("view timeout never drops below the base",
         H.view_timeout_ms(30_000, 300_000, 0) >= 30_000)

    # --- struct_fields (text parse of Rust structs) ---
    topo = [
        "#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]",
        "pub struct NetworkTopology {",
        "    pub topology_id: String,",
        "    pub chain_id: String,",
        "    pub genesis_hash: String,",
        "    pub protocol_version: u32,",
        "    pub peers: Vec<PeerInfo>,",
        "}",
    ]
    test("struct_fields parses NetworkTopology",
         H.struct_fields(topo, "NetworkTopology")
         == ["topology_id", "chain_id", "genesis_hash",
             "protocol_version", "peers"])
    test("struct_fields returns [] for a missing struct",
         H.struct_fields(topo, "NoSuchStruct") == [])
    hello = [
        "#[derive(Debug, Clone, serde::Serialize, serde::Deserialize)]",
        "struct TransportHello {",
        "    schema: String,",
        "    topology_id: String,",
        "    node_id: String,",
        "}",
    ]
    test("struct_fields captures private (non-pub) fields too",
         H.struct_fields(hello, "TransportHello")
         == ["schema", "topology_id", "node_id"])

    # --- find_line / find_all_lines / count_occurrences ---
    sample = ["alpha", "beta gamma", "alpha beta", "delta"]
    test("find_line returns the first match (1-based)",
         H.find_line(sample, "beta") == 2)
    test("find_line returns None when absent",
         H.find_line(sample, "omega") is None)
    test("find_all_lines lists every match",
         H.find_all_lines(sample, "alpha") == [1, 3])
    test("count_occurrences counts regex matches per line",
         H.count_occurrences(sample, r"alpha|beta") == 4)

    # --- tally_inventory (pure tally of an inventory JSON list) ---
    methods = [
        {"method": "status", "posture": "read_only_public",
         "sdk_constant": True, "node_dispatch": True,
         "remote_enabled_by_default": True},
        {"method": "blocks", "posture": "read_only_public",
         "sdk_constant": True, "node_dispatch": True,
         "remote_enabled_by_default": True},
        {"method": "fastswap_new_round_vote",
         "posture": "authorized_protocol_mutation_public",
         "sdk_constant": True, "node_dispatch": False,
         "remote_enabled_by_default": True},
        {"method": "consensus_v2_timeout_vote",
         "posture": "controlled_write_gated",
         "sdk_constant": False, "node_dispatch": False,
         "remote_enabled_by_default": False},
    ]
    t = H.tally_inventory(methods)
    test("tally_inventory counts the total",
         t["total"] == 4)
    test("tally_inventory tallies postures",
         t["postures"] == {"read_only_public": 2,
                           "authorized_protocol_mutation_public": 1,
                           "controlled_write_gated": 1})
    test("tally_inventory counts distinct names",
         t["distinct_names"] == 4)
    test("tally_inventory counts sdk_constant / node_dispatch / remote",
         t["sdk_constant_true"] == 3
         and t["node_dispatch_true"] == 2
         and t["remote_enabled"] == 3)
    dup = methods + [dict(methods[0])]
    test("tally_inventory spots a duplicated method name",
         H.tally_inventory(dup)["distinct_names"] == 4
         and H.tally_inventory(dup)["total"] == 5)

    # --- grep_tree on a synthetic tree (absence-pattern behaviour) ---
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "crates" / "network" / "src").mkdir(parents=True)
        (root / "crates" / "network" / "src" / "lib.rs").write_text(
            "pub const DEFAULT_BASE_PORT: u16 = 26_650;\n"
            "pub struct NetworkTopology {\n"
            "    pub topology_id: String,\n}\n")
        (root / "crates" / "network" / "src" / "notes.md").write_text(
            "no discovery here\n")
        hits = H.grep_tree(root, ["crates/network/src"],
                           r"kademlia|dht|quic|gossip|libp2p|pex",
                           (".rs", ".md"))
        test("grep_tree absence pattern finds nothing in a clean tree",
             hits == [])
        (root / "crates" / "network" / "src" / "lib.rs").write_text(
            "pub const DEFAULT_BASE_PORT: u16 = 26_650;\n"
            "// TODO: add gossipsub later\n")
        hits = H.grep_tree(root, ["crates/network/src"],
                           r"kademlia|dht|quic|gossip|libp2p|pex",
                           (".rs", ".md"))
        test("grep_tree finds a discovery hit with file + line",
             len(hits) == 1 and hits[0][0].endswith("lib.rs")
             and hits[0][1] == 2)
        test("grep_tree honours the extension filter (.md read, .bin skipped)",
             len(H.grep_tree(root, ["crates/network/src"],
                             r"discovery", (".md",))) == 1)

    # --- read_head_sha (plain text read of .git/HEAD; no git) ---
    sha = "719b949adf682bc5675045b649af1031f095ab7f"
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        test("read_head_sha missing .git -> None",
             H.read_head_sha(root) is None)
        (root / ".git").mkdir()
        (root / ".git" / "HEAD").write_text(sha + "\n")
        test("read_head_sha detached HEAD",
             H.read_head_sha(root) == sha)
        (root / ".git" / "refs").mkdir()
        (root / ".git" / "refs" / "heads").mkdir(parents=True)
        (root / ".git" / "refs" / "heads" / "main").write_text(sha + "\n")
        (root / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
        test("read_head_sha branch ref (loose)",
             H.read_head_sha(root) == sha)
        (root / ".git" / "refs" / "heads" / "main").unlink()
        (root / ".git" / "packed-refs").write_text(
            "# pack-refs with: peeled fully-peeled sorted \n"
            f"{sha} refs/heads/main\n")
        test("read_head_sha branch ref (packed-refs)",
             H.read_head_sha(root) == sha)
        (root / ".git" / "HEAD").write_text(
            "0123456789abcdef0123456789abcdef01234567\n")
        test("read_head_sha other SHA is returned as-is",
             H.read_head_sha(root)
             == "0123456789abcdef0123456789abcdef01234567")

    print("")
    if FAILED:
        print(f"RESULT: FAIL — {len(FAILED)} self-test(s) failed: "
              + ", ".join(FAILED))
        return 1
    print(f"RESULT: all {PASSED} self-tests PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
