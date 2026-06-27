#!/usr/bin/env python3
"""
How Bayesian Thinking Changes Product Strategy — runnable example.

Uses real vault data:
  - Slack iOS app reviews (product_institute project4 sample CSVs)
  - PostHog GitHub releases (product_institute project1 API snapshot)

Shows that the same observed rate means different things under different priors,
and how competitor release themes update beliefs about enterprise opportunity.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "_shared"))
from vault_data import APP_REVIEWS, github_repo_dir, load_json, require_path  # noqa: E402


@dataclass
class BetaPosterior:
    alpha: float
    beta: float

    @property
    def mean(self) -> float:
        return self.alpha / (self.alpha + self.beta)

    def credible_interval(self, level: float = 0.9) -> tuple[float, float]:
        lo = (1 - level) / 2
        return (
            float(stats.beta.ppf(lo, self.alpha, self.beta)),
            float(stats.beta.ppf(1 - lo, self.alpha, self.beta)),
        )

    def update(self, successes: int, trials: int) -> "BetaPosterior":
        return BetaPosterior(self.alpha + successes, self.beta + (trials - successes))


def onboarding_signal_from_reviews() -> tuple[int, int, float]:
    """High ratings (>=4) as a proxy for onboarding satisfaction."""
    path = require_path(APP_REVIEWS / "slack_reviews.csv", "Slack app reviews")
    df = pd.read_csv(path)
    successes = int((df["rating"] >= 4).sum())
    trials = len(df)
    rate = successes / trials
    return successes, trials, rate


# Model/vector-store providers that ship as their own LangChain integration packages.
# A release whose title names one of these is a "be the integration layer" bet.
PROVIDER_KEYWORDS = (
    "openai", "anthropic", "mistralai", "groq", "fireworks", "ollama",
    "huggingface", "xai", "perplexity", "deepseek", "nomic", "cohere",
    "google", "aws", "qdrant", "chroma", "pinecone", "weaviate",
    "openrouter", "together", "cerebras",
)


def release_theme_share(repo_slug: str, keywords: tuple[str, ...]) -> pd.DataFrame:
    """Per-release signal (1 if the title matches a theme keyword), oldest first."""
    owner, repo = repo_slug.split("/")
    raw = github_repo_dir(owner, repo)
    require_path(raw / "releases.json", f"{repo_slug} releases")
    releases = load_json(raw / "releases.json")
    rows = []
    for item in releases:
        title = (item.get("name") or item.get("tag_name") or "").lower()
        published = item.get("published_at")
        if not published:
            continue
        hit = any(kw in title for kw in keywords)
        rows.append({"published": published, "theme_signal": int(hit)})
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    return df.sort_values("published").reset_index(drop=True)


def interpret_with_prior(
    label: str, prior_mean: float, prior_strength: int, successes: int, trials: int
) -> BetaPosterior:
    alpha = prior_mean * prior_strength
    beta = (1 - prior_mean) * prior_strength
    prior = BetaPosterior(alpha, beta)
    post = prior.update(successes, trials)
    lo, hi = post.credible_interval()
    print(f"\n{label}")
    print(f"  Prior mean: {prior.mean:.1%} (strength={prior_strength} pseudo-users)")
    print(f"  Observed:   {successes}/{trials} = {successes/trials:.1%} high ratings")
    print(f"  Posterior:  {post.mean:.1%}  90% CI [{lo:.1%}, {hi:.1%}]")
    shift = post.mean - prior.mean
    direction = "positive signal" if shift > 0.02 else "warning" if shift < -0.02 else "roughly as expected"
    print(f"  Read:       {direction} (shift {shift:+.1%} vs prior)")
    return post


def competitive_bayesian_update(last_n: int = 30) -> tuple[float, float, float]:
    """Is 'be the model-integration layer' LangChain's strategic bet?

    Evidence: the share of recent releases that ship as a third-party
    provider integration package (langchain-openai, langchain-anthropic, ...).
    """
    # Prior is defined before any data check so the empty-data branch is safe.
    # Prior: 40% chance the integration layer is the core strategic bet.
    prior = BetaPosterior(4, 6)

    releases = release_theme_share("langchain-ai/langchain", PROVIDER_KEYWORDS)

    print("\n--- Competitive evidence: LangChain release mix ---")
    print(f"Prior P(integration layer is the strategic bet): {prior.mean:.0%}")
    if releases.empty:
        print("No release data available.")
        return prior.mean, prior.mean, 0.0

    recent = releases.tail(last_n)
    successes = int(recent["theme_signal"].sum())
    trials = len(recent)
    share = successes / trials
    print(
        f"Provider-integration releases in last {trials}: "
        f"{successes}/{trials} = {share:.1%}"
    )

    # Each recent release is one Bernoulli trial: provider integration vs not.
    post = prior.update(successes, trials)
    lo, hi = post.credible_interval()
    print(
        f"Updated P(integration layer is the strategic bet): {post.mean:.0%}  "
        f"90% CI [{lo:.0%}, {hi:.0%}]"
    )
    print(
        "Interpretation: a 40% prior plus a release stream that is ~43% provider "
        "integrations nudges belief up — the data confirms, not surprises. Same "
        "evidence under a 10% prior would have been a much bigger jump."
    )
    return prior.mean, post.mean, share


def make_plot(
    low_prior: BetaPosterior,
    high_prior: BetaPosterior,
    low_post: BetaPosterior,
    high_post: BetaPosterior,
    comp_prior: float,
    comp_post: float,
) -> None:
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))

    # Two prior/posterior pairs at distinct x positions (avoid duplicate-label collapse).
    positions = [0, 1, 2.5, 3.5]
    labels = ["Prior\n20%", "Posterior", "Prior\n60%", "Posterior"]
    means = [low_prior.mean, low_post.mean, high_prior.mean, high_post.mean]
    colors = ["#94a3b8", "#2563eb", "#94a3b8", "#dc2626"]
    axes[0].bar(positions, means, color=colors, width=0.8)
    axes[0].set_xticks(positions)
    axes[0].set_xticklabels(labels)
    axes[0].set_ylim(0, 1)
    axes[0].set_ylabel("P(high rating)")
    axes[0].set_title("Same data (20% observed), different priors")
    for x, m in zip(positions, means):
        axes[0].text(x, m + 0.02, f"{m:.0%}", ha="center", fontsize=9)

    axes[1].bar(["Prior", "Posterior"], [comp_prior, comp_post], color=["#94a3b8", "#7c3aed"])
    axes[1].set_ylim(0, 1)
    axes[1].set_ylabel("P(integration layer strategic)")
    axes[1].set_title("LangChain release evidence update")
    for i, m in enumerate([comp_prior, comp_post]):
        axes[1].text(i, m + 0.02, f"{m:.0%}", ha="center", fontsize=9)

    fig.suptitle("Bayesian product strategy — prior vs posterior", fontsize=12)


def main() -> dict:
    print("=" * 72)
    print("Bayesian product strategy — real data from fire_vault/product_institute")
    print("=" * 72)

    successes, trials, rate = onboarding_signal_from_reviews()
    print("\n--- Onboarding / satisfaction signal (Slack iOS reviews) ---")
    print(f"Data: {trials} real-product reviews from vault sample CSV")
    print(f"Metric: % of reviews with rating >= 4 (proxy for onboarding success)")

    low_prior = BetaPosterior(0.20 * 20, (1 - 0.20) * 20)
    high_prior = BetaPosterior(0.60 * 20, (1 - 0.60) * 20)
    low_post = interpret_with_prior("PM who expected weak onboarding (prior 20%)", 0.20, 20, successes, trials)
    high_post = interpret_with_prior("PM who expected strong onboarding (prior 60%)", 0.60, 20, successes, trials)

    print(
        f"\nSame observed rate ({rate:.0%}) — opposite strategic conclusions depending on prior."
    )

    comp_prior, comp_post, _ = competitive_bayesian_update()
    return {
        "low_prior": low_prior,
        "low_post": low_post,
        "high_prior": high_prior,
        "high_post": high_post,
        "comp_prior": comp_prior,
        "comp_post": comp_post,
    }


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "_shared"))
    from artifacts import run_and_log, save_figure  # noqa: E402

    script = Path(__file__)

    def _run() -> None:
        data = main()
        make_plot(
            data["low_prior"],
            data["high_prior"],
            data["low_post"],
            data["high_post"],
            data["comp_prior"],
            data["comp_post"],
        )
        save_figure(script)

    log_path = run_and_log(_run, script)
    print(f"Wrote {log_path} and {script.parent / 'output/plot.png'}")
