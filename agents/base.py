"""所有 agent 的共同介面：人類、隨機、規則、之後的 PPO 都實作 act()。"""
from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np


class Agent(ABC):
    name = "agent"

    @abstractmethod
    def act(self, obs: dict, legal_mask: np.ndarray) -> int:
        """回傳一個合法動作編號（0-42）。"""
