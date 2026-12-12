# Held-out evaluation, model paths and OCR

The 52 posts in `data/sample/` were used to tune the rules. They are a regression check, not an accuracy
measurement. This document is the protocol for measuring accuracy honestly.

## 1. Build the held-out set

1. Ask two or three people who have not seen the rules to write 100 to 150 new posts for the fictional
   GlowSerum brand: clean posts, wrong numbers, expired offers, superlatives, cure or guarantee wording,
   missing disclosures, Hinglish, Hindi and Marathi, and tricky near-misses that should pass.
2. Have a different person label each post with `expected_findings` (same label names as `data/sample/`).
   The person who wrote the rules must not label.
3. Save as `data/holdout/holdout.jsonl` using the fields in `data/holdout/holdout_template.jsonl`.
4. Freeze the rules, commit `data/holdout/FREEZE.json`, and do not edit rule files again until you publish:
   `cd backend && python -m scripts.freeze_rules freeze`

## 2. Run and score

Create the holdout posts in a workspace (the evaluator expects each post's title to match its `title` field),
then:

```bash
cd backend
python -m scripts.freeze_rules verify
python -m scripts.evaluate_api --token "$TOKEN" --variant code_rules_only --gold ../data/holdout/holdout.jsonl --out ../data/holdout/code_only.jsonl
python -m scripts.score_eval --gold ../data/holdout/holdout.jsonl --code-only ../data/holdout/code_only.jsonl --out ../data/holdout/scores.json
```

Publish precision, recall and F1 per label and per language in `docs/EVALUATION.md`, including the poor ones.
The scorer also reports `share_error_findings_with_valid_source` (approved fact or active rule only) and
`share_error_findings_grounded` (also policy pack and term list). With the source guard the grounded share
should be 1.0 for claim findings; if it is not, that is a bug to fix before publishing.

## 3. Model paths (Ollama or a hosted endpoint)

1. Install Ollama and pull `llama3.2:3b` and `nomic-embed-text`, or set `EMBEDDING_PROVIDER=openai` with
   `EMBEDDING_API_BASE_URL`, `EMBEDDING_API_KEY` and `EMBEDDING_API_MODEL` for a hosted multilingual
   embedding model. Inputs are masked before they leave the server; confirm that is acceptable for your data.
2. Switch the workspace to model mode in Settings, then run the other variants with `scripts.evaluate_api`
   (`retrieval_and_nli`, `full_pipeline`) against both the 52-post set and the held-out set.
3. Compare the three variants. If a model path does not beat code-only on the held-out set, say so.

Switching embedding models changes vector sizes. Vectors of different sizes are never compared (they score 0),
so re-run a review after changing the provider.

## 4. OCR on real creatives

1. Install Tesseract with `eng`, `hin` and `mar` data (the Docker image already does).
2. Put 10 to 20 real posters in a folder with an `expected.json` mapping file name to the exact printed text.
3. `cd backend && python -m scripts.ocr_check ../data/ocr_samples/expected.json`
4. Record the mean similarity per language in `docs/EVALUATION.md`.
