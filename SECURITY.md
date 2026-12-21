# Security & Polite-Crawling Policy

## Offline & Bounded-Network Design

- `self-test` and `verify` run **100% offline** with zero network calls and zero third-party dependencies.
- `notices` queries only the public NCBI E-utilities summary API (`eutils.ncbi.nlm.nih.gov`) in batches of up to 150 IDs with explicit rate pacing (`>=1.0s` between requests).
- `copies` enforces strict polite-reader guardrails by default:
  - **Fail-closed `robots.txt` check:** Fetches and evaluates `/robots.txt` before every hop; if disallowed or returning HTTP `401`/`403`, skips the URL and logs `"closed to readers"`.
  - **Cross-host alternation & pacing:** Alternates requests across hosts and waits `>=3.0s` between consecutive reads of the same host.
  - **Bounded reads & redirects:** Caps downloads at 5 MB per page, limits redirect chains to 5 hops (re-checking `robots.txt` on every hop), uses a 25-second socket timeout, and never executes JavaScript or bypasses bot/CAPTCHA gates.

## Reporting Issues

To report a security bug or SSRF/redirect-handling edge case, please open a GitHub Security Advisory on this repository.
