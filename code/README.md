# Code — How Bayesian Thinking Changes Product Strategy

Runnable demo using **real vault data**:

| Source | Path in vault |
|--------|----------------|
| Slack iOS app reviews | `product_institute/project4/app_review_intelligence/data/sample/slack_reviews.csv` |
| PostHog + LangChain releases | `product_institute/project1/github_product_signals/data/raw/*/releases.json` |

## Run

```bash
cd product_management
pip install -r requirements.txt
python bayesian-thinking-changes-product-strategy/code/bayesian_update_demo.py
```

## What it shows

1. **Priors matter** — the same 20% high-rating rate is neutral under a 20% prior but a warning under a 60% prior.
2. **Competitive updates** — enterprise-themed release titles shift belief only relative to what you expected first.
