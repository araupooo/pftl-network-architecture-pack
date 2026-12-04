#!/usr/bin/env python3
"""Mutation tests: deliberately broken source must FAIL the checks.

Each test mutates ONE file in a fixture copy of the pinned source
(only the files the harness reads) or ONE file in a copy of
audit/ (for harness-table mutations), then runs the harness in a
FRESH process against the mutated fixture and asserts the harness
exits non-zero with the expected check in its FAILED list. A
mutation the checks do not catch means the fail-closed wiring is
broken, and this script exits non-zero.

Why a fixture copy: the harness reads the source read-only, so a
mutation must land in a copy. The fixture lives in a temp
directory (tempfile.mkdtemp under $NETARCH_TMPDIR / $TMPDIR / /tmp,
deleted afterwards) and is never inside the pack. The harness is
run as a subprocess (fresh interpreter, no shared in-memory
state), so a check cannot agree with itself.

Fixture design (small by design): the harness's greps only read
files with the extensions .rs/.toml/.md/.py/.ts/.js/.go/.c/.h/.json,
so the fixture copies exactly those files out of the scope trees
(crates/network, crates/ordering_fast, crates/node,
crates/consensus_cobalt, crates/rpc_sdk, tools, wallet-proxy,
python/postfiat_rpc, docs/runbooks, docs/validators, docs/rpc,
docs/architecture, docs/specs, ops/validator-rpc) plus the
SOURCE_FILES read directly — ~30 MB. That preserves every grep
result exactly (grep_tree reads only those extensions) while
skipping binaries and blobs. There is no .git in the fixture, so
pin/head is SKIPPED there by design; the baseline asserts exactly
that (exit 0, no FAILs, skipped == ["pin/head"]).

Mutations (each targets one check in audit/run_audit.py):
  1. claim_citation_corrupted (fixture) -- DEFAULT_BASE_PORT is
     renamed in crates/network/src/lib.rs. Must trip topo/base-port.
  2. quorum_formula_changed (fixture) -- (doubled / 3) + 1 -> + 2
     in crates/ordering_fast/src/lib.rs. Must trip
     consensus/quorum-formula.
  3. static_source_check_removed (fixture) -- the plaintext
     quote line is deleted from transport_protocol.rs. Must trip
     plaintext/quote.
  4. rpc_count_flipped (fresh process, audit copy) -- the EXPECTED
     inventory total 177 -> 176. Must trip rpc/inventory-json-total.
  5. vote_posture_flipped (fixture) -- fastswap_new_round_vote
     posture is changed to controlled_write_gated in the inventory
     JSON. Must trip vote/fastswap-posture.
  6. timeout_vote_gate_flipped (fixture) -- consensus_v2_timeout_vote
     requires_finality_submit_switch true -> false in the inventory
     JSON. Must trip vote/timeout-finality-switch.
  7. envelope_registry_check_removed (fixture) -- the registry
     mismatch error line is deleted from transport_protocol.rs.
     Must trip env/registry-key-check.
  8. expected_sdk_count_wrong (fresh process, audit copy) -- the
     EXPECTED sdk_method_consts_total 111 -> 110. Must trip
     rpc/sdk-consts-total.

Usage: python3 scripts/mutation_tests.py   (run from the pack directory)
Writes nothing into the pack; every run is in a temp directory.
Exit 0 iff every mutation is detected (the harness fails with the
expected marker); exit 1 otherwise.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True

PACK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PACK / "audit"))
import parameters as P  # noqa: E402

PIN = P.PIN
HARNESS = PACK / "audit" / "run_audit.py"

# Extensions the harness's greps read (audit/run_audit.py
# grep_tree / read_lines). Files with any other extension are
# never read, so they are not copied into the fixture.
GREP_EXTENSIONS = (".rs", ".toml", ".md", ".py", ".ts", ".js",
                   ".go", ".c", ".h", ".json")

# Scope trees the harness greps or reads directly (audit/parameters.py
# SOURCE_FILES + NO_*_SCOPE lists, unioned). tools/ is copied whole
# (extension-filtered) so the tools-count check sees all 20 entries.
FIXTURE_TREES = ("crates/network", "crates/ordering_fast",
                 "crates/node", "crates/consensus_cobalt",
                 "crates/rpc_sdk", "tools", "wallet-proxy",
                 "python/postfiat_rpc", "docs/runbooks",
                 "docs/validators", "docs/rpc",
                 "docs/architecture", "docs/specs",
                 "ops/validator-rpc")


def resolve_source() -> Path:
    """Same resolution as scripts/run_all.sh (no cloning here)."""
    env = os.environ.get("NETARCH_SOURCE_DIR")
    if env and Path(env).is_dir():
        return Path(env)
    if (PACK / ".source" / "postfiatl1v2").is_dir():
        return PACK / ".source" / "postfiatl1v2"
    if Path("/tmp/pftl1v2").is_dir():
        return Path("/tmp/pftl1v2")
    raise SystemExit(
        "mutation_tests.py: no pinned postfiatl1v2 checkout found; "
        "set NETARCH_SOURCE_DIR or place a checkout at "
        ".source/postfiatl1v2 or /tmp/pftl1v2 (see scripts/run_all.sh)")


def build_fixture(source: Path) -> Path:
    """Extension-filtered copy of the scope trees + SOURCE_FILES.
    Preserves every grep result exactly; no .git (pin/head is
    SKIPPED on the fixture by design)."""
    tmp = Path(tempfile.mkdtemp(prefix="netarch-mut-fixture-"))
    for tree in FIXTURE_TREES:
        src_dir = source / tree
        if not src_dir.is_dir():
            continue
        for path in sorted(src_dir.rglob("*")):
            if path.is_file() and path.suffix in GREP_EXTENSIONS:
                rel = path.relative_to(source)
                dst = tmp / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, dst)
        # tools-count check counts directories under tools/: keep
        # every tool dir present even if it holds no matching file.
        if tree == "tools":
            for d in sorted(src_dir.iterdir()):
                if d.is_dir():
                    (tmp / tree / d.name).mkdir(parents=True,
                                                exist_ok=True)
    # SOURCE_FILES are read directly (read_lines), not via the
    # greps — copy every one explicitly, whatever its extension.
    for rel in P.SOURCE_FILES:
        src_file = source / rel
        dst_file = tmp / rel
        if src_file.is_file() and not dst_file.is_file():
            dst_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_file, dst_file)
    missing = [rel for rel in P.SOURCE_FILES
               if not (tmp / rel).is_file()]
    assert not missing, f"fixture missing source files: {missing}"
    return tmp


def run_baseline(fixture: Path) -> bool:
    """The unmutated fixture must pass the harness (pin/head is
    skipped there — no .git — and nothing else may fail). A
    baseline failure means the fixture is incomplete, not that a
    mutation was detected."""
    code, out = run_harness_fresh(fixture)
    failed = re.findall(r"CHECK (\S+) FAIL", out)
    skipped = re.findall(r"CHECK (\S+) SKIP", out)
    ok = (code == 0 and not failed and skipped == ["pin/head"])
    print(f"  baseline (unmutated fixture): harness exit {code}; "
          f"failed: {failed if failed else '(none)'}; "
          f"skipped: {skipped}")
    return ok


def run_harness_fresh(source_dir: Path,
                      audit_dir: Path | None = None) -> tuple[int, str]:
    """Run the harness in a fresh interpreter. audit_dir, when
    given, is a copy of audit/ to run instead of the pack's own
    (used by the harness-table mutation tests). Returns (exit code,
    combined output)."""
    harness = (audit_dir / "run_audit.py") if audit_dir else HARNESS
    out_dir = Path(tempfile.mkdtemp(prefix="netarch-mut-out-"))
    try:
        proc = subprocess.run(
            [sys.executable, str(harness),
             "--source-dir", str(source_dir),
             "--out-dir", str(out_dir)],
            capture_output=True, text=True,
            env={"PATH": "/usr/bin:/bin",
                 "PYTHONDONTWRITEBYTECODE": "1",
                 "PYTHONHASHSEED": "0",
                 # Pass TMPDIR through: /tmp on this machine is a
                 # nearly-full 512 MB tmpfs; the caller sets TMPDIR
                 # to a scratch dir with room when needed.
                 "TMPDIR": os.environ.get("TMPDIR", "/tmp")})
        return proc.returncode, proc.stdout + proc.stderr
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)


def _test(fixture: Path, name: str, marker: str, mutate) -> bool:
    """Apply `mutate` to the fixture, run the harness fresh, restore;
    return True iff the mutation was detected with the expected
    marker."""
    saved = mutate(fixture)
    try:
        code, out = run_harness_fresh(fixture)
    finally:
        saved()
    failed = re.findall(r"CHECK (\S+) FAIL", out)
    detected = (code != 0) and (marker in failed)
    print(f"  {'DETECTED' if detected else 'NOT DETECTED'} {name}: "
          f"harness exit {code}; failed checks: "
          f"{failed if failed else '(none)'} "
          f"(expected marker: {marker})")
    return detected


def _test_audit_copy(name: str, marker: str, mutate) -> bool:
    """Like _test, but the mutation lands in a COPY of audit/ and
    the harness is run from that copy against the REAL (unmutated)
    source. Proves the check compares the harness tables against
    the source/fixture instead of agreeing with itself."""
    tmp = Path(tempfile.mkdtemp(prefix="netarch-mut-audit-"))
    try:
        shutil.copytree(PACK / "audit", tmp / "audit",
                        ignore=shutil.ignore_patterns("__pycache__"))
        mutate(tmp / "audit")
        code, out = run_harness_fresh(resolve_source(),
                                      audit_dir=tmp / "audit")
        failed = re.findall(r"CHECK (\S+) FAIL", out)
        detected = (code != 0) and (marker in failed)
        print(f"  {'DETECTED' if detected else 'NOT DETECTED'} "
              f"{name}: harness exit {code}; failed checks: "
              f"{failed if failed else '(none)'} "
              f"(expected marker: {marker})")
        if not detected:
            print("  fresh-process output (tail):")
            print("\n".join(out.strip().splitlines()[-8:]))
        return detected
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _replace_once(path: Path, old: str, new: str):
    text = path.read_text()
    assert old in text, f"mutation anchor not found in {path}: {old!r}"
    assert text.count(old) == 1, (
        f"mutation anchor not unique in {path}: {old!r} "
        f"({text.count(old)} occurrences)")
    path.write_text(text.replace(old, new, 1))

    def restore():
        path.write_text(text)
    return restore


def _claim_citation_corrupted(fixture: Path):
    return _replace_once(
        fixture / "crates/network/src/lib.rs",
        "pub const DEFAULT_BASE_PORT: u16 = 26_650;",
        "pub const DEFAULT_BASE_PORT_X: u16 = 26_650;")


def _quorum_formula_changed(fixture: Path):
    return _replace_once(
        fixture / "crates/ordering_fast/src/lib.rs",
        "Ok((doubled / 3) + 1)",
        "Ok((doubled / 3) + 2)")


def _static_source_check_removed(fixture: Path):
    return _replace_once(
        fixture / "crates/node/src/transport_protocol.rs",
        "transport listener host `{host}` would expose plaintext unauthenticated traffic;",
        "// (plaintext quote removed by mutation test)")


def _envelope_registry_check_removed(fixture: Path):
    return _replace_once(
        fixture / "crates/node/src/transport_protocol.rs",
        '"transport auth signer `{}` does not match validator registry"',
        '"transport auth signer `{}` does not match registry (mutated)"')


def _inventory_json_mutate(fixture: Path, method: str, key: str,
                           old, new):
    path = fixture / "docs/runbooks/rpc-method-inventory.json"
    doc = json.loads(path.read_text())
    entry = next(e for e in doc["methods"] if e["method"] == method)
    assert entry[key] == old, (
        f"inventory {method}.{key} is {entry[key]!r}, expected {old!r}")
    entry[key] = new
    text = path.read_text()
    path.write_text(json.dumps(doc, indent=2) + "\n")

    def restore():
        path.write_text(text)
    return restore


def _vote_posture_flipped(fixture: Path):
    return _inventory_json_mutate(
        fixture, "fastswap_new_round_vote", "posture",
        "authorized_protocol_mutation_public", "controlled_write_gated")


def _timeout_vote_gate_flipped(fixture: Path):
    return _inventory_json_mutate(
        fixture, "consensus_v2_timeout_vote",
        "requires_finality_submit_switch", True, False)


def _rpc_count_flipped(audit_dir: Path):
    path = audit_dir / "parameters.py"
    text = path.read_text()
    old = '"total_methods": 177,'
    assert text.count(old) == 1, "inventory total line not unique"
    path.write_text(text.replace(old, '"total_methods": 176,', 1))


def _expected_sdk_count_wrong(audit_dir: Path):
    path = audit_dir / "parameters.py"
    text = path.read_text()
    old = '"sdk_method_consts_total": 111,'
    assert text.count(old) == 1, "sdk consts line not unique"
    path.write_text(text.replace(
        old, '"sdk_method_consts_total": 110,', 1))


def main() -> int:
    print("=== mutation tests (broken source must FAIL) ===")
    source = resolve_source()
    fixture = build_fixture(source)
    try:
        if not run_baseline(fixture):
            print("RESULT: FAIL — baseline failed; the fixture is "
                  "incomplete, so no mutation result is meaningful")
            return 1
        results = []
        # Fixture (source) mutations.
        for name, marker, mutate in [
            ("claim_citation_corrupted (DEFAULT_BASE_PORT renamed)",
             "topo/base-port", _claim_citation_corrupted),
            ("quorum_formula_changed ((2n/3)+1 -> +2)",
             "consensus/quorum-formula", _quorum_formula_changed),
            ("static_source_check_removed (plaintext quote deleted)",
             "plaintext/quote", _static_source_check_removed),
            ("vote_posture_flipped (fastswap posture gated)",
             "vote/fastswap-posture", _vote_posture_flipped),
            ("timeout_vote_gate_flipped (finality switch off)",
             "vote/timeout-finality-switch", _timeout_vote_gate_flipped),
            ("envelope_registry_check_removed (registry error renamed)",
             "env/registry-key-check", _envelope_registry_check_removed),
        ]:
            results.append(_test(fixture, name, marker, mutate))
    finally:
        shutil.rmtree(fixture, ignore_errors=True)
    # Harness-table mutations (audit copy, real source).
    for name, marker, mutate in [
        ("rpc_count_flipped (EXPECTED total 177 -> 176)",
         "rpc/inventory-json-total", _rpc_count_flipped),
        ("expected_sdk_count_wrong (EXPECTED sdk consts 111 -> 110)",
         "rpc/sdk-consts-total", _expected_sdk_count_wrong),
    ]:
        results.append(_test_audit_copy(name, marker, mutate))
    print("")
    if all(results):
        print(f"RESULT: all {len(results)} mutations DETECTED")
        return 0
    print(f"RESULT: FAIL — {results.count(False)} of {len(results)} "
          "mutations NOT detected")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
