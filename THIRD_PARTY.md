# Third-party material

| What | Where | License |
|---|---|---|
| Max-of-4 and Max-of-10 transformer weights from Gross et al., "Compact Proofs of Model Performance via Mechanistic Interpretability" (arXiv:2406.11779) | `models/maxofk/` Downloaded from the paper's public Weights & Biases runs. The authors' code is MIT, Copyright (c) 2024 Jason Gross; no separate license is stated for the weights. See `models/maxofk/LICENSE`. |
| Mathlib (fetched by Lake when the Lean training ground is set up; not included) | `lean/` dependency | Apache 2.0 |
| Cost of computing over time, derived from Wikipedia's FLOPS article (https://en.wikipedia.org/wiki/FLOPS), table of the lowest cost per GFLOPS | `timelines/price-performance.json` | CC BY-SA 4.0 (this derived file is shared under the same license) |
| Portraits from Wikimedia Commons, cropped to a square; author, source and license of each in `credits.json` | `site/media/heads/` | CC0, CC BY or CC BY-SA, as listed per file |

Two optional theaters read other projects at run time; nothing from them is included here:

- **Treaty wargames** read AI Race's Verified Race engine (`sources/race_env.py`) from a local
  checkout set in `rfd.local.json` or `RFD_AIRACE`.
- **Who believes what** and the **intelligence desk** read the Futuras map of views
  (`lib/views.json`, `lib/views.ts`) from a checkout set in `rfd.local.json` or `RFD_FUTURAS`.
