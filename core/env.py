"""台灣 16 張麻將牌局環境（W1 範圍）。

W1：洗牌、發牌、補花、摸打、自摸胡、流局。
W2：吃、碰、槓、放槍胡、回應優先權（胡 > 碰槓 > 吃）、台數。

Gym 式 API，介面 server、bot、批次模擬、之後的 DRL 訓練共用同一套：
    obs = env.reset(seed)
    mask = env.legal_actions(env.current)
    obs, rewards, done, info = env.step(action)

座位順序：seat + 1 是下家（右手邊），+2 對家，+3 上家（左手邊）。
"""
from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass, field
from enum import Enum

import numpy as np

from .rules import is_winning_counts
from .tiles import EAST, NUM_FLOWERS, NUM_TILE_TYPES, counts_to_tiles, build_wall, is_flower

NUM_SEATS = 4
HAND_SIZE = 16
RESERVED_TILES = 16  # 牌牆最後 16 張不摸，剩到這裡就流局

# ---- 動作編碼：固定 43 個，DRL 的 output layer 大小 ----
NUM_ACTIONS = 43
# 0-33: 打出第 i 種牌
A_CHI_LOW, A_CHI_MID, A_CHI_HIGH = 34, 35, 36
A_PON = 37
A_KONG_OPEN, A_KONG_ADD, A_KONG_CLOSED = 38, 39, 40
A_WIN = 41
A_PASS = 42

ACTION_NAMES = {
    A_CHI_LOW: "吃（低）", A_CHI_MID: "吃（中）", A_CHI_HIGH: "吃（高）",
    A_PON: "碰", A_KONG_OPEN: "明槓", A_KONG_ADD: "加槓", A_KONG_CLOSED: "暗槓",
    A_WIN: "胡", A_PASS: "過",
}


class Phase(str, Enum):
    DISCARD = "discard"    # 輪到 current 摸完牌，要打牌（或自摸、暗槓）
    RESPONSE = "response"  # W2：有人打牌後，其他家決定吃碰槓胡或過
    END = "end"


@dataclass
class Player:
    hand: np.ndarray = field(default_factory=lambda: np.zeros(NUM_TILE_TYPES, dtype=np.int8))
    flowers: list[int] = field(default_factory=list)
    melds: list[dict] = field(default_factory=list)  # W2: {"type": "pon", "tiles": [...], "from": seat}
    discards: list[int] = field(default_factory=list)

    @property
    def hand_size(self) -> int:
        return int(self.hand.sum())


class MahjongEnv:
    def __init__(self, reserved_tiles: int = RESERVED_TILES):
        # 剩餘牌數 > reserved 才能摸，花牌最多 8 張，保證補花一定補得到
        assert reserved_tiles >= NUM_FLOWERS
        self.reserved_tiles = reserved_tiles
        self.phase = Phase.END
        self.result: dict | None = None
        self.current = 0

    # ------------------------------------------------------------------ API
    def reset(self, seed: int | None = None, dealer: int = 0, round_wind: int = EAST) -> dict:
        self.rng = random.Random(seed)
        wall = build_wall()
        self.rng.shuffle(wall)
        self.wall: deque[int] = deque(wall)
        self.players = [Player() for _ in range(NUM_SEATS)]
        self.dealer = dealer
        self.round_wind = round_wind
        self.turn = 0
        self.last_drawn: int | None = None
        self.just_drew = False
        self.log: list[dict] = []
        self.result = None
        self.phase = Phase.DISCARD

        # 發牌：從莊家開始輪流，每人 16 張；摸到花牌立刻補（從牌尾補）
        for _ in range(HAND_SIZE):
            for i in range(NUM_SEATS):
                seat = (dealer + i) % NUM_SEATS
                t = self._receive(seat, from_back=False)
                self.players[seat].hand[t] += 1
        self.log.append({"type": "deal_done", "dealer": dealer})

        # 開門：莊家摸第 17 張
        self.current = dealer
        self._draw(dealer)
        return self.observe(self.current)

    @property
    def done(self) -> bool:
        return self.phase == Phase.END

    def legal_actions(self, seat: int) -> np.ndarray:
        mask = np.zeros(NUM_ACTIONS, dtype=bool)
        if self.done or seat != self.current:
            return mask
        if self.phase == Phase.DISCARD:
            p = self.players[seat]
            mask[:NUM_TILE_TYPES] = p.hand > 0
            if self.just_drew and is_winning_counts(p.hand, num_sets=5 - len(p.melds)):
                mask[A_WIN] = True
            # W2：暗槓、加槓
        return mask

    def step(self, action: int):
        if self.done:
            raise RuntimeError("牌局已結束，請先呼叫 reset()")
        seat = self.current
        action = int(action)
        if not (0 <= action < NUM_ACTIONS) or not self.legal_actions(seat)[action]:
            raise ValueError(f"座位 {seat} 不能執行動作 {action}")

        p = self.players[seat]
        if action == A_WIN:
            self._end(winner=seat, reason="tsumo")
        elif action < NUM_TILE_TYPES:
            tsumogiri = self.just_drew and action == self.last_drawn
            p.hand[action] -= 1
            p.discards.append(action)
            self.log.append({"type": "discard", "seat": seat, "tile": action, "tsumogiri": tsumogiri})
            self.just_drew = False
            self.last_drawn = None
            # W2：這裡改成進入 RESPONSE phase，讓其他三家決定吃碰槓胡
            self.current = (seat + 1) % NUM_SEATS
            self._draw(self.current)

        rewards = self._rewards() if self.done else np.zeros(NUM_SEATS, dtype=np.float32)
        return self.observe(self.current), rewards, self.done, {"result": self.result}

    def observe(self, seat: int, reveal_all: bool = False) -> dict:
        """seat 視角能看到的資訊。別家手牌只給張數，除非 reveal_all。"""
        ps = self.players
        me = ps[seat]
        my_turn = (not self.done) and seat == self.current
        return {
            "seat": seat,
            "current": None if self.done else self.current,
            "phase": self.phase.value,
            "dealer": self.dealer,
            "round_wind": self.round_wind,
            "turn": self.turn,
            "wall_remaining": len(self.wall),
            "live_remaining": max(0, len(self.wall) - self.reserved_tiles),
            "hand": counts_to_tiles(me.hand),
            "hand_counts": me.hand.astype(int).tolist(),
            "last_drawn": self.last_drawn if (my_turn and self.just_drew) else None,
            "hand_sizes": [q.hand_size for q in ps],
            "flowers": [list(q.flowers) for q in ps],
            "melds": [list(q.melds) for q in ps],
            "discards": [list(q.discards) for q in ps],
            "all_hands": [counts_to_tiles(q.hand) for q in ps] if reveal_all else None,
            "result": self.result,
        }

    def total_tiles(self) -> int:
        """所有位置的牌加起來，任何時刻都必須是 144。測試用。"""
        n = len(self.wall)
        for p in self.players:
            n += p.hand_size + len(p.discards) + len(p.flowers)
            n += sum(len(m["tiles"]) for m in p.melds)
        return n

    # -------------------------------------------------------------- 內部
    def _take(self, from_back: bool) -> int:
        return self.wall.pop() if from_back else self.wall.popleft()

    def _receive(self, seat: int, from_back: bool) -> int:
        """拿一張牌；是花牌就亮出來並從牌尾補，直到拿到非花牌。"""
        t = self._take(from_back)
        while is_flower(t):
            self.players[seat].flowers.append(t)
            self.log.append({"type": "flower", "seat": seat, "tile": t})
            t = self._take(from_back=True)
        return t

    def _draw(self, seat: int) -> None:
        if len(self.wall) <= self.reserved_tiles:
            self._end(winner=None, reason="exhaustive")
            return
        t = self._receive(seat, from_back=False)
        self.players[seat].hand[t] += 1
        self.last_drawn = t
        self.just_drew = True
        self.turn += 1
        self.log.append({"type": "draw", "seat": seat, "tile": t})

    def _end(self, winner: int | None, reason: str) -> None:
        self.phase = Phase.END
        self.result = {
            "winner": winner,
            "reason": reason,  # "tsumo" | "exhaustive"；W2 加 "ron"
            "winning_tile": self.last_drawn if winner is not None else None,
            "turn": self.turn,
        }
        self.log.append({"type": "end", **self.result})

    def _rewards(self) -> np.ndarray:
        """W1 暫用：胡的人 +1，其餘 0。W2 改成依台數計分。"""
        r = np.zeros(NUM_SEATS, dtype=np.float32)
        if self.result and self.result["winner"] is not None:
            r[self.result["winner"]] = 1.0
        return r
