"""Unit and CLI tests for offline SHA-256 claim ledger verification."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from claim_ledger.ledger import (
    ClaimRecord,
    run_self_test,
    sha256_text,
    verify_claim_against_snapshot,
    verify_ledger_file,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
CLI_ENV = dict(os.environ, PYTHONPATH=str(REPO_ROOT / "src"))


class TestClaimLedger(unittest.TestCase):
    def test_self_test_exercises_all_four_drift_statuses(self) -> None:
        out = run_self_test()
        self.assertEqual(out["self_test"], "PASSED")
        statuses = [check["status"] for check in out["checks"]]
        self.assertEqual(
            statuses,
            ["HELD_UNCHANGED", "HELD_SOURCE_CHANGED", "HELD_WHITESPACE_DRIFT", "QUOTE_DRIFT_DETECTED"],
        )

    def test_verify_claim_detects_whitespace_drift_distinct_from_content_drift(self) -> None:
        base = "Budget section 4: Reserve target is 15 percent."
        rec = ClaimRecord(
            claim_id="C-1",
            statement="Reserve target is 15 percent.",
            source_uri="synthetic://policy",
            exact_quote="Reserve target is 15 percent.",
            valid_from="2026-01-01",
            captured_at="2026-01-02T00:00:00Z",
            snapshot_sha256=sha256_text(base),
        )
        ws = verify_claim_against_snapshot(rec, "Budget section 4: Reserve   target\nis 15 percent.")
        self.assertEqual(ws["status"], "HELD_WHITESPACE_DRIFT")
        self.assertFalse(ws["exact_quote_found"])
        self.assertTrue(ws["normalized_quote_found"])

    def test_verify_cli_returns_zero_on_clean_ledger_and_one_on_drift(self) -> None:
        ok = subprocess.run(
            [
                sys.executable, "-m", "claim_ledger", "verify",
                str(REPO_ROOT / "examples" / "sample_ledger.jsonl"),
                str(REPO_ROOT / "examples" / "sample_snapshot.txt"),
            ],
            env=CLI_ENV, capture_output=True, text=True, check=False,
        )
        self.assertEqual(ok.returncode, 0, ok.stderr)
        payload = json.loads(ok.stdout)
        self.assertEqual(payload["results"][0]["status"], "HELD_UNCHANGED")

        with tempfile.TemporaryDirectory() as tmp:
            drifted_snap = Path(tmp) / "drifted.txt"
            drifted_snap.write_text("Total general fund appropriation is $4,999,999.", encoding="utf-8")
            bad = subprocess.run(
                [
                    sys.executable, "-m", "claim_ledger", "verify",
                    str(REPO_ROOT / "examples" / "sample_ledger.jsonl"),
                    str(drifted_snap),
                ],
                env=CLI_ENV, capture_output=True, text=True, check=False,
            )
            self.assertEqual(bad.returncode, 1)
            bad_payload = json.loads(bad.stdout)
            self.assertEqual(bad_payload["results"][0]["status"], "QUOTE_DRIFT_DETECTED")

    def test_verify_ledger_file_skips_blank_lines(self) -> None:
        results = verify_ledger_file(
            REPO_ROOT / "examples" / "sample_ledger.jsonl",
            REPO_ROOT / "examples" / "sample_snapshot.txt",
        )
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0]["hash_match"])


if __name__ == "__main__":
    unittest.main()
