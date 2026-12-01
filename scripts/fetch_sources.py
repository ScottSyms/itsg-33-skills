#!/usr/bin/env python3
"""Fetch upstream sources into data/raw/.

- ITSP.10.033 catalogue: one HTML page per control family (cyber.gc.ca)
- ITSP.10.033-01 Medium profile: single HTML page (cyber.gc.ca)
- NIST SP 800-53A Rev 5 assessment objectives (OSCAL JSON) - stand-in for the
  unpublished ITSP.10.033-02.

Pages are cached; re-run with --refresh to re-download.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
HTML_DIR = RAW / "html"

BASE = "https://www.cyber.gc.ca/en/guidance/cyber-security-privacy-risk-management"
FAMILY_SLUGS = [
    "access-control", "awareness-training", "audit-accountability",
    "assessment-authorization-monitoring", "configuration-management",
    "contingency-planning", "identification-authentication", "incident-response",
    "maintenance", "media-protection", "physical-environmental-protection",
    "planning", "program-management", "personnel-security",
    "personal-information-handling-transparency", "risk-assessment",
    "system-services-acquisition", "system-communications-protection",
    "system-information-integrity", "supply-chain-risk-management",
]
PROFILE_SLUG = "suggested-organizational-security-privacy-control-activity-profile-medium-impact-itsp10033-01"
NIST_53A_URL = (
    "https://raw.githubusercontent.com/usnistgov/oscal-content/main/nist.gov/"
    "SP800-53/rev5/json/NIST_SP-800-53_rev5_catalog.json"
)
# The rev5 catalog JSON embeds the 800-53A assessment objectives & methods
# (parts named 'assessment-objective' / 'assessment-method').

UA = "itsp-control-suite/0.1 (+local catalogue builder)"


def sources() -> list[tuple[str, str, Path]]:
    out = [(f"family:{s}", f"{BASE}/itsp10033/{s}", HTML_DIR / f"{s}.html") for s in FAMILY_SLUGS]
    out.append(("profile:medium", f"{BASE}/{PROFILE_SLUG}", HTML_DIR / "profile-medium.html"))
    out.append(("nist:800-53a", NIST_53A_URL, RAW / "nist-800-53-rev5.json"))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--refresh", action="store_true", help="re-download cached files")
    ap.add_argument("--delay", type=float, default=1.0, help="seconds between requests")
    args = ap.parse_args()

    HTML_DIR.mkdir(parents=True, exist_ok=True)
    manifest: dict = {"fetched_at": datetime.now(timezone.utc).isoformat(), "files": {}}
    with httpx.Client(headers={"User-Agent": UA}, follow_redirects=True, timeout=60) as client:
        for key, url, path in sources():
            if path.exists() and not args.refresh:
                print(f"cached  {key}", file=sys.stderr)
            else:
                r = client.get(url)
                r.raise_for_status()
                path.write_bytes(r.content)
                print(f"fetched {key} ({len(r.content)//1024} KiB)", file=sys.stderr)
                time.sleep(args.delay)
            manifest["files"][key] = {
                "url": url,
                "path": str(path.relative_to(ROOT)),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
    (RAW / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(f"wrote {RAW / 'manifest.json'}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
