"""把 env.observe(seat) 的 dict 編成一條固定長度的 float32 向量，給 DRL 用。

只用玩家看得到的資訊（別家手牌看不到）。座位都換成「相對自己」：0 自己、1 下家、2 對家、3 上家。

向量內容（共 OBS_DIM 維）：
  手牌         4 × 34  第 k 層 = 這種牌有沒有至少 k+1 張
  副露         4 × 34  每家吃碰槓出來的牌（暗槓別家看不到）/ 4
  牌河         4 × 34  每家打出去的牌 / 4
  剩餘         34      每種牌還有幾張沒現身 / 4
  牌效         2 × 34  打掉這張後的向聽數、進張數（只在出牌階段算，跟出牌建議同一套）
  回應的牌     34      別人剛打出、正在問要不要吃碰胡的那張
  剛摸的牌     34
  規則建議     44 + 34 出牌建議（advise）會選的動作 one-hot，以及牌效並列最佳的牌
               agent 拿牌效建議當輸入，學的是「什麼時候該不照建議打」（例如防守）
  出牌順序     3 × 34  三家最近打的牌，越近越大（每往前一張 × 0.8），看得出誰最近開始打中張
  危險度       34      危險度模型（rl/danger.py）預測打這張會放槍的機率；沒載入模型時全 0
  其他         SCALARS 個：階段、剩幾張、前 8 張、MIGI、花數、門風、圈風、莊家、連莊、手牌張數、目前向聽數
"""
from __future__ import annotations

import numpy as np

from analysis.advisor import advise
from core.shanten import shanten, useful_tiles

N = 34
EAST = 27
SCALARS = 2 + 1 + 1 + 4 + 1 + 4 + 4 + 4 + 4 + 1 + 4 + 1
NUM_ACTIONS = 44
RECENCY = 0.8
BASE_DIM = 4 * N + 4 * N + 4 * N + N + 2 * N + N + N + NUM_ACTIONS + N + 3 * N + SCALARS
OBS_DIM = BASE_DIM + N

_danger_model = None  # rl.danger.set_model() 設定


def set_danger_model(model) -> None:
    global _danger_model
    _danger_model = model


def _rel(s: int, seat: int) -> int:
    return (s - seat) % 4


def efficiency(hand_counts: np.ndarray, sets_needed: int, visible: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """每種手牌打掉之後的向聽數與進張數（沒有的牌填 -1）。"""
    sh = np.full(N, -1.0, dtype=np.float32)
    uk = np.full(N, -1.0, dtype=np.float32)
    c = hand_counts.astype(int).copy()
    for t in np.nonzero(c)[0]:
        c[t] -= 1
        s = shanten(c, sets_needed)
        sh[t] = s
        # visible 已含整副手牌（打掉的那張會進牌河，一樣看得到）
        uk[t] = sum(max(0, 4 - int(visible[u])) for u in useful_tiles(c, sets_needed))
        c[t] += 1
    return sh, uk


def encode(obs: dict, mask=None) -> np.ndarray:
    """mask：這一步的合法動作；有給的話會算出牌建議放進向量（agent 做決定時都要給）。"""
    base = encode_base(obs, mask)
    out = np.zeros(OBS_DIM, dtype=np.float32)
    out[:BASE_DIM] = base
    if _danger_model is not None and obs["phase"] == "discard" and obs["current"] == obs["seat"]:
        out[BASE_DIM:] = _danger_model.predict(base)
    return out


def encode_base(obs: dict, mask=None) -> np.ndarray:
    """危險度以外的部分（危險度模型自己的輸入也是這個）。"""
    seat = obs["seat"]
    out = np.zeros(BASE_DIM, dtype=np.float32)
    i = 0

    hand = np.asarray(obs["hand_counts"], dtype=np.int64)
    for k in range(4):
        out[i:i + N] = hand > k
        i += N

    visible = hand.copy()
    meld_sets = [0] * 4
    for s in range(4):
        r = _rel(s, seat)
        base = i + r * N
        for m in obs["melds"][s]:
            meld_sets[r] += 1
            for t in m.get("tiles") or []:  # 副露不在 hand_counts 裡，自己的也要算進「看得到」
                out[base + t] += 0.25
                visible[t] += 1
    i += 4 * N

    for s in range(4):
        base = i + _rel(s, seat) * N
        for t in obs["discards"][s]:
            out[base + t] += 0.25
            visible[t] += 1
    i += 4 * N

    out[i:i + N] = np.clip(4 - visible, 0, 4) / 4
    i += N

    sets_needed = 5 - meld_sets[0]
    discard_phase = obs["phase"] == "discard"
    adv = advise(obs, np.asarray(mask, dtype=bool)) if mask is not None and obs["current"] == seat else None
    if adv and adv.get("kind") == "discard":
        out[i:i + N] = -0.25
        out[i + N:i + 2 * N] = -0.25
        for o in adv["options"]:
            out[i + o["tile"]] = o["shanten"] / 8
            out[i + N + o["tile"]] = o["ukeire_count"] / 60
    elif discard_phase and obs["current"] == seat:
        sh, uk = efficiency(hand, sets_needed, visible)
        out[i:i + N] = np.where(sh >= 0, sh / 8, -0.25)
        out[i + N:i + 2 * N] = np.where(uk >= 0, uk / 60, -0.25)
    i += 2 * N

    if obs.get("pending"):
        out[i + obs["pending"]["tile"]] = 1
    i += N
    if obs.get("last_drawn") is not None and obs["last_drawn"] < N:
        out[i + obs["last_drawn"]] = 1
    i += N
    if adv:
        out[i + int(adv["action"])] = 1
        for t in adv.get("best_tiles") or []:
            out[i + NUM_ACTIONS + t] = 1
    i += NUM_ACTIONS + N
    for s in range(4):
        r = _rel(s, seat)
        if r == 0:
            continue
        w = 1.0
        for t in reversed(obs["discards"][s]):
            out[i + (r - 1) * N + t] += w
            w *= RECENCY
    i += 3 * N

    # ---- 純量 ----
    out[i] = discard_phase
    out[i + 1] = obs["phase"] == "response"
    i += 2
    out[i] = obs["live_remaining"] / 64
    i += 1
    out[i] = min(obs["discard_count"], 8) / 8
    i += 1
    for s in range(4):
        out[i + _rel(s, seat)] = obs["migi"][s]
    i += 4
    out[i] = obs.get("migi_pending", False)
    i += 1
    for s in range(4):
        out[i + _rel(s, seat)] = len(obs["flowers"][s]) / 8
    i += 4
    east = obs["wall_info"]["open_seat"]
    out[i + (seat - east) % 4] = 1          # 自己的門風
    i += 4
    out[i + obs["round_wind"] - EAST] = 1   # 圈風
    i += 4
    out[i + _rel(obs["dealer"], seat)] = 1  # 莊家在哪
    i += 4
    out[i] = min(obs["streak"], 5) / 5
    i += 1
    for s in range(4):
        out[i + _rel(s, seat)] = obs["hand_sizes"][s] / 17
    i += 4
    out[i] = (shanten(hand, sets_needed) + 1) / 9
    i += 1
    assert i == BASE_DIM, (i, BASE_DIM)
    return out
