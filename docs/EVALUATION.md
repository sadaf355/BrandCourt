# Evaluation & Known Limits

## Regression Check (52-Post Sample)

The repository includes a 52-case GlowSerum sample set (`data/sample/glowserum_40_posts.jsonl` plus seeded/test cases) used as a **regression check** via `backend/scripts/evaluate_api.py` and `backend/scripts/score_eval.py`.

> **Important**: Because rules and claim-policy patterns were tuned alongside this sample set, it measures **regression stability**, not held-out generalization accuracy.

## Source Grounding Measures

`score_eval.py` reports two source-grounding metrics:
- **Strict**: findings backed by an approved fact or confirmed brand rule.
- **Grounded**: findings backed by a fact, rule, policy-pack code, or term list.

By design (`backend/app/services/source_guard.py`), any error-level finding lacking a cited source is converted to `needs_human_review` rather than emitted as an ungrounded error.

## Known Limits

- **No GPU / LLM on free hosting**: The live demo runs `MODEL_MODE=deterministic` (code-first rules, unit/date comparisons, and policy packs).
- **OCR**: Image text extraction requires Tesseract installed locally; when unavailable, image checks report `unavailable` and route to human review rather than failing silently.
- **Held-out evaluation**: Independent held-out precision/recall/F1 numbers are not published until an unseeing third-party dataset is scored.
