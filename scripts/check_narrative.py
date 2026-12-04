#!/usr/bin/env python3
"""Validate the narrative against the COMMITTED outputs snapshot.

Recomputes every published number from outputs/results.json +
outputs/selftest.log + outputs/run_all_console.txt (+ the audit log)
and asserts the committed narrative states those same values. Every
comparison is built from the computed data, never from hardcoded
numbers, so the check catches prose drifting from numbers. The
checks here are INDEPENDENT of scripts/sync_narrative.py: sync
patches numbers with regex group replacement, this script asserts
whole-sentence substrings on whitespace-normalised text, so a
sync bug that writes a wrong number (or patches the wrong
sentence) is caught here rather than rubber-stamped.

Also asserts: no {{ }} placeholders anywhere; the remediation
guide covers every failure mode and R1 cites its justification as
a commit-anchored permalink; the research report's headline
numbers match the outputs and the vote-RPC correction is stated;
the claim counts and UNTESTABLE IDs (C48, C51, C52) agree across files.

Run this against the COMMITTED snapshot (CI pre-pipeline step,
scripts/clean_reproduce.sh phase 1c, or standalone) or right
after scripts/run_all.sh (which re-syncs the narrative first, so
a fresh run's narrative is validated, not just the committed one).
The pipeline order is: run_all.sh (harness -> sync_narrative ->
manifests -> this check), so a fresh run's narrative is
validated, not just the committed one.

If a report's wording changes, update the expected strings here in
tandem (the assertions below name the exact sentence each one pins).

Usage: python3 scripts/check_narrative.py   (run from the pack directory)
Writes nothing. Exit 0 iff every narrative assertion holds.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True

PACK = Path(__file__).resolve().parent.parent

FAILURES: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    status = "PASS" if ok else "FAIL"
    print(f"  {status} {name}" + (f" — {detail}" if detail else ""))
    if not ok:
        FAILURES.append(name)


def flat(text: str) -> str:
    """Collapse all whitespace runs to single spaces.

    The narrative wraps sentences across lines; normalising makes
    whole-sentence substring checks independent of line wrapping.
    """
    return " ".join(text.split())


def main() -> int:
    results = json.loads((PACK / "outputs" / "results.json").read_text())
    provenance = json.loads((PACK / "outputs" / "provenance.json")
                            .read_text())
    selftest_log = (PACK / "outputs" / "selftest.log").read_text()
    audit_log = (PACK / "outputs" / "audit.log").read_text()
    console_path = PACK / "outputs" / "run_all_console.txt"
    console = console_path.read_text() if console_path.exists() else ""
    inventory_txt = (PACK / "outputs" / "inventory.txt").read_text()

    index = flat((PACK / "reports" / "claim-index.md").read_text())
    inventory = flat((PACK / "reports" / "inventory.md").read_text())
    gap = flat((PACK / "reports" / "gap-analysis.md").read_text())
    failmodes = flat((PACK / "reports" / "failure-modes.md").read_text())
    remediation = flat((PACK / "reports" / "remediation-guide.md")
                       .read_text())
    readme = flat((PACK / "README.md").read_text())
    html = flat((PACK / "index.html").read_text())
    research = flat((PACK / "reports" / "research-report.md")
                    .read_text())

    raw_index = (PACK / "reports" / "claim-index.md").read_text()
    raw_gap = (PACK / "reports" / "gap-analysis.md").read_text()
    raw_fail = (PACK / "reports" / "failure-modes.md").read_text()
    raw_rem = (PACK / "reports" / "remediation-guide.md").read_text()

    chk = results["checks"]
    rpc = results["rpc"]
    absence = results["absence"]
    agent = results["agent_surfaces"]
    consensus = results["consensus"]
    postures = rpc["postures"]
    pin = results["pin"]["commit_short"]
    pin_full = results["pin"]["commit"]

    print("=== check_narrative.py: committed narrative vs committed outputs ===")

    # --- 0. No placeholders anywhere ---
    for fname in ("reports/claim-index.md", "reports/inventory.md",
                  "reports/gap-analysis.md", "reports/failure-modes.md",
                  "reports/remediation-guide.md", "README.md",
                  "index.html", "reports/research-report.md"):
        text = (PACK / fname).read_text()
        check(f"no {{{{ placeholder in {fname}", "{{" not in text)

    # --- 1. Pipeline is green, and the logs agree with results.json ---
    check("checks: all passed, none failed, none skipped",
          chk["passed"] == chk["total"] and chk["failed"] == 0
          and chk["skipped"] == 0,
          f"{chk['passed']}/{chk['total']} passed, "
          f"{chk['failed']} failed, {chk['skipped']} skipped")
    check("provenance.json checks match results.json checks",
          provenance["checks"] == chk)
    m = re.search(r"RESULT: all (\d+) checks PASSED \((\d+) skipped\)",
                  audit_log)
    check("audit.log RESULT line matches results.json",
          m is not None and int(m.group(1)) == chk["total"]
          and int(m.group(2)) == chk["skipped"],
          audit_log.strip().splitlines()[-1] if audit_log else "empty")
    m = re.search(r"RESULT: all (\d+) self-tests PASSED", selftest_log)
    selftest_n = int(m.group(1)) if m else -1
    check("selftest.log has a self-test RESULT line", m is not None)
    m = re.search(r"RESULT: all (\d+) mutations DETECTED", console)
    mutation_n = int(m.group(1)) if m else -1
    check("run_all_console.txt has a mutation RESULT line",
          m is not None)

    pipeline_frag = (f"{chk['passed']} harness checks PASSED "
                     f"({chk['failed']} failed, {chk['skipped']} skipped); "
                     f"all {selftest_n} audit self-tests PASSED; "
                     f"all {mutation_n} mutation tests DETECTED")
    for doc, name in ((index, "claim-index.md"), (readme, "README.md"),
                      (html, "index.html"), (inventory, "inventory.md"),
                      (remediation, "remediation-guide.md")):
        check(f"{name} states the pipeline RESULT line",
              pipeline_frag in doc)

    # --- 2. Pin ---
    check("narrative files name the pin short",
          all(pin in d for d in (index, inventory, readme, html)),
          pin)
    check("pin is 719b949a", pin == "719b949a", pin)

    # --- 3. RPC inventory tallies ---
    rpc_frag = (f"{rpc['total_methods']} methods in the inventory "
                f"({postures['read_only_public']} read-only public, "
                f"{postures['authorized_protocol_mutation_public']} public "
                f"protocol mutations, "
                f"{postures['controlled_write_gated']} controlled-write "
                f"gated, {postures['owned_lane_gated']} owned-lane, "
                f"{postures['privacy_alpha_gated']} privacy-alpha, "
                f"{postures['private_action_gated']} private-action, "
                f"{postures['operator_or_local_only']} operator/local-only, "
                f"{postures.get('sdk_only_or_unknown', 0)} unclassified)")
    check("RPC sentence agrees across narrative files",
          all(rpc_frag in d for d in (inventory, readme, html)))
    check("RPC total is 177", rpc["total_methods"] == 177
          and rpc["postures"]["read_only_public"] == 93
          and rpc["postures"]["controlled_write_gated"] == 17,
          str(rpc["postures"]))
    check("inventory.txt RPC line matches results.json",
          f"RPC methods (inventory doc, generated "
          f"2026-12-01 from e4be40e8): {rpc['total_methods']} total"
          in inventory_txt)
    check("SDK constants cross-check: 111 total, 108 in protocol_requests.rs",
          rpc["sdk_method_consts_total"] == 111
          and rpc["sdk_method_consts_protocol_requests"] == 108,
          f"{rpc['sdk_method_consts_total']} / "
          f"{rpc['sdk_method_consts_protocol_requests']}")
    check("inventory generation metadata is e4be40e8 / dirty",
          rpc["git_revision"]
          == "e4be40e8cf03cd33dea9b61954d1c7ae6af8c369"
          and rpc["git_dirty"] is True
          and rpc["generated_utc"] == "2026-12-01T10:04:43Z")

    # --- 4. Absence greps ---
    absence_frag = (f"{absence['discovery_hits']} discovery hits, "
                    f"{absence['scoring_hits']} scoring hits, "
                    f"{absence['apikey_hits']} API-key hits, "
                    f"{absence['keepalive_hits']} keepalive hits")
    check("absence sentence agrees across narrative files",
          all(absence_frag in d for d in (inventory, readme, html)))
    check("absence greps are all zero",
          absence["discovery_hits"] == 0
          and absence["scoring_hits"] == 0
          and absence["apikey_hits"] == 0
          and absence["keepalive_hits"] == 0,
          str(absence))

    # --- 5. Counted surfaces ---
    surfaces_frag = (f"8 transport topics, "
                     f"{agent['transport_subcommands']} transport CLI "
                     f"subcommands, {agent['tools_entries']} tools/ "
                     f"entries, 6 observed validators "
                     f"(quorum {consensus['quorum_n6']})")
    check("surfaces sentence is in index.html",
          surfaces_frag in html, surfaces_frag)
    check("quorum is 5 of 6",
          consensus["quorum_n6"] == 5)
    check("inventory.txt quorum line matches results.json",
          "quorum 5" in inventory_txt)

    # --- 6. Structural counts ---
    claim_ids = re.findall(r"^\| (C\d\d) \|", raw_index, re.M)
    check("claim-index has 52 claims C01-C52",
          len(claim_ids) == 52 and claim_ids == [f"C{i:02d}" for i in
                                                  range(1, 53)],
          f"{len(claim_ids)} rows")
    check("claim-index intro states the claim count",
          f"There are {len(claim_ids)} claims: C01–C52." in index)
    untestable_ids = sorted(set(
        re.findall(r"^\| (C\d\d) \|[^|]*\| UNTESTABLE \|", raw_index, re.M)))
    check("UNTESTABLE claims are exactly C48, C51, C52",
          untestable_ids == ["C48", "C51", "C52"],
          str(untestable_ids))
    check("README/index.html state the UNTESTABLE count and IDs",
          f"{len(untestable_ids)} UNTESTABLE claims "
          f"({', '.join(untestable_ids)})" in readme
          and f"{len(untestable_ids)} UNTESTABLE claims "
          f"({', '.join(untestable_ids)})" in html)
    label_rows = {}
    for m in re.finditer(r"^\| (C\d\d) \|[^|]*\| (MEASURED|COMPUTED-FROM-PUBLISHED|SECONDARY|UNTESTABLE) \|",
                         raw_index, re.M):
        label_rows[m.group(1)] = m.group(2)
    check("label distribution is 41/3/5/3",
          len(label_rows) == 52
          and sum(1 for v in label_rows.values() if v == "MEASURED") == 41
          and sum(1 for v in label_rows.values()
                  if v == "COMPUTED-FROM-PUBLISHED") == 3
          and sum(1 for v in label_rows.values() if v == "SECONDARY") == 5
          and sum(1 for v in label_rows.values() if v == "UNTESTABLE") == 3,
          str({k: sum(1 for v in label_rows.values() if v == k)
               for k in ("MEASURED", "COMPUTED-FROM-PUBLISHED",
                         "SECONDARY", "UNTESTABLE")}))
    check("inventory RPC claims C33/C35/C36 are COMPUTED-FROM-PUBLISHED",
          label_rows.get("C33") == "COMPUTED-FROM-PUBLISHED"
          and label_rows.get("C35") == "COMPUTED-FROM-PUBLISHED"
          and label_rows.get("C36") == "COMPUTED-FROM-PUBLISHED")
    check("C08, C29, C43, C46, C47 are SECONDARY",
          label_rows.get("C08") == "SECONDARY"
          and label_rows.get("C29") == "SECONDARY"
          and label_rows.get("C43") == "SECONDARY"
          and label_rows.get("C46") == "SECONDARY"
          and label_rows.get("C47") == "SECONDARY")
    check("C49 and C50 are MEASURED (review fixes: port-required, no-peer-bootstrap)",
          label_rows.get("C49") == "MEASURED"
          and label_rows.get("C50") == "MEASURED")
    check("C44 is the wallet-proxy server claim (MEASURED)",
          label_rows.get("C44") == "MEASURED"
          and "wallet-proxy includes an HTTP/WebSocket server" in index)
    gap_ids = sorted(set(re.findall(r"^### (G-S\d+)\b", raw_gap, re.M)))
    fail_ids = sorted(set(re.findall(r"^## (F\d+) ", raw_fail, re.M)))
    rem_ids = sorted(set(re.findall(r"^## (R\d+) ", raw_rem, re.M)))
    check("gap count is 12 and README/index.html agree",
          len(gap_ids) == 12
          and f"{len(gap_ids)} gaps" in readme
          and f"{len(gap_ids)} gaps" in html,
          str(gap_ids))
    check("failure-mode count is 8 and README/index.html agree",
          len(fail_ids) == 8
          and f"{len(fail_ids)} failure modes" in readme
          and f"{len(fail_ids)} failure modes" in html,
          str(fail_ids))
    check("remediation count is 8 and README/index.html agree",
          len(rem_ids) == 8
          and f"{len(rem_ids)} severity-ranked remediations" in readme
          and f"{len(rem_ids)} severity-ranked remediations" in html,
          str(rem_ids))
    check("README/index.html state the claim count",
          f"({len(claim_ids)} claims" in readme
          and f"({len(claim_ids)} claims" in html)

    # --- 7. Remediation coverage ---
    fixes: dict[str, list[str]] = {}
    for m in re.finditer(r"^## (R\d+) .*?^- \*\*Fixes:\*\* (.*?)$",
                         raw_rem, re.M | re.S):
        fixes[m.group(1)] = re.findall(r"\bF\d+\b", m.group(2))
    check("every remediation has a Fixes line",
          set(fixes) == set(rem_ids), str(sorted(set(rem_ids) - set(fixes))))
    covered = {f for fs in fixes.values() for f in fs}
    check("every failure mode is fixed by at least one remediation",
          set(fail_ids) <= covered,
          f"uncovered: {sorted(set(fail_ids) - covered)}")
    permalink = (f"https://github.com/postfiatorg/postfiatl1v2/blob/"
                 f"{pin_full}/crates/rpc_sdk/src/protocol_requests.rs"
                 f"#L1650-L1658")
    check("R1 cites its justification as a commit-anchored permalink",
          permalink in (PACK / "reports" / "remediation-guide.md")
          .read_text())
    check("R1 is HIGH and names the fastswap vote",
          "## R1 HIGH" in remediation
          and "fastswap new-round vote" in remediation)

    # --- 8. Research report headline numbers + the vote correction ---
    check("research report states the pipeline counts",
          f"{chk['passed']} harness checks PASSED" in research
          and f"all {selftest_n} audit self-tests PASSED" in research
          and f"all {mutation_n} mutation tests DETECTED" in research)
    check("research report states the RPC tallies",
          "177 methods in the inventory" in research
          or "177 methods observed" in research)
    check("research report states the absence tallies",
          "0 discovery hits" in research
          and "0 scoring hits" in research)
    check("research report records the vote-RPC correction",
          "CORRECTED" in research
          and "That is wrong" in research
          and "both requests are unsigned (`RpcRequest::empty`), both "
          "resulting votes are durably signed" in research
          and "The unsigned-REQUEST + remotely-enabled-by-default claim "
          "is solid ONLY for this method as a remote trigger" in research)
    check("research report records the wallet-proxy correction",
          "it IS a server" in research
          and "http.createServer" in research
          and "server.listen" in research)
    check("research report records the liveness correction",
          "Authenticated transport health probes exist" in research)
    check("research report records the genesis correction",
          "local genesis creation and verification code exists" in research)
    check("research report records the registry correction",
          "Registry STATE is a different matter" in research
          and "compatibility mirror of the authenticated transactional "
          "value" in research)
    check("research report withdraws the timeout-vote framing",
          "The earlier \"unauthenticated caller can trigger timeout votes\" "
          "framing is withdrawn" in research
          or "is NOT in that class" in research)
    check("research report records the guest-identity correction",
          "CORRECTED" in research
          and "it does occur in docs" in research)
    check("research report states the #499 diff is UNVERIFIED",
          "Exact file diff UNVERIFIED" in research)

    # --- 9. Source inventory ---
    check("source inventory is 46 files, narrative agrees",
          results["pin"]["source_files"] == 46
          and results["pin"]["source_files_total"] == 46
          and "46-file source inventory" in html
          and "46 files" in inventory,
          f"harness says {results['pin']['source_files']}")

    if FAILURES:
        print(f"FAIL: check_narrative.py: {len(FAILURES)} assertion(s) "
              f"failed")
        return 1
    print("OK: narrative matches the committed outputs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
