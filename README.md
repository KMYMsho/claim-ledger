# claim-ledger

[![CI](https://github.com/KMYMsho/claim-ledger/actions/workflows/ci.yml/badge.svg)](https://github.com/KMYMsho/claim-ledger/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)

A zero-dependency, deterministic Python CLI and library for keeping research notes, technical briefs, and public-records knowledge bases honest over time:

1. **Bi-temporal SHA-256 Claim Verification (`verify` / `self-test`):** Checks verbatim quotes against stored SHA-256 document snapshots completely offline, classifying every claim into `HELD_UNCHANGED`, `HELD_SOURCE_CHANGED`, `HELD_WHITESPACE_DRIFT`, or `QUOTE_DRIFT_DETECTED`.
2. **Scholarly Retraction & Correction Watcher (`notices`):** Extracts PubMed and PubMed Central (PMC) URLs from a JSONL claims file, resolves PMC IDs to PMIDs, and queries the public NCBI E-utilities summary API in 150-record batches to flag `retracted`, `concern`, `corrected`, `updated`, `not found`, or `clear` papers.
3. **Polite Web Page Archiver (`copies`):** Alternates requests across hosts, respects `robots.txt` fail-closed on every redirect hop, detects bot-check and soft-404 pages, saves first copies, and computes both raw-body and visible-text SHA-256 fingerprints so markup-only edits do not trigger false alarms.

## 30-Second Offline Quickstart

Requires Python 3.11+ with zero external dependencies.

```bash
# Install locally (or run directly with PYTHONPATH=src python3 -m claim_ledger ...)
pip install --no-deps .

# 1. Run built-in deterministic verification self-test (offline)
claim-ledger self-test

# 2. Verify a JSONL claim ledger against a local snapshot (offline; exits 1 on QUOTE_DRIFT_DETECTED)
claim-ledger verify examples/sample_ledger.jsonl examples/sample_snapshot.txt
```

### Online Source Watching (PubMed/PMC & Polite Page Archival)

```bash
# Check retraction/concern/erratum standing for all PubMed & PMC citations in a claims file
claim-ledger notices examples/sample_claims.jsonl out/notices

# Save polite, robots.txt-compliant first copies and text fingerprints for non-PubMed web URLs
claim-ledger copies examples/sample_claims.jsonl out/copies
```

Outputs written to `<out_folder>`:
- `paper-standing.jsonl` + `paper-summary.json` (per-paper standing, notice references, and citing claim IDs)
- `page-copies.jsonl` + `page-summary.json` + `pages/` (saved bodies, HTTP statuses, `body_sha256`, and `text_sha256`)

## Claim Record Schema (`verify`)

Each line of a JSONL ledger passed to `claim-ledger verify` is a JSON object matching `ClaimRecord`:

```json
{
  "claim_id": "PUB-001",
  "statement": "General fund appropriation is $4,250,000.",
  "source_uri": "synthetic://municipal-budget-2026-12-01",
  "exact_quote": "Total general fund appropriation is $4,250,000.",
  "valid_from": "2026-12-01",
  "captured_at": "2026-12-16T00:00:00Z",
  "snapshot_sha256": "680f6b40cf8685a249ab0f8642adade7718675eb67b2290c2fc61a6373182d1e"
}
```

| Status | Meaning |
|---|---|
| `HELD_UNCHANGED` | Document SHA-256 matches and exact quote is present |
| `HELD_SOURCE_CHANGED` | Surrounding document changed, but verbatim quote still matches |
| `HELD_WHITESPACE_DRIFT` | Quote matches after whitespace normalization (e.g., line-wrap edits) |
| `QUOTE_DRIFT_DETECTED` | Quote is no longer present in the snapshot (`verify` exits with code `1`) |

## Architecture

```text
src/claim_ledger/
├── __init__.py       Public Python API
├── __main__.py       Unified CLI (self-test, verify, notices, copies)
├── ledger.py         Offline SHA-256 snapshot & verbatim quote-drift core
├── cited_sources.py  URL extractor & PubMed/PMC classifier
├── paper_notices.py  Batched (150-ID) PubMed/PMC retraction/erratum checker
├── page_copies.py    Site-alternating archiver & visible-text fingerprinter
└── network.py        Paced stdlib HTTP client with fail-closed robots.txt
```

Network I/O is isolated behind a two-method dependency-injection seam (`ask_paper_index`, `read_page`), so the entire test suite runs offline in milliseconds with zero network calls.

## Running Tests

```bash
PYTHONPATH=src python3 -B -m unittest discover -s tests -t . -v
```

## Security & Polite-Crawling Guardrails

- Zero third-party packages; zero LLM calls in core verification.
- Fail-closed `robots.txt` evaluation on every redirect hop (max 5 hops), 5 MB body cap, per-host rate pacing (`>=3s`), and NCBI pacing (`>=1s`). See [`SECURITY.md`](SECURITY.md).

## License

MIT — see [`LICENSE`](LICENSE).
