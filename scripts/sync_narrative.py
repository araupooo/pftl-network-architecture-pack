#!/usr/bin/env python3
"""Re-sync the narrative numbers to the CURRENT run.

Reads outputs/results.json, outputs/selftest.log and
outputs/run_all_console.txt, then updates the volatile numbers in
reports/claim-index.md, reports/inventory.md,
reports/failure-modes.md, reports/gap-analysis.md,
reports/remediation-guide.md, README.md and index.html:

  * the pipeline RESULT counts (checks / self-tests / mutations);
  * the RPC inventory tallies (177 methods and the 8 posture counts);
  * the absence-grep tallies (discovery / scoring / API-key /
    keepalive hits);
  * the structural counts (52 claims, 12 gaps, 8 failure modes,
    8 remediations, 3 UNTESTABLE claims C48, C51, C52);
  * the label distribution (40 MEASURED / 3 COMPUTED-FROM-PUBLISHED /
    4 SECONDARY / 5 UNTESTABLE);
  * the counted surfaces (8 transport topics, 18 transport CLI
    subcommands, 20 tools/ entries, 6 observed validators, quorum 5).

IDEMPOTENCY (the F8 fix, carried over from the ML-DSA, governance,
and ML-KEM packs): every substitution is a REGEX match on the
sentence shape, not a one-shot {{TOKEN}} replacement. The old token
scheme was destructive -- after one sync the tokens were gone, so a
second sync after a fresh run_all.sh could not update the prose and
the narrative went stale. Here each pattern must match EXACTLY ONCE
in its file; if a pattern is missing (because the prose was
reworded without updating this script), sync fails loudly instead
of silently leaving stale numbers. Only the capturing-group spans
(the numbers themselves) are replaced; all other matched text --
including line breaks -- is preserved byte-for-byte, so a sync
with unchanged numbers is a no-op. Patterns are written as
literal sentence templates and converted by _ws(), so a space in
the template matches any whitespace run (a line wrap in the
prose is fine). Run AFTER scripts/run_all.sh produces fresh
outputs; scripts/run_all.sh runs this script itself, before
regenerating the manifests and running the narrative check.

reports/research-report.md is NOT sync-managed: it is the dated
research-first report, written once from the harness run; if the
harness ever changes, a human updates it. scripts/check_narrative.py
still asserts its headline numbers against the outputs.

Usage: python3 scripts/sync_narrative.py   (run from the pack directory)
Writes the patched files (only files whose content changes).
Exit 0 iff every pattern resolved.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True

PACK = Path(__file__).resolve().parent.parent

FAILURES: list[str] = []


def _ws(template: str) -> str:
    """Turn a literal sentence template into a wrap-proof regex.

    Every whitespace run in the template becomes \\s+, so the
    pattern matches whether the prose puts the words on one line
    or wraps them. Regex escapes already in the template (\\(, \\),
    \\., character classes) are untouched: they contain no
    whitespace.
    """
    return re.sub(r"\s+", r"\\s+", template)


def _sub_groups(text: str, template: str, values: list[str],
                where: str) -> str:
    """Replace exactly one regex match's capturing groups.

    The template (via _ws) must contain exactly len(values)
    capturing groups, each matching one synced number. Only the
    group spans are replaced (right to left, so offsets stay
    valid); every other matched character -- including line breaks
    -- is preserved. Fails closed unless the template matches
    exactly once.
    """
    pattern = _ws(template)
    ms = list(re.finditer(pattern, text))
    if len(ms) != 1:
        FAILURES.append(
            f"{where}: pattern matched {len(ms)}x (expected 1): "
            f"{template}")
        return text
    m = ms[0]
    if m.lastindex != len(values):
        FAILURES.append(
            f"{where}: pattern has {m.lastindex} groups, "
            f"got {len(values)} values: {template}")
        return text
    out = text
    for gi, val in reversed(list(enumerate(values, start=1))):
        s, e = m.span(gi)
        out = out[:s] + val + out[e:]
    return out


def _count_headings(path: Path, pattern: str) -> int:
    """Count headings matching the given regex (anchored, one per line).

    The pattern must pin the heading level: the H1 title line
    ("# Failure Modes ...", "# Remediation Guide ...") would
    otherwise match a bare prefix ("F", "R") and inflate the count
    by one -- that bug wrote "9 failure modes / 9 remediations"
    into the narrative before it was caught by check_narrative.py.
    """
    return sum(1 for line in path.read_text().splitlines()
               if re.match(pattern, line))


def _count_claim_rows() -> int:
    index = PACK / "reports" / "claim-index.md"
    return sum(1 for line in index.read_text().splitlines()
               if line.startswith("| C"))


def _untestable_ids() -> list[str]:
    index = PACK / "reports" / "claim-index.md"
    return sorted(set(
        re.findall(r"^\| (C\d\d) \|[^|]*\| UNTESTABLE \|",
                   index.read_text(), re.M)))


def _label_counts() -> dict[str, int]:
    index = PACK / "reports" / "claim-index.md"
    labels = re.findall(
        r"^\| (C\d\d) \|[^|]*\| (MEASURED|COMPUTED-FROM-PUBLISHED|SECONDARY|UNTESTABLE) \|",
        index.read_text(), re.M)
    out: dict[str, int] = {"MEASURED": 0, "COMPUTED-FROM-PUBLISHED": 0,
                           "SECONDARY": 0, "UNTESTABLE": 0}
    for _, label in labels:
        out[label] += 1
    return out


def main() -> int:
    results = json.loads((PACK / "outputs" / "results.json").read_text())
    selftest_log = (PACK / "outputs" / "selftest.log").read_text()
    console = (PACK / "outputs" / "run_all_console.txt").read_text()

    chk = results["checks"]
    rpc = results["rpc"]
    absence = results["absence"]
    agent = results["agent_surfaces"]
    consensus = results["consensus"]
    postures = rpc["postures"]

    m = re.search(r"RESULT: all (\d+) self-tests PASSED", selftest_log)
    if not m:
        print("FAIL: no self-test RESULT line in outputs/selftest.log")
        return 1
    selftest_n = m.group(1)
    m = re.search(r"RESULT: all (\d+) mutations DETECTED", console)
    if not m:
        print("FAIL: no mutation RESULT line in "
              "outputs/run_all_console.txt")
        return 1
    mutation_n = m.group(1)

    n_claims = _count_claim_rows()
    claim_ids = [f"C{i:02d}" for i in range(1, n_claims + 1)]
    untestable = _untestable_ids()
    labels = _label_counts()
    n_gaps = _count_headings(PACK / "reports" / "gap-analysis.md",
                             r"^### G-S\d+")
    n_fail = _count_headings(PACK / "reports" / "failure-modes.md",
                             r"^## F\d+ ")
    n_rem = _count_headings(PACK / "reports" / "remediation-guide.md",
                            r"^## R\d+ ")

    pipeline = [str(chk["passed"]), str(chk["failed"]),
                str(chk["skipped"]), selftest_n, mutation_n]
    rpc_vals = [str(rpc["total_methods"]),
                str(postures["read_only_public"]),
                str(postures["authorized_protocol_mutation_public"]),
                str(postures["controlled_write_gated"]),
                str(postures["owned_lane_gated"]),
                str(postures["privacy_alpha_gated"]),
                str(postures["private_action_gated"]),
                str(postures["operator_or_local_only"]),
                str(postures.get("sdk_only_or_unknown", 0))]
    absence_vals = [str(absence["discovery_hits"]),
                    str(absence["scoring_hits"]),
                    str(absence["apikey_hits"]),
                    str(absence["keepalive_hits"])]
    surfaces_vals = [str(8),  # topic constants, from EXPECTED
                     str(agent["transport_subcommands"]),
                     str(agent["tools_entries"]),
                     str(6),  # observed validators, from EXPECTED
                     str(consensus["quorum_n6"])]

    def sync_file(rel: str, subs: list[tuple[str, list[str]]]) -> None:
        path = PACK / rel
        text = path.read_text()
        new = text
        for template, values in subs:
            new = _sub_groups(new, template, values, rel)
        if new != text:
            path.write_text(new)
            print(f"  synced {rel}")
        else:
            print(f"  unchanged {rel}")

    print("=== sync_narrative.py: re-syncing narrative numbers ===")
    pipeline_t = (r"All (\d+) harness checks PASSED \((\d+) failed, "
                  r"(\d+) skipped\); all (\d+) audit self-tests PASSED; "
                  r"all (\d+) mutation tests DETECTED")
    rpc_t = (r"(\d+) methods in the inventory \((\d+) read-only public, "
             r"(\d+) public protocol mutations, (\d+) controlled-write "
             r"gated, (\d+) owned-lane, (\d+) privacy-alpha, "
             r"(\d+) private-action, (\d+) operator/local-only, "
             r"(\d+) unclassified\)")
    absence_t = (r"(\d+) discovery hits, (\d+) scoring hits, "
                 r"(\d+) API-key hits, (\d+) keepalive hits")
    surfaces_t = (r"(\d+) transport topics, (\d+) transport CLI "
                  r"subcommands, (\d+) tools/ entries, (\d+) observed "
                  r"validators \(quorum (\d+)\)")

    sync_file("reports/claim-index.md", [
        (pipeline_t, pipeline),
        (r"There are (\d+) claims: C01–C(\d+)\.",
         [str(n_claims), claim_ids[-1][1:]]),
        (r"Labels: (\d+) MEASURED, (\d+) COMPUTED-FROM-PUBLISHED, "
         r"(\d+) SECONDARY, (\d+) UNTESTABLE\.",
         [str(labels["MEASURED"]),
          str(labels["COMPUTED-FROM-PUBLISHED"]),
          str(labels["SECONDARY"]), str(labels["UNTESTABLE"])]),
    ])
    sync_file("reports/inventory.md", [
        (pipeline_t, pipeline),
        (rpc_t, rpc_vals),
        (absence_t, absence_vals),
        (r"— (\d+) gaps\.", [str(n_gaps)]),
        (r"— (\d+) failure modes \(F1–F8\)\.", [str(n_fail)]),
        (r"— (\d+) severity-ranked remediations \(R1–R8\)\.",
         [str(n_rem)]),
        (r"(\d+) UNTESTABLE claims \(C48, C51, C52\)",
         [str(len(untestable))]),
    ])
    sync_file("reports/failure-modes.md", [
        (r"There are (\d+) failure modes \(F1–F8\)\.", [str(n_fail)]),
    ])
    sync_file("reports/gap-analysis.md", [
        (r"There are (\d+) gaps \(G-S1–G-S12\)\.", [str(n_gaps)]),
    ])
    sync_file("reports/remediation-guide.md", [
        (pipeline_t, pipeline),
        (r"There are (\d+) severity-ranked remediations \(R1–R8\)\.",
         [str(n_rem)]),
    ])
    sync_file("README.md", [
        (pipeline_t, pipeline),
        (rpc_t, rpc_vals),
        (absence_t, absence_vals),
        (r"(\d+) gaps, (\d+) failure modes, (\d+) severity-ranked "
         r"remediations",
         [str(n_gaps), str(n_fail), str(n_rem)]),
        (r"(\d+) UNTESTABLE claims \(C48, C51, C52\)",
         [str(len(untestable))]),
    ])
    sync_file("index.html", [
        (pipeline_t, pipeline),
        (rpc_t, rpc_vals),
        (absence_t, absence_vals),
        (surfaces_t, surfaces_vals),
        (r"\((\d+) gaps\)", [str(n_gaps)]),
        (r"\((\d+) failure modes\)", [str(n_fail)]),
        (r"\((\d+) severity-ranked remediations\)", [str(n_rem)]),
        (r"(\d+) UNTESTABLE claims \(C48, C51, C52\)",
         [str(len(untestable))]),
    ])

    if FAILURES:
        print(f"FAIL: sync_narrative.py: {len(FAILURES)} pattern(s) "
              f"did not resolve")
        for f in FAILURES:
            print(f"  FAIL {f}")
        return 1
    print("OK: narrative numbers re-synced to this run's outputs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
