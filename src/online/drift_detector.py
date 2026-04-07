class PageHinkley:
    """
    Page-Hinkley test for concept drift detection.
    Monitors a stream of data (e.g., error rates) and triggers when the mean
    increases significantly above the historical average.
    """
    def __init__(self, min_instances=30, delta=0.005, threshold=50, alpha=0.9999):
        self.min_instances = min_instances
        self.delta = delta
        self.threshold = threshold
        self.alpha = alpha
        self.x_mean = 0.0
        self.n = 0
        self.sum_val = 0.0
        
    def update(self, x: float) -> bool:
        """
        Update the detector with a new value x.
        Returns True if drift is detected.
        """
        self.n += 1
        # Update mean
        self.x_mean = self.x_mean + (x - self.x_mean) / self.n
        # Update Page-Hinkley statistic
        self.sum_val = self.alpha * self.sum_val + (x - self.x_mean - self.delta)
        
        # Test for drift (only if we have enough instances)
        if self.n >= self.min_instances and self.sum_val > self.threshold:
            self.reset()
            return True
        return False
        
    def reset(self):
        """Reset the detector state after drift."""
        self.x_mean = 0.0
        self.n = 0
        self.sum_val = 0.0

class DriftDetector:
    def __init__(self, **kwargs):
        self.ph = PageHinkley(**kwargs)
        
    def update(self, is_error: int) -> bool:
        """
        is_error: 1 if prediction was wrong, 0 if correct.
        """
        return self.ph.update(is_error)
