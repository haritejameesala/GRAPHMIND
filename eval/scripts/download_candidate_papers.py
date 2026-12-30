#!/usr/bin/env python3
"""Download candidate arXiv PDFs for local review; PDFs are never committed to Git."""

from __future__ import annotations

import json
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "eval" / "papers.json"
OUTPUT_DIR = ROOT / "data" / "papers"


def main() -> int:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    for paper in manifest["papers"]:
        arxiv_id = paper["arxiv_id"]
        output_path = OUTPUT_DIR / f"{arxiv_id}.pdf"
        if output_path.exists() and output_path.stat().st_size > 0:
            print(f"SKIP {arxiv_id}: already downloaded")
            continue

        url = f"https://arxiv.org/pdf/{arxiv_id}"
        request = Request(
            url, headers={"User-Agent": "GraphMindResearch/0.1 (paper curation)"}
        )
        try:
            with urlopen(request, timeout=45) as response:
                data = response.read(40 * 1024 * 1024 + 1)
        except (HTTPError, URLError, TimeoutError) as exc:
            print(f"ERROR {arxiv_id}: {exc}")
            continue

        if len(data) > 40 * 1024 * 1024 or not data.startswith(b"%PDF-"):
            print(
                f"ERROR {arxiv_id}: response is not a valid PDF within the 40 MiB limit"
            )
            continue

        output_path.write_bytes(data)
        print(f"DOWNLOADED {arxiv_id}: {len(data):,} bytes")
        time.sleep(1)

    print(f"Review downloaded papers in: {OUTPUT_DIR}")
    print(
        "Verify every paper's metadata, PDF page numbering and licence before curation."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
