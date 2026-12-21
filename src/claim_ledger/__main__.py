"""Unified command-line interface for claim-ledger (offline quote-drift verification and scholarly source watching)."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Callable, Sequence

from claim_ledger.cited_sources import cited_sources
from claim_ledger.ledger import run_self_test, verify_ledger_file
from claim_ledger.page_copies import save_first_copies
from claim_ledger.paper_notices import check_papers


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="claim-ledger",
        description="Deterministic SHA-256 claim quote-drift verifier and scholarly source-rot watcher.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("self-test", help="Run built-in deterministic verification self-test (offline).")

    p_verify = sub.add_parser("verify", help="Verify JSONL claim records against a local text snapshot (offline).")
    p_verify.add_argument("ledger_file", type=Path, help="Path to JSONL file of ClaimRecord entries.")
    p_verify.add_argument("snapshot_file", type=Path, help="Path to current text snapshot file.")

    p_notices = sub.add_parser("notices", help="Check PubMed/PMC retraction, concern, erratum, and update notices.")
    p_notices.add_argument("claims_file", type=Path, help="Path to JSONL claims file containing source URLs.")
    p_notices.add_argument("out_folder", type=Path, help="Output directory for paper-standing.jsonl and paper-summary.json.")

    p_copies = sub.add_parser("copies", help="Politely archive first copies and SHA-256 fingerprints of cited web pages.")
    p_copies.add_argument("claims_file", type=Path, help="Path to JSONL claims file containing source URLs.")
    p_copies.add_argument("out_folder", type=Path, help="Output directory for pages/, page-copies.jsonl, and page-summary.json.")

    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    network=None,
    report: Callable[[str], None] = print,
) -> int:
    args = _build_parser().parse_args(argv)

    if args.command == "self-test":
        payload = run_self_test()
        report(json.dumps(payload, indent=2))
        return 0

    if args.command == "verify":
        results = verify_ledger_file(args.ledger_file, args.snapshot_file)
        report(json.dumps({"results": results}, indent=2))
        has_drift = any(r["status"] == "QUOTE_DRIFT_DETECTED" for r in results)
        return 1 if has_drift else 0

    if network is None:
        from claim_ledger.network import PublicNetwork
        network = PublicNetwork()

    sources = cited_sources(args.claims_file.read_text(encoding="utf-8"))
    args.out_folder.mkdir(parents=True, exist_ok=True)

    if args.command == "notices":
        _write_paper_notices(sources, network, args.out_folder, report)
    else:
        _write_page_copies(sources, network, args.out_folder, report)
    return 0


def _write_paper_notices(sources, network, out_folder: Path, report: Callable[[str], None]) -> None:
    check = check_papers(sources, network.ask_paper_index)
    summary = {
        "papers": len(check.rows),
        "standing": dict(Counter(row["standing"] for row in check.rows)),
        "reference_kinds": dict(check.reference_kinds),
    }
    _write_rows(out_folder / "paper-standing.jsonl", check.rows)
    _write_summary(out_folder / "paper-summary.json", summary)
    report(f"papers checked: {summary['papers']} | standing: {summary['standing']}")


def _write_page_copies(sources, network, out_folder: Path, report: Callable[[str], None]) -> None:
    read_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    copies = save_first_copies(sources, network.read_page, out_folder, read_at)
    summary = {"pages": len(copies), "outcome": dict(Counter(row["outcome"] for row in copies))}
    _write_rows(out_folder / "page-copies.jsonl", copies)
    _write_summary(out_folder / "page-summary.json", summary)
    report(f"pages read: {summary['pages']} | outcome: {summary['outcome']}")


def _write_rows(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def _write_summary(path: Path, summary: dict) -> None:
    path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
