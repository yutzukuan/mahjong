"""牌的編碼。

0-8    一萬 ~ 九萬
9-17   一筒 ~ 九筒
18-26  一條 ~ 九條
27-33  東 南 西 北 中 發 白
34-41  春 夏 秋 冬 梅 蘭 竹 菊（花牌，永遠不進手牌的 counts）

手牌一律用長度 34 的 counts 陣列表示：counts[i] = 第 i 種牌的張數。
"""
from __future__ import annotations

import numpy as np

NUM_TILE_TYPES = 34
NUM_FLOWERS = 8
FLOWER_BASE = 34
TOTAL_TILES = NUM_TILE_TYPES * 4 + NUM_FLOWERS  # 144

_NUMS = "一二三四五六七八九"
_SUITS = "萬筒條"
HONOR_NAMES = ["東", "南", "西", "北", "中", "發", "白"]
FLOWER_NAMES = ["春", "夏", "秋", "冬", "梅", "蘭", "竹", "菊"]

TILE_NAMES: list[str] = (
    [f"{_NUMS[n]}{_SUITS[s]}" for s in range(3) for n in range(9)]
    + HONOR_NAMES
    + FLOWER_NAMES
)

EAST, SOUTH, WEST, NORTH = 27, 28, 29, 30


def is_flower(t: int) -> bool:
    return t >= FLOWER_BASE


def is_suited(t: int) -> bool:
    return 0 <= t < 27


def is_honor(t: int) -> bool:
    return 27 <= t < NUM_TILE_TYPES


def tile_name(t: int) -> str:
    return TILE_NAMES[t]


def build_wall() -> list[int]:
    """未洗的 144 張牌。"""
    wall = [t for t in range(NUM_TILE_TYPES) for _ in range(4)]
    wall += list(range(FLOWER_BASE, FLOWER_BASE + NUM_FLOWERS))
    return wall


def counts_to_tiles(counts) -> list[int]:
    """counts 陣列轉成排序好的牌 id 清單。"""
    return [t for t in range(NUM_TILE_TYPES) for _ in range(int(counts[t]))]


def tiles_to_counts(tiles) -> np.ndarray:
    c = np.zeros(NUM_TILE_TYPES, dtype=np.int8)
    for t in tiles:
        c[t] += 1
    return c
