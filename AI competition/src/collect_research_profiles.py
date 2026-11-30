"""Fetch one allowlisted public faculty page; never send school records online."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.research_fit import OFFICIAL_URL, parse_faculty


def collect(destination, cached_html=None):
    if cached_html:
        html = cached_html.read_text(encoding="utf-8")
    else:
        response = httpx.get(OFFICIAL_URL, timeout=40, follow_redirects=False,
                             headers={"User-Agent": "NCU-course-evidence-research/0.1 (public faculty page only)"})
        response.raise_for_status()
        html = response.content.decode("utf-8")
    now = datetime.now(timezone.utc).isoformat()
    snapshot = parse_faculty(html, now)
    snapshot["collection_mode"] = "cached_html_parse" if cached_html else "official_http_fetch"
    # An offline parse date is not falsely presented as the original HTTP time.
    if cached_html:
        snapshot["collected_at"] = None
        for profile in snapshot["profiles"]:
            profile["collected_at"] = None
        snapshot["parsed_at"] = now
    destination.mkdir(parents=True, exist_ok=True)
    for name, content in [("ncu_faculty.html", html), ("profiles.json", json.dumps(snapshot, ensure_ascii=False, indent=2))]:
        path = destination / name
        path.with_suffix(path.suffix + ".tmp").write_text(content, encoding="utf-8")
        path.with_suffix(path.suffix + ".tmp").replace(path)
    print(json.dumps({"profiles": len(snapshot["profiles"]),
                      "with_research": sum(bool(p["research_raw"]) for p in snapshot["profiles"]),
                      "source_url": OFFICIAL_URL}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "outputs/research_profiles")
    parser.add_argument("--cached-html", type=Path)
    args = parser.parse_args()
    collect(args.output_dir, args.cached_html)
