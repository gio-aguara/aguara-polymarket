import numpy as np

class BanditSelector:
    """
    Contextual bandit for bet selection using Thompson Sampling.
    Uses prediction confidence to place bets into tiers, learning the empirical
    hit rate of each tier to decide whether a bet is worth taking.
    """
    def __init__(self, n_tiers=5, min_prob=0.5, max_prob=1.0, threshold=0.5):
        self.n_tiers = n_tiers
        self.min_prob = min_prob
        self.max_prob = max_prob
        self.threshold = threshold
        
        # Beta distribution parameters for each tier (starts with uniform prior Beta(1, 1))
        self.alpha = np.ones(n_tiers)
        self.beta = np.ones(n_tiers)
        
        # Track empirical stats
        self.hits = np.zeros(n_tiers)
        self.trials = np.zeros(n_tiers)
        
    def _get_tier(self, confidence: float) -> int:
        """Map confidence to a discrete tier index."""
        # Clip to min/max
        conf = max(self.min_prob, min(self.max_prob - 1e-9, confidence))
        # Normalize to 0-1 range based on min/max
        norm_conf = (conf - self.min_prob) / (self.max_prob - self.min_prob)
        tier = int(norm_conf * self.n_tiers)
        return min(self.n_tiers - 1, tier)

    def should_bet(self, confidence: float) -> bool:
        """
        Use Thompson Sampling to decide whether to bet based on confidence.
        Samples from the posterior distribution of the corresponding tier.
        """
        tier = self._get_tier(confidence)
        # Sample expected win rate from Beta distribution
        expected_win_rate = np.random.beta(self.alpha[tier], self.beta[tier])
        
        # Bet if sampled win rate > threshold
        return expected_win_rate > self.threshold

    def update(self, confidence: float, is_profitable: int):
        """
        Update the posterior for the tier corresponding to the confidence.
        is_profitable: 1 if the bet made money, 0 otherwise.
        """
        tier = self._get_tier(confidence)
        self.trials[tier] += 1
        if is_profitable > 0:
            self.hits[tier] += 1
            self.alpha[tier] += 1
        else:
            self.beta[tier] += 1
            
    def get_stats(self):
        """Return empirical stats per tier."""
        stats = []
        for i in range(self.n_tiers):
            tier_min = self.min_prob + i * ((self.max_prob - self.min_prob) / self.n_tiers)
            tier_max = self.min_prob + (i + 1) * ((self.max_prob - self.min_prob) / self.n_tiers)
            win_rate = self.hits[i] / self.trials[i] if self.trials[i] > 0 else 0
            stats.append({
                "tier": i,
                "range": f"[{tier_min:.2f}-{tier_max:.2f})",
                "trials": int(self.trials[i]),
                "win_rate": win_rate,
                "alpha": self.alpha[i],
                "beta": self.beta[i]
            })
        return stats
