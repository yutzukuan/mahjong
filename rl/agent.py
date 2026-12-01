"""把訓練好的 MaskablePPO 模型包成跟 RuleAgent 一樣的介面：act(obs, mask)。

    agent = DRLAgent("runs/ppo/latest.zip")
    action = agent.act(env.observe(seat), env.legal_actions(seat))
    agent.probs(obs, mask)  # 每個動作的機率，解釋用
"""
from __future__ import annotations

import numpy as np
import torch
from sb3_contrib import MaskablePPO

from core.env import A_PASS, A_WIN
from rl.obs import encode


class DRLAgent:
    def __init__(self, path: str, deterministic: bool = True, danger: str | None = None):
        """danger：訓練時用了 --danger 的話，這裡要給同一個危險度模型。"""
        if danger:
            from rl.danger import set_model
            set_model(danger)
        self.model = MaskablePPO.load(path, device="cpu")
        self.deterministic = deterministic

    def act(self, obs: dict, legal_mask: np.ndarray) -> int:
        mask = np.asarray(legal_mask, dtype=bool)
        if mask[A_WIN]:  # 能胡就胡，跟規則型 bot 一樣（避免學到放掉胡牌的怪招）
            return A_WIN
        if mask.sum() == 1:
            return int(np.flatnonzero(mask)[0])
        action, _ = self.model.predict(encode(obs, mask), action_masks=mask, deterministic=self.deterministic)
        return int(action)

    @torch.no_grad()
    def probs(self, obs: dict, legal_mask: np.ndarray) -> np.ndarray:
        """每個動作的機率（不合法的是 0）。"""
        mask = np.asarray(legal_mask, dtype=bool)
        x = torch.as_tensor(encode(obs, mask)[None])
        dist = self.model.policy.get_distribution(x, action_masks=mask[None])
        return dist.distribution.probs[0].numpy()

    @torch.no_grad()
    def value(self, obs: dict, legal_mask=None) -> float:
        """模型估計這局接下來的期望 reward（約等於點數 / 10）。"""
        x = torch.as_tensor(encode(obs, legal_mask)[None])
        return float(self.model.policy.predict_values(x)[0, 0])


__all__ = ["DRLAgent", "A_PASS"]
