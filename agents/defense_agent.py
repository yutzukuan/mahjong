"""會防守的規則型 bot：牌效建議 + 危險度模型。

出牌時每張候選牌算一個成本，選最小的：
    成本 = 向聽數比最佳多幾步 × SHANTEN_COST
         + 進張比最佳少幾成 × UKEIRE_COST
         + 放槍機率 × caution
caution = 0 就是原本的規則型 bot；越大越保守。吃碰胡的回應照原本的建議。
只有牌效建議那張的放槍機率超過 threshold 才考慮換牌，平常照牌效打，避免為了很小的風險差拖慢進度。
離聽牌只差一步（向聽數 ≤ 1）時改成「推」：除非危險度超過 push_danger，不然照牌效打。
這是麻將的基本判斷：快聽了就衝，還差很遠才棄。2000 局實測沒有這條時胡牌率掉太多，反而輸更多。

    from agents.defense_agent import DefenseAgent
    bot = DefenseAgent("runs/danger.pt", caution=6)
"""
from __future__ import annotations

import numpy as np

from analysis.advisor import advise
from core.env import A_WIN
from rl.danger import load
from rl.obs import encode_base

from .base import Agent

SHANTEN_COST = 1.0
UKEIRE_COST = 0.5


class DefenseAgent(Agent):
    name = "defense"

    def __init__(self, danger_path: str, caution: float = 6.0, threshold: float = 0.08, push_danger: float = 0.2):
        self.model = load(danger_path)
        from rl.obs import set_danger_model
        set_danger_model(self.model)  # evaluate 印例子時也看得到危險度
        self.caution = caution
        self.threshold = threshold
        self.push_danger = push_danger
        self.last = None  # 最近一次出牌的計算細節（解釋用）

    def choose(self, obs: dict, legal_mask: np.ndarray) -> tuple[int, dict]:
        adv = advise(obs, legal_mask)
        if adv["kind"] != "discard" or adv["action"] >= 34 or len(adv["options"]) <= 1:
            return int(adv["action"]), {"advice": adv}
        danger = self.model.predict(encode_base(obs, legal_mask))
        best = adv["options"][0]
        safest_best = danger[adv["best_tiles"]].min()
        limit = self.push_danger if best["shanten"] <= 1 else self.threshold
        if safest_best < limit:
            # 牌效最佳的牌裡有夠安全的：打那張（並列時挑最安全的）
            t = min(adv["best_tiles"], key=lambda x: danger[x])
            return int(t), {"advice": adv, "danger": danger, "ranked": None}
        rows = []
        for o in adv["options"]:
            t = o["tile"]
            cost = (SHANTEN_COST * (o["shanten"] - best["shanten"])
                    # 向聽數多一步時進張通常比較多，不能算成加分，所以只扣「比最佳少」的部分
                    + UKEIRE_COST * max(0, best["ukeire_count"] - o["ukeire_count"]) / max(best["ukeire_count"], 1)
                    + self.caution * float(danger[t]))
            rows.append((cost, t, o, float(danger[t])))
        rows.sort(key=lambda r: r[0])
        return int(rows[0][1]), {"advice": adv, "danger": danger, "ranked": rows}

    def act(self, obs: dict, legal_mask: np.ndarray) -> int:
        if legal_mask[A_WIN]:
            return A_WIN
        action, self.last = self.choose(obs, legal_mask)
        return action
