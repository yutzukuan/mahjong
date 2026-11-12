from __future__ import annotations

import numpy as np

from core.env import A_PASS, A_WIN
from .base import Agent


class RandomAgent(Agent):
    """能胡就胡；有人打牌時大多選過（不然會亂吃亂碰）；其餘隨機。"""

    name = "random"

    def __init__(self, seed: int | None = None, claim_rate: float = 0.3):
        self.rng = np.random.default_rng(seed)
        self.claim_rate = claim_rate

    def act(self, obs: dict, legal_mask: np.ndarray) -> int:
        if legal_mask[A_WIN]:
            return A_WIN
        if obs["phase"] == "response":
            claims = [a for a in np.flatnonzero(legal_mask) if a != A_PASS]
            if claims and self.rng.random() < self.claim_rate:
                return int(self.rng.choice(claims))
            return A_PASS
        return int(self.rng.choice(np.flatnonzero(legal_mask)))
