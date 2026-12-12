# Held-out evaluation set

Put the real held-out posts in `holdout.jsonl` here (same fields as `holdout_template.jsonl`).
The 52 posts in `data/sample/` were used to tune the rules, so they are a regression check only.
This folder is where accuracy on unseen posts is measured. Protocol: `docs/HOLDOUT_EVALUATION.md`.

`holdout.jsonl` is intentionally not included. It has to be written and labelled by people who have
not seen the rules.
