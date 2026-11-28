"""向聽數的正確性。

1. 完成的牌：向聽數 -1 ⇔ 胡牌判定為真
2. 聽牌：向聽數 0 ⇔ 存在某張牌摸進來就胡（暴力檢查 34 種）
3. 局部一致：任何「摸一張打一張」最多只能讓向聽數少 1，而且一定有一種換法能少 1
   有了 1、2 當起點，3 保證整個函式等於「最少換幾張牌能聽牌」的真正定義。
"""
import random

import pytest

from core.rules import is_winning_counts
from core.shanten import shanten, useful_tiles
from core.tiles import build_wall, tiles_to_counts

WIN_17 = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 26, 26]
WAIT_S9 = WIN_17[:-1]  # 等九條單吊


def counts(tiles):
    return [int(x) for x in tiles_to_counts(tiles)]


def random_hand(rng, size):
    wall = [t for t in build_wall() if t < 34]
    rng.shuffle(wall)
    return counts(wall[:size])


def near_win_hand(rng, n_sets=5, removals=1):
    """從一手胡牌拿掉幾張、補上隨機牌，做出向聽數低的手牌。"""
    while True:
        c = [0] * 34
        for _ in range(n_sets):
            if rng.random() < 0.6:
                s = rng.randrange(3)
                k = rng.randrange(7)
                for d in range(3):
                    c[s * 9 + k + d] += 1
            else:
                c[rng.randrange(34)] += 3
        c[rng.randrange(34)] += 2
        if max(c) > 4:
            continue
        tiles = [t for t in range(34) for _ in range(c[t])]
        rng.shuffle(tiles)
        tiles = tiles[removals:]
        for _ in range(removals - 1):
            tiles.append(rng.randrange(34))
        c = counts(tiles)
        if max(c) <= 4:
            return c


def test_known_hands():
    assert shanten(counts(WIN_17), 5) == -1
    assert shanten(counts(WAIT_S9), 5) == 0
    assert useful_tiles(counts(WAIT_S9), 5) == [26]
    # 七對子不是台麻的胡牌型：八個對子 + 一張，不是聽牌
    pairs = counts([0, 0, 2, 2, 4, 4, 9, 9, 11, 11, 13, 13, 18, 18, 20, 20, 27])
    assert shanten(pairs, 5) > 0


def test_after_melds():
    # 副露兩組之後，手上 10 張 = 3 組 + 1 對要的 3N+1 型
    hand = counts([0, 1, 2, 9, 10, 11, 18, 19, 20, 27])
    assert shanten(hand, 3) == 0
    assert useful_tiles(hand, 3) == [27]


def test_minus_one_matches_win_check():
    rng = random.Random(1)
    for _ in range(400):
        c = near_win_hand(rng, removals=0) if rng.random() < 0.5 else random_hand(rng, 17)
        assert (shanten(c, 5) == -1) == is_winning_counts(c, 5)


def is_tenpai_bruteforce(c, n):
    for t in range(34):
        c[t] += 1
        ok = is_winning_counts(c, n)
        c[t] -= 1
        if ok:
            return True
    return False


@pytest.mark.parametrize("seed", range(4))
def test_zero_matches_bruteforce_tenpai(seed):
    rng = random.Random(seed)
    for _ in range(150):
        c = near_win_hand(rng, removals=rng.choice([1, 2]))
        assert (shanten(c, 5) == 0) == is_tenpai_bruteforce(c, 5), c


def test_one_exchange_changes_shanten_by_at_most_one():
    rng = random.Random(7)
    for _ in range(60):
        c = near_win_hand(rng, removals=rng.choice([1, 2, 3, 4])) if rng.random() < 0.7 else random_hand(rng, 16)
        s = shanten(c, 5)
        best = s
        for draw in range(34):
            if c[draw] >= 4:
                continue
            c[draw] += 1
            for disc in range(34):
                if c[disc] == 0:
                    continue
                c[disc] -= 1
                s2 = shanten(c, 5)
                c[disc] += 1
                assert s2 >= s - 1, (c, draw, disc)
                best = min(best, s2)
            c[draw] -= 1
        if s > 0:
            assert best == s - 1


def test_useful_tiles_really_reduce_shanten():
    rng = random.Random(3)
    for _ in range(80):
        c = near_win_hand(rng, removals=rng.choice([1, 2, 3]))
        s = shanten(c, 5)
        useful = set(useful_tiles(c, 5))
        for t in range(34):
            if c[t] >= 4:
                continue
            c[t] += 1
            assert (shanten(c, 5) < s) == (t in useful)
            c[t] -= 1
