# Data

## seed.csv

200 synthetic support messages made by `scripts/make_seed_csv.py`. No real customer wrote them.

## ultrafeedback_demo.csv

300 real prompt + answer pairs made by `scripts/make_ultrafeedback_csv.py`, balanced at 100 per label: `helpful`, `partly_helpful`, `unhelpful`.

- **Source:** [openbmb/UltraFeedback](https://huggingface.co/datasets/openbmb/UltraFeedback) on Hugging Face, by OpenBMB. Paper: Cui et al., "UltraFeedback: Boosting Language Models with High-quality Feedback", [arXiv:2310.01377](https://arxiv.org/abs/2310.01377).
- **License:** MIT.
- **How `true_label` was set:** from the dataset's own helpfulness rating (4-5 helpful, 3 partly_helpful, 1-2 unhelpful). Those ratings were given by GPT-4, not by humans, so treat them as a reference, not ground truth.
