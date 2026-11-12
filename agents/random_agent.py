from __future__ import annotations

import numpy as np

from core.env import A_WIN
from .base import Agent


class RandomAgent(Agent):
    """能胡就胡，否則隨機選一個合法動作。W1 的對手，W3 換成規則 agent。"""

    name = "random"

    def __init__(self, seed: int | None = None):
        self.rng = np.random.default_rng(seed)

    def act(self, obs: dict, legal_mask: np.ndarray) -> int:
        if legal_mask[A_WIN]:
            return A_WIN
        return int(self.rng.choice(np.flatnonzero(legal_mask)))
