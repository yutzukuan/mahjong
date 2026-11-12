"""胡牌判定（一般型：N 組 + 1 對）。

台麻沒有副露時是 5 組 + 1 對 = 17 張；每多一個副露，手牌少一組。
特殊胡（八仙過海、七搶一）與台數計算在 W2 加入。
"""
from __future__ import annotations

from functools import lru_cache

from .tiles import NUM_TILE_TYPES


def is_winning_counts(counts, num_sets: int) -> bool:
    c = tuple(int(x) for x in counts)
    if sum(c) != 3 * num_sets + 2:
        return False
    for i in range(NUM_TILE_TYPES):
        if c[i] >= 2:
            rest = list(c)
            rest[i] -= 2
            if _can_form_sets(tuple(rest)):
                return True
    return False


@lru_cache(maxsize=500_000)
def _can_form_sets(c: tuple) -> bool:
    """剩下的牌能否全部拆成刻子或順子。

    從編號最小的牌開始：它一定要嘛是刻子的一部分，要嘛是以它開頭的順子。
    """
    i = next((k for k in range(NUM_TILE_TYPES) if c[k]), None)
    if i is None:
        return True
    rest = list(c)
    if c[i] >= 3:
        rest[i] -= 3
        if _can_form_sets(tuple(rest)):
            return True
        rest[i] += 3
    if i < 27 and i % 9 <= 6 and c[i + 1] and c[i + 2]:
        rest[i] -= 1
        rest[i + 1] -= 1
        rest[i + 2] -= 1
        if _can_form_sets(tuple(rest)):
            return True
    return False
