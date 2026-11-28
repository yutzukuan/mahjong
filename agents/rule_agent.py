from __future__ import annotations

import numpy as np

from analysis.advisor import advise
from core.env import A_PASS, A_WIN, NUM_TILE_TYPES
from .base import Agent


class RuleAgent(Agent):
    """照出牌建議打牌。noise 是失誤率：失誤時隨便打一張，或該吃碰時選過。

    noise=0 最強；0.3 左右像新手。能胡一定胡。
    """

    name = "rule"

    def __init__(self, noise: float = 0.0, seed: int | None = None):
        self.noise = noise
        self.rng = np.random.default_rng(seed)

    def act(self, obs: dict, legal_mask: np.ndarray) -> int:
        if legal_mask[A_WIN]:
            return A_WIN
        if self.noise and self.rng.random() < self.noise:
            if obs["phase"] == "response":
                return A_PASS
            return int(self.rng.choice(np.flatnonzero(legal_mask[:NUM_TILE_TYPES])))
        return int(advise(obs, legal_mask)["action"])
