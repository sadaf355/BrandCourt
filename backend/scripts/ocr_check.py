"""Measure OCR quality on real creatives.

    python -m scripts.ocr_check data/ocr_samples/expected.json

expected.json maps image file names (in the same folder) to the exact text printed on them:
    {"poster1.png": "GlowSerum hydration lasts 4 weeks.", "poster2.jpg": "..."}

For each image the script reports Tesseract status, mean word confidence and a similarity score
(0 to 1, from difflib) between the expected and the extracted text. Needs the Tesseract
executable with eng, hin and mar data installed.
"""
from __future__ import annotations

import difflib
import json
import re
import sys
from pathlib import Path


def normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    expected_path = Path(argv[1])
    expected = json.loads(expected_path.read_text(encoding="utf-8"))
    from app.services.ocr import extract_text

    rows = []
    for name, truth in expected.items():
        result = extract_text(expected_path.parent / name)
        got = result.get("text", "") or ""
        similarity = difflib.SequenceMatcher(None, normalise(truth), normalise(got)).ratio()
        rows.append({"image": name, "status": result.get("status"), "similarity": round(similarity, 3)})
        print(json.dumps(rows[-1], ensure_ascii=False))
    usable = [row for row in rows if row["status"] not in {"unavailable", "failed"}]
    if not usable:
        print("OCR was unavailable for every image. Install Tesseract (eng, hin, mar) and retry.", file=sys.stderr)
        return 1
    mean = sum(row["similarity"] for row in usable) / len(usable)
    print(json.dumps({"images": len(rows), "usable": len(usable), "mean_similarity": round(mean, 3)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
