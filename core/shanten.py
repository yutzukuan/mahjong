"""向聽數與有效牌（台灣 16 張：N 組 + 1 對）。

向聽數 = 還差幾張牌才聽牌：
    -1  已經胡了
     0  聽牌
     k  k 向聽

公式（一般型）：shanten = 2N - 2m - t - h
    N：還要湊幾組（5 減去副露數）
    m：完整的組（刻子或順子）
    t：搭子（對子、兩面、嵌張、邊張），最多算到 N - m 個
    h：有沒有雀頭（0 或 1）
把手牌拆成各種 (m, t, h) 組合，取向聽數最小的那個。

做法：萬、筒、條、字四組分開拆，每組先列出所有可能的 (m, t, h)，只留下
不被別的組合完全壓過的那些，最後四組加總。每組的結果用 lru_cache 記住，
同一手牌換一張牌只要重算一組，所以算有效牌時很快。

已知限制：手上已有某張牌 4 張時，公式仍會把「第 5 張」算進聽牌，實戰極少見。
"""
from __future__ import annotations

from functools import lru_cache
from typing import Iterable, Sequence

from .tiles import NUM_TILE_TYPES

Option = tuple[int, int, int]  # (m, t, h)

_GROUPS = ((0, 9, False), (9, 18, False), (18, 27, False), (27, 34, True))


def _pareto(opts: Iterable[Option]) -> tuple[Option, ...]:
    """只留下沒被壓過的組合：同樣的 h 之下，m 和 t 都不比別人少。"""
    opts = set(opts)
    keep = []
    for a in opts:
        if not any(
            b != a and b[2] == a[2] and b[0] >= a[0] and b[1] >= a[1]
            for b in opts
        ):
            keep.append(a)
    return tuple(sorted(keep))


@lru_cache(maxsize=None)
def _group_options(c: tuple, honor: bool) -> tuple[Option, ...]:
    """一個花色（或字牌）能拆出的所有 (m, t, h)。"""
    i = next((k for k, x in enumerate(c) if x), None)
    if i is None:
        return ((0, 0, 0),)

    out: list[Option] = []

    def take(removals: Sequence[int], dm: int, dt: int, dh: int) -> None:
        rest = list(c)
        for k in removals:
            rest[k] -= 1
        for m, t, h in _group_options(tuple(rest), honor):
            if h + dh <= 1:
                out.append((m + dm, t + dt, h + dh))

    n = len(c)
    if c[i] >= 3:
        take((i, i, i), 1, 0, 0)                      # 刻子
    if not honor and i + 2 < n and c[i + 1] and c[i + 2]:
        take((i, i + 1, i + 2), 1, 0, 0)              # 順子
    if c[i] >= 2:
        take((i, i), 0, 0, 1)                         # 對子當雀頭
        take((i, i), 0, 1, 0)                         # 對子當搭子
    if not honor and i + 1 < n and c[i + 1]:
        take((i, i + 1), 0, 1, 0)                     # 兩面 / 邊張
    if not honor and i + 2 < n and c[i + 2]:
        take((i, i + 2), 0, 1, 0)                     # 嵌張
    take((i,), 0, 0, 0)                               # 孤張
    return _pareto(out)


@lru_cache(maxsize=None)
def _combine(acc: tuple[Option, ...], g: tuple[Option, ...], n: int) -> tuple[Option, ...]:
    """把兩組的 (m, t, h) 加起來再留 Pareto 前緣。組合種類不多，記起來重複用（DRL 訓練時快很多）。"""
    return _pareto(
        (min(m1 + m2, n), min(t1 + t2, n), h1 + h2)
        for m1, t1, h1 in acc
        for m2, t2, h2 in g
        if h1 + h2 <= 1
    )


@lru_cache(maxsize=200_000)
def _shanten_cached(counts: tuple, n: int) -> int:
    acc: tuple[Option, ...] = ((0, 0, 0),)
    for lo, hi, honor in _GROUPS:
        acc = _combine(acc, _group_options(counts[lo:hi], honor), n)
    return min(2 * n - 2 * m - min(t, n - m) - h for m, t, h in acc)


def shanten(counts: Sequence[int], sets_needed: int) -> int:
    """counts：長度 34 的張數陣列；sets_needed：還要湊幾組（5 減副露數）。"""
    return _shanten_cached(tuple(int(x) for x in counts), int(sets_needed))


def _neighbors(counts: Sequence[int]) -> list[int]:
    """可能讓向聽數變小的牌：手上牌的同一張，或同花色前後兩格。"""
    near = set()
    for t in range(NUM_TILE_TYPES):
        if not counts[t]:
            continue
        near.add(t)
        if t < 27:
            base = t - t % 9
            for d in (-2, -1, 1, 2):
                if base <= t + d < base + 9:
                    near.add(t + d)
    return sorted(near)


def useful_tiles(counts: Sequence[int], sets_needed: int) -> list[int]:
    """摸到哪些牌會讓向聽數減少（手牌要是 3N+1 張，也就是打完牌的狀態）。"""
    base = list(int(x) for x in counts)
    s = shanten(base, sets_needed)
    out = []
    for t in _neighbors(base):
        if base[t] >= 4:
            continue
        base[t] += 1
        if shanten(base, sets_needed) < s:
            out.append(t)
        base[t] -= 1
    return out


def remaining(visible: Sequence[int], t: int) -> int:
    """從自己的角度看，第 t 種牌還有幾張沒現身。"""
    return max(0, 4 - int(visible[t]))
