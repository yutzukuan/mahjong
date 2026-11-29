"""出牌推薦與解釋。

輸入只有 env.observe(seat) 和合法動作，所以拿不到別家手牌，人類提示和 bot 用的是
同一份資訊。輸出是可以直接轉 JSON 的 dict：

discard（輪到自己打牌）
    action        建議的動作（打哪張、自摸、暗槓或加槓）
    explain       一句話理由
    shanten       打牌前（手上 3N+2 張）的向聽數
    options       每張可打的牌：打完的向聽數、有效牌與剩餘張數、和推薦比的差別
    best_tiles    同樣好的牌（不只一張時，解釋會說「打哪張都可以」）

response（別家打牌，輪到自己決定吃碰槓胡）
    action        建議的動作
    explain       一句話理由
    pass          不吃不碰時的向聽數與進張
    claims        每種吃、碰、槓：之後打哪張、向聽數與進張

解釋裡的數字全部來自 options / claims，所以 W4 可以逐句拿回規則引擎驗證。
"""
from __future__ import annotations

from typing import Sequence

import numpy as np

from core.env import (
    A_CHI_HIGH, A_CHI_LOW, A_CHI_MID, A_KONG_ADD, A_KONG_CLOSED, A_KONG_OPEN,
    A_MIGI, A_PASS, A_PON, A_WIN, chi_tiles,
)
from core.shanten import remaining, shanten, useful_tiles
from core.tiles import NUM_TILE_TYPES, tile_name

CLAIM_ORDER = (A_KONG_OPEN, A_PON, A_CHI_LOW, A_CHI_MID, A_CHI_HIGH)


# ------------------------------------------------------------------ 文字
_CN = "零一二三四五六七八九十"


def label(s: int) -> str:
    return "胡牌" if s < 0 else "聽牌" if s == 0 else f"{_CN[s]}向聽"


def names(tiles: Sequence[int]) -> str:
    return "、".join(tile_name(t) for t in tiles)


def _short_names(tiles: Sequence[int], limit: int = 6) -> str:
    if len(tiles) <= limit:
        return names(tiles)
    return f"{names(tiles[:limit])}等 {len(tiles)} 種"


def _result_phrase(s: int, ukeire: list[list[int]], count: int) -> str:
    tiles = _short_names([t for t, _ in ukeire])
    if s == 0:
        return f"聽{tiles}，共 {count} 張" if count else "聽牌，但要的牌都已經出現完了"
    return f"{label(s)}，進張 {count} 張（{tiles}）" if count else f"{label(s)}，但沒有進張"


# ------------------------------------------------------------------ 計算
def visible_counts(obs: dict) -> list[int]:
    """自己看得到的牌：手牌、四家牌河、所有亮出來的副露。"""
    v = [int(x) for x in obs["hand_counts"]]
    for pile in obs["discards"]:
        for t in pile:
            v[t] += 1
    for melds in obs["melds"]:
        for m in melds:
            for t in m["tiles"] or []:
                v[t] += 1
    return v


def _evaluate(hand: list[int], n: int, visible: list[int]) -> dict:
    """手上是 3N+1 張（打完牌）的狀態：向聽數與有效牌。"""
    s = shanten(hand, n)
    ukeire = [[t, remaining(visible, t)] for t in useful_tiles(hand, n)]
    ukeire = [u for u in ukeire if u[1] > 0]
    return {"shanten": s, "ukeire": ukeire, "ukeire_count": sum(c for _, c in ukeire)}


def _discard_pref(t: int) -> int:
    """同分時先打哪種：字牌、么九、二八、其他。"""
    if t >= 27:
        return 0
    r = t % 9
    return 1 if r in (0, 8) else 2 if r in (1, 7) else 3


def _rank_key(o: dict) -> tuple:
    return (o["shanten"], -o["ukeire_count"], _discard_pref(o["tile"]), o["tile"])


def _discard_options(hand: list[int], n: int, visible: list[int], tiles: Sequence[int]) -> list[dict]:
    opts = []
    for d in sorted(set(tiles)):
        h = list(hand)
        h[d] -= 1
        opts.append({"tile": d, **_evaluate(h, n, visible)})
    opts.sort(key=_rank_key)
    return opts


def _pick(candidates: list[int], last_drawn: int | None) -> int:
    """和 env._pick 相同：剛摸的那張優先，否則編號最小。"""
    return last_drawn if last_drawn in candidates else min(candidates)


# ------------------------------------------------------------------ 打牌
def _advise_discard(obs: dict, mask: np.ndarray) -> dict:
    seat = obs["seat"]
    hand = [int(x) for x in obs["hand_counts"]]
    melds = obs["melds"][seat]
    n = 5 - len(melds)
    visible = visible_counts(obs)

    opts = _discard_options(hand, n, visible, [t for t in range(NUM_TILE_TYPES) if mask[t]])
    top = opts[0]
    best = [o for o in opts if (o["shanten"], o["ukeire_count"]) == (top["shanten"], top["ukeire_count"])]
    best_tiles = [o["tile"] for o in best]
    second = next((o for o in opts if o not in best), None)

    for o in opts:
        o["best"] = o["tile"] in best_tiles
        o["note"] = _option_note(o, top)

    advice = {
        "kind": "discard",
        "action": top["tile"],
        "shanten": shanten(hand, n),
        "options": opts,
        "best_tiles": best_tiles,
        "explain": _discard_explain(top, best, second),
    }

    if mask[A_WIN]:
        advice["action"] = A_WIN
        advice["explain"] = "這手已經胡了，按自摸。"
        return advice

    # 已經喊了 MIGI：牌鎖住，只能打剛摸到的牌
    if obs.get("migi") and obs["migi"][seat]:
        advice["explain"] = f"已經喊了 MIGI，牌鎖住了，只能打剛摸到的{tile_name(top['tile'])}。"
        return advice

    # MIGI：打出最好的那張就聽牌時建議喊，胡了多 8 台
    if mask[A_MIGI] and top["shanten"] == 0 and top["ukeire_count"] > 0:
        waits = names([t for t, _ in top["ukeire"]])
        advice["action"] = A_MIGI
        advice["explain"] = (
            f"可以喊 MIGI：打{names(best_tiles)}就聽{waits}，現在還在前八張內、也沒人吃碰。"
            f"喊了之後胡牌多 8 台，代價是牌鎖住，只能摸什麼打什麼。"
        )
        return advice

    # 暗槓：四張拆開也組不出更好的牌時就槓，還能多摸一張
    if mask[A_KONG_CLOSED]:
        t = _pick([i for i in range(NUM_TILE_TYPES) if hand[i] == 4], obs["last_drawn"])
        h = list(hand)
        h[t] -= 4
        after = shanten(h, n - 1)
        if after <= top["shanten"]:
            advice["action"] = A_KONG_CLOSED
            advice["explain"] = (
                f"暗槓{tile_name(t)}：槓完是{label(after)}，跟最好的打法一樣，"
                f"而且還能多摸一張牌。"
            )
            return advice

    # 加槓：等於把那張牌打掉，但多摸一張，所以和最好的打法一樣好就加槓
    if mask[A_KONG_ADD]:
        pons = [m["tiles"][0] for m in melds if m["type"] == "pon" and hand[m["tiles"][0]] >= 1]
        t = _pick(pons, obs["last_drawn"])
        if t in best_tiles:
            advice["action"] = A_KONG_ADD
            advice["explain"] = f"加槓{tile_name(t)}：這張本來就是最該打的牌，加槓還能多摸一張。"
    return advice


def _discard_explain(top: dict, best: list[dict], second: dict | None) -> str:
    x = tile_name(top["tile"])
    phrase = _result_phrase(top["shanten"], top["ukeire"], top["ukeire_count"])
    if len(best) > 1:
        return f"打{names([o['tile'] for o in best])}結果一樣：{phrase}，打哪張都可以。"
    if second is None:
        return f"打{x}，{phrase}。"
    y = tile_name(second["tile"])
    if second["shanten"] > top["shanten"]:
        return f"打{x}，{phrase}。打其他牌會變成{label(second['shanten'])}或更差。"

    a, b = top["ukeire_count"], second["ukeire_count"]
    if top["shanten"] == 0:
        return (
            f"打{x}和打{y}都聽牌，但打{x}聽{names([t for t, _ in top['ukeire']])}共 {a} 張，"
            f"打{y}只有 {b} 張。"
        )
    extra = [t for t, _ in top["ukeire"] if t not in {u for u, _ in second["ukeire"]}]
    tail = (
        f"留著{y}可以多接{names(extra)}。" if extra
        else f"進張的種類一樣，但打{x}那邊剩下的牌比較多。"
    )
    return f"打{x}和打{y}都是{label(top['shanten'])}，但打{x}進張 {a} 張，打{y}只有 {b} 張。{tail}"


def _option_note(o: dict, top: dict) -> str:
    if (o["shanten"], o["ukeire_count"]) == (top["shanten"], top["ukeire_count"]):
        return "推薦" if o is top else "跟推薦一樣好"
    if o["shanten"] > top["shanten"]:
        return f"會從{label(top['shanten'])}退成{label(o['shanten'])}"
    missing = [t for t, _ in top["ukeire"] if t not in {u for u, _ in o["ukeire"]}]
    diff = top["ukeire_count"] - o["ukeire_count"]
    return f"比推薦少 {diff} 張進張" + (f"，少了{names(missing)}" if missing else "")


# ------------------------------------------------------------------ 吃碰槓胡
def _claim_hand(action: int, t: int, hand: list[int]) -> tuple[list[int], list[int]]:
    """吃碰槓之後的手牌，以及組成的副露。"""
    h = list(hand)
    if action == A_PON:
        h[t] -= 2
        return h, [t, t, t]
    if action == A_KONG_OPEN:
        h[t] -= 3
        return h, [t, t, t, t]
    seq = chi_tiles(action, t)
    for x in seq:
        if x != t:
            h[x] -= 1
    return h, seq


def _advise_response(obs: dict, mask: np.ndarray) -> dict:
    seat = obs["seat"]
    t = obs["pending"]["tile"]
    hand = [int(x) for x in obs["hand_counts"]]
    n = 5 - len(obs["melds"][seat])
    visible = visible_counts(obs)
    base = _evaluate(hand, n, visible)

    claims = []
    for a in CLAIM_ORDER:
        if not mask[a]:
            continue
        h, meld = _claim_hand(a, t, hand)
        if a == A_KONG_OPEN:
            res = {"discard": None, **_evaluate(h, n - 1, visible)}
        else:
            # 吃碰之後要打一張：用打牌的排序挑最好的
            opt = _discard_options(h, n - 1, visible, [i for i in range(NUM_TILE_TYPES) if h[i] > 0])[0]
            res = {"discard": opt["tile"], **{k: opt[k] for k in ("shanten", "ukeire", "ukeire_count")}}
        claims.append({"action": a, "label": _verb(a), "meld": meld, **res})
    claims.sort(key=lambda c: (c["shanten"], -c["ukeire_count"]))

    advice = {"kind": "response", "tile": t, "pass": base, "claims": claims}
    T = tile_name(t)

    if mask[A_WIN]:
        advice.update(action=A_WIN, explain=f"胡！{T}就是你在等的牌。")
        return advice

    best = claims[0] if claims else None
    if best and best["shanten"] < base["shanten"]:
        verb = _claim_phrase(best, T)
        tail = "" if best["discard"] is None else f"之後打{tile_name(best['discard'])}"
        advice.update(
            action=best["action"],
            explain=(
                f"{verb}{tail}，從{label(base['shanten'])}變成{label(best['shanten'])}，"
                f"{'聽' if best['shanten'] == 0 else '進張'} {best['ukeire_count']} 張。"
            ),
        )
    elif best:
        advice.update(
            action=A_PASS,
            explain=(
                f"{best['label']}了{T}最多也只是{label(best['shanten'])}，"
                f"沒有比現在的{label(base['shanten'])}快，建議過。"
            ),
        )
    else:
        advice.update(action=A_PASS, explain="建議過。")
    return advice


def _verb(a: int) -> str:
    return {A_PON: "碰", A_KONG_OPEN: "槓"}.get(a, "吃")


def _claim_phrase(c: dict, T: str) -> str:
    if c["label"] == "吃":
        return f"吃{T}（{names(c['meld'])}）"
    if c["label"] == "槓":
        return f"槓{T}再補一張"
    return f"碰{T}"


# ------------------------------------------------------------------ 入口
def advise(obs: dict, legal_mask: np.ndarray) -> dict | None:
    """輪到 obs['seat'] 時給建議；不是他的回合就回傳 None。"""
    mask = np.asarray(legal_mask, dtype=bool)
    if not mask.any():
        return None
    if obs["phase"] == "response":
        return _advise_response(obs, mask)
    return _advise_discard(obs, mask)
