"""把 MahjongEnv 包成 Gymnasium 單人環境：agent 固定坐 0 號，另外三家由對手 bot 自動打。

每次 step 是 agent 的一個決定（出牌，或回應別人打的牌），環境會一路讓 bot 打到
又輪到 agent 或牌局結束才回來。

reward
- 終局：這局 agent 的輸贏點數 / POINT_SCALE（點數 = 底 3 + 台數，四家加總 0）
- 過程：向聽數 shaping，Φ(s) = -SHAPING × 向聽數，每步加 Φ(s') - Φ(s)。
  這是 potential-based shaping，不會改變最佳策略，只是讓前期學得比較快。
- deal_in_penalty：放槍額外再扣這麼多（預設 0）。會改變目標，刻意逼 agent 學防守。

給 MaskablePPO 用：action_masks() 回傳目前合法的動作。
"""
from __future__ import annotations

import random

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from agents.rule_agent import RuleAgent
from core.env import A_WIN, NUM_ACTIONS, MahjongEnv
from core.shanten import shanten
from core.tiles import EAST
from rl.obs import OBS_DIM, encode

AGENT = 0
POINT_SCALE = 10.0
SHAPING = 0.1


class MahjongGymEnv(gym.Env):
    metadata = {"render_modes": []}

    def __init__(self, noise=(0.1, 0.2, 0.3), shaping: float = SHAPING, seed: int | None = None,
                 opponents=None, deal_in_penalty: float = 0.0, danger_path: str | None = None):
        """noise：三家規則型 bot 的失誤率；opponents 可直接給三個有 act(obs, mask) 的物件（自我對弈用）。"""
        super().__init__()
        if danger_path:  # 觀察向量的危險度欄位要用的模型（每個子行程各自載入）
            from rl.danger import set_model
            set_model(danger_path)
        self.env = MahjongEnv()
        self.observation_space = spaces.Box(-1.0, 2.0, shape=(OBS_DIM,), dtype=np.float32)
        self.action_space = spaces.Discrete(NUM_ACTIONS)
        self.shaping = shaping
        self.deal_in_penalty = deal_in_penalty
        self.rng = random.Random(seed)
        self.opponents = opponents or [RuleAgent(noise=n, seed=self.rng.randrange(1 << 30)) for n in noise]
        self._phi = 0.0

    # ---------- 內部 ----------
    def _potential(self) -> float:
        if self.env.done or not self.shaping:
            return 0.0
        p = self.env.players[AGENT]
        return -self.shaping * shanten(p.hand, 5 - len(p.melds))

    def _play_until_agent(self) -> None:
        """讓三家 bot 打，直到輪到 agent 決定或牌局結束。

        agent 能胡就自動胡、只有一個合法動作就自動做，這些不算 agent 的決定
        （跟規則型 bot 一樣有胡必胡，agent 只需要學怎麼打到胡）。
        """
        env = self.env
        while not env.done:
            s = env.current
            mask = env.legal_actions(s)
            if s == AGENT:
                if mask[A_WIN]:
                    env.step(A_WIN)
                    continue
                if mask.sum() == 1:
                    env.step(int(np.flatnonzero(mask)[0]))
                    continue
                return
            env.step(self.opponents[s - 1].act(env.observe(s), mask))

    def _obs(self) -> np.ndarray:
        return encode(self.env.observe(AGENT), self.env.legal_actions(AGENT))

    # ---------- Gymnasium API ----------
    def reset(self, *, seed: int | None = None, options=None):
        super().reset(seed=seed)
        if seed is not None:
            self.rng.seed(seed)
        while True:
            self.env.reset(seed=self.rng.randrange(1 << 30), dealer=self.rng.randrange(4),
                           round_wind=EAST + self.rng.randrange(4))
            self._play_until_agent()
            if not self.env.done:  # 開局就八仙過海之類直接結束的局跳過
                break
        self._phi = self._potential()
        return self._obs(), {}

    def action_masks(self) -> np.ndarray:
        return self.env.legal_actions(AGENT).astype(bool)

    def step(self, action: int):
        env = self.env
        env.step(int(action))
        self._play_until_agent()

        phi = self._potential()
        reward = phi - self._phi
        self._phi = phi
        info = {}
        if env.done:
            r = env.result
            reward += r["points"][AGENT] / POINT_SCALE
            dealt_in = r.get("loser") == AGENT and r["reason"] == "ron"
            if dealt_in:
                reward -= self.deal_in_penalty
            info = {
                "points": r["points"][AGENT],
                "win": AGENT in r["winners"],
                "deal_in": r.get("loser") == AGENT and r["reason"] == "ron",
                "draw": not r["winners"],
            }
            obs = np.zeros(OBS_DIM, dtype=np.float32)
        else:
            obs = self._obs()
        return obs, float(reward), env.done, False, info
