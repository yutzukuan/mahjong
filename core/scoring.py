"""台數計算（常見台數表，不算天胡、地胡）。

| 台 | 台型 |
|----|------|
| 1  | 莊家、門清、自摸、獨聽、槓上開花、海底撈月、三元牌（每組）、門風、圈風、正花（每張） |
| 2N | 連 N 拉 N（莊家連莊 N 次） |
| 2  | 平胡、全求人、三暗刻、花槓（春夏秋冬或梅蘭竹菊集滿一組） |
| 3  | 門清自摸（取代門清＋自摸） |
| 4  | 碰碰胡、混一色、小三元 |
| 5  | 四暗刻 |
| 8  | 清一色、大三元、小四喜、五暗刻、八仙過海、七搶一、MIGI |
| 16 | 大四喜、字一色 |

MIGI：喊了 MIGI 的牌一定是門清，所以不另算門清或門清自摸；自摸照算 1 台。

同一手牌可能有好幾種拆法（例如 一一一二二二三三三萬 可以拆成三個刻子或三個順子），
全部拆法都算一次，取台數最高的。

莊家台（莊家 1 + 連 N 拉 N 2N）跟付錢的人有關，不在 score_hand 裡：
莊家胡的話三家都要付；別人胡的話只有莊家那筆要付。由 dealer_items() 給，env 結算時加。

輸贏點數：每筆支付 = 底 BASE_POINTS + 台數 × TAI_POINTS。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterator, Sequence

from .rules import is_winning_counts
from .tiles import FLOWER_BASE, NUM_TILE_TYPES

DRAGONS = (31, 32, 33)
WINDS = (27, 28, 29, 30)
BASE_POINTS = 3  # 底：每筆支付先付 3 點
TAI_POINTS = 1   # 每台 1 點

Item = tuple[str, int]


@dataclass
class WinContext:
    seat: int
    dealer: int
    round_wind: int                      # 27–30
    hand: Sequence[int]                  # 手上的牌（含胡的那張），長度 34
    melds: list[dict]
    flowers: list[int]
    winning_tile: int | None
    tsumo: bool
    migi: bool = False
    kong_replacement: bool = False       # 槓完補的牌自摸
    last_tile: bool = False              # 摸到牌牆最後一張（海底撈月）
    special: str | None = None           # "eight_flowers" | "seven_rob_one"
    east_seat: int | None = None         # 門風是東的人（在他面前開門）；沒給就用莊家
    items: list[Item] = field(default_factory=list)


def dealer_items(streak: int) -> list[Item]:
    """莊家台：莊家 1 台，連莊 N 次再加「連 N 拉 N」2N 台。"""
    items: list[Item] = [("莊家", 1)]
    if streak > 0:
        items.append((f"連{streak}拉{streak}", 2 * streak))
    return items


def payment_points(tai: int) -> int:
    return BASE_POINTS + TAI_POINTS * tai


def seat_wind(seat: int, east_seat: int) -> int:
    """門風：在誰面前開門，那家是東，往下家依序南西北；回傳牌 id 27–30。"""
    return 27 + (seat - east_seat) % 4


def _east(ctx: "WinContext") -> int:
    return ctx.dealer if ctx.east_seat is None else ctx.east_seat


# ------------------------------------------------------------------ 拆牌
def _sets(c: list[int]) -> Iterator[list[tuple[str, int]]]:
    i = next((k for k in range(NUM_TILE_TYPES) if c[k]), None)
    if i is None:
        yield []
        return
    if c[i] >= 3:
        c[i] -= 3
        for rest in _sets(c):
            yield [("trip", i)] + rest
        c[i] += 3
    if i < 27 and i % 9 <= 6 and c[i + 1] and c[i + 2]:
        c[i] -= 1
        c[i + 1] -= 1
        c[i + 2] -= 1
        for rest in _sets(c):
            yield [("seq", i)] + rest
        c[i] += 1
        c[i + 1] += 1
        c[i + 2] += 1


def decompositions(hand: Sequence[int]) -> list[tuple[int, list[tuple[str, int]]]]:
    """所有 (雀頭, [組...]) 拆法。"""
    c = [int(x) for x in hand]
    out = []
    for p in range(NUM_TILE_TYPES):
        if c[p] >= 2:
            c[p] -= 2
            for sets in _sets(c):
                out.append((p, sets))
            c[p] += 2
    return out


def waits(hand_before: Sequence[int], sets_needed: int) -> list[int]:
    """聽哪些牌（手上 3N+1 張時）。"""
    c = [int(x) for x in hand_before]
    out = []
    for t in range(NUM_TILE_TYPES):
        c[t] += 1
        if is_winning_counts(c, sets_needed):
            out.append(t)
        c[t] -= 1
    return out


def has_real_wait(hand_before: Sequence[int], sets_needed: int) -> bool:
    """聽牌而且等的牌還可能出現（只等手上已有 4 張的第 5 張不算）。"""
    return any(hand_before[t] < 4 for t in waits(hand_before, sets_needed))


# ------------------------------------------------------------------ 計台
def _common_items(ctx: WinContext, single_wait: bool) -> list[Item]:
    """跟拆法無關的台。"""
    items: list[Item] = []
    concealed = all(m["type"] == "kong_closed" for m in ctx.melds)

    if ctx.migi:
        items.append(("MIGI", 8))
        if ctx.tsumo:
            items.append(("自摸", 1))
    elif concealed and ctx.tsumo:
        items.append(("門清自摸", 3))
    elif concealed:
        items.append(("門清", 1))
    elif ctx.tsumo:
        items.append(("自摸", 1))

    if single_wait:
        items.append(("獨聽", 1))
    if ctx.tsumo and ctx.kong_replacement:
        items.append(("槓上開花", 1))
    if ctx.last_tile and ctx.tsumo:  # 台麻沒有河底撈魚
        items.append(("海底撈月", 1))

    w = (ctx.seat - _east(ctx)) % 4  # 正花跟門風一樣：東 1、南 2、西 3、北 4
    own = [f for f in ctx.flowers if f in (FLOWER_BASE + w, FLOWER_BASE + 4 + w)]
    if own:
        items.append(("正花", len(own)))
    for base, name in ((FLOWER_BASE, "花槓（春夏秋冬）"), (FLOWER_BASE + 4, "花槓（梅蘭竹菊）")):
        if all(base + k in ctx.flowers for k in range(4)):
            items.append((name, 2))
    return items


def _shape_items(ctx: WinContext, pair: int, sets: list[tuple[str, int]], single_wait: bool) -> list[Item]:
    """跟拆法有關的台。"""
    items: list[Item] = []
    before = list(ctx.hand)
    if ctx.winning_tile is not None:
        before[ctx.winning_tile] -= 1

    trips = [t for kind, t in sets if kind == "trip"]
    seqs = [t for kind, t in sets if kind == "seq"]
    for m in ctx.melds:
        if m["type"] == "chi":
            seqs.append(m["tiles"][0])
        else:
            trips.append(m["tiles"][0])

    # 暗刻：手上的刻子，加上暗槓；放槍胡時，被那張牌湊成的刻子不算暗刻
    concealed = sum(
        1 for kind, t in sets
        if kind == "trip" and (ctx.tsumo or t != ctx.winning_tile or before[t] >= 3)
    ) + sum(1 for m in ctx.melds if m["type"] == "kong_closed")

    # 三元牌
    dragons = [t for t in trips if t in DRAGONS]
    if len(dragons) == 3:
        items.append(("大三元", 8))
    elif len(dragons) == 2 and pair in DRAGONS:
        items.append(("小三元", 4))
    elif dragons:
        items.append(("三元牌", len(dragons)))

    # 風牌
    winds = {t for t in trips if t in WINDS}
    if len(winds) == 4:
        items.append(("大四喜", 16))
    elif len(winds) == 3 and pair in WINDS:
        items.append(("小四喜", 8))
    else:
        if seat_wind(ctx.seat, _east(ctx)) in winds:
            items.append(("門風", 1))
        if ctx.round_wind in winds:
            items.append(("圈風", 1))

    if not seqs:
        items.append(("碰碰胡", 4))
    if concealed >= 5:
        items.append(("五暗刻", 8))
    elif concealed == 4:
        items.append(("四暗刻", 5))
    elif concealed == 3:
        items.append(("三暗刻", 2))

    # 一色
    tiles = [pair] + trips + [s + k for s in seqs for k in range(3)]
    suits = {t // 9 for t in tiles if t < 27}
    has_honor = any(t >= 27 for t in tiles)
    if not suits:
        items.append(("字一色", 16))
    elif len(suits) == 1:
        items.append(("混一色", 4) if has_honor else ("清一色", 8))

    # 平胡：五組都是順子、沒有字牌也沒有花、放槍胡、不是獨聽
    if not trips and not has_honor and not ctx.flowers and not ctx.tsumo and not single_wait:
        items.append(("平胡", 2))

    open_melds = [m for m in ctx.melds if m["type"] != "kong_closed"]
    if len(open_melds) == 5 and not ctx.tsumo:
        items.append(("全求人", 2))
    return items


def score_hand(ctx: WinContext) -> dict:
    """回傳 {"tai": 總台數（不含莊家）, "items": [(台型, 台數), ...]}。"""
    if ctx.special == "eight_flowers":
        items = [("八仙過海", 8)]
    elif ctx.special == "seven_rob_one":
        items = [("七搶一", 8)]
    else:
        n = 5 - len(ctx.melds)
        single_wait = False
        if ctx.winning_tile is not None:
            before = list(ctx.hand)
            before[ctx.winning_tile] -= 1
            single_wait = len(waits(before, n)) == 1
        common = _common_items(ctx, single_wait)
        best: list[Item] | None = None
        for pair, sets in decompositions(ctx.hand):
            if len(sets) != n:
                continue
            shape = _shape_items(ctx, pair, sets, single_wait)
            if best is None or sum(t for _, t in shape) > sum(t for _, t in best):
                best = shape
        items = common + (best or [])
    return {"tai": sum(t for _, t in items), "items": [list(i) for i in items]}
