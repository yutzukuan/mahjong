"""台灣 16 張麻將牌局環境。

W1：洗牌、發牌、補花、摸打、自摸胡、流局。
W2：吃、碰、明槓、暗槓、加槓、放槍胡、回應優先權。
之後：台數計算、搶槓胡、八仙過海、七搶一。

Gym 式 API，介面 server、bot、批次模擬、之後的 DRL 訓練共用同一套：
    obs = env.reset(seed)
    mask = env.legal_actions(env.current)
    obs, rewards, done, info = env.step(action)

一律只有 env.current 這一個座位需要決定動作。有人打牌後，可以吃碰槓胡的人
會依序變成 current 各回答一次，全部回答完才依優先權結算。

座位順序：seat + 1 是下家（右手邊），+2 對家，+3 上家（左手邊）。
"""
from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass, field
from enum import Enum

import numpy as np

from .rules import is_winning_counts
from .tiles import EAST, NUM_FLOWERS, NUM_TILE_TYPES, build_wall, counts_to_tiles, is_flower

NUM_SEATS = 4
HAND_SIZE = 16
RESERVED_TILES = 16  # 牌牆最後 16 張不摸，剩到這裡就流局

# ---- 動作編碼：固定 43 個，DRL 的 output layer 大小 ----
NUM_ACTIONS = 43
# 0-33: 打出第 i 種牌
A_CHI_LOW, A_CHI_MID, A_CHI_HIGH = 34, 35, 36  # 被吃的牌在順子的 低 / 中 / 高 位置
A_PON = 37
A_KONG_OPEN, A_KONG_ADD, A_KONG_CLOSED = 38, 39, 40
A_WIN = 41
A_PASS = 42

CHI_ACTIONS = (A_CHI_LOW, A_CHI_MID, A_CHI_HIGH)
ACTION_NAMES = {
    A_CHI_LOW: "吃", A_CHI_MID: "吃", A_CHI_HIGH: "吃",
    A_PON: "碰", A_KONG_OPEN: "槓", A_KONG_ADD: "加槓", A_KONG_CLOSED: "暗槓",
    A_WIN: "胡", A_PASS: "過",
}


def chi_tiles(action: int, t: int) -> list[int]:
    """吃 t 這張牌時，組成的順子（由小到大）。"""
    offset = {A_CHI_LOW: 0, A_CHI_MID: 1, A_CHI_HIGH: 2}[action]
    start = t - offset
    return [start, start + 1, start + 2]


class Phase(str, Enum):
    DISCARD = "discard"    # current 要打牌（剛摸牌時也可以自摸、暗槓、加槓）
    RESPONSE = "response"  # 有人打牌，current 決定要不要吃碰槓胡
    END = "end"


@dataclass
class Player:
    hand: np.ndarray = field(default_factory=lambda: np.zeros(NUM_TILE_TYPES, dtype=np.int8))
    flowers: list[int] = field(default_factory=list)
    melds: list[dict] = field(default_factory=list)  # {"type": "pon", "tiles": [...], "from": seat}
    discards: list[int] = field(default_factory=list)

    @property
    def hand_size(self) -> int:
        return int(self.hand.sum())

    @property
    def sets_needed(self) -> int:
        """手牌還要湊幾組才能胡（副露的每一組都算已完成）。"""
        return 5 - len(self.melds)


class MahjongEnv:
    def __init__(self, reserved_tiles: int = RESERVED_TILES):
        # 剩餘牌數 > reserved 才能摸，花牌最多 8 張，保證補花一定補得到
        assert reserved_tiles >= NUM_FLOWERS
        self.reserved_tiles = reserved_tiles
        self.phase = Phase.END
        self.result: dict | None = None
        self.current = 0
        self.pending: dict | None = None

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
        self.pending = None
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
        if self.phase == Phase.RESPONSE:
            return self._response_mask(seat, self.pending["tile"], self.pending["from"])

        p = self.players[seat]
        mask[:NUM_TILE_TYPES] = p.hand > 0
        if self.just_drew:
            if is_winning_counts(p.hand, p.sets_needed):
                mask[A_WIN] = True
            can_replace = len(self.wall) > self.reserved_tiles
            if can_replace and self._closed_kong_tiles(seat):
                mask[A_KONG_CLOSED] = True
            if can_replace and self._add_kong_tiles(seat):
                mask[A_KONG_ADD] = True
        return mask

    def step(self, action: int):
        if self.done:
            raise RuntimeError("牌局已結束，請先呼叫 reset()")
        seat = self.current
        action = int(action)
        if not (0 <= action < NUM_ACTIONS) or not self.legal_actions(seat)[action]:
            raise ValueError(f"座位 {seat} 在 {self.phase.value} 階段不能執行動作 {action}")

        if self.phase == Phase.RESPONSE:
            self._respond(seat, action)
        elif action == A_WIN:
            self._end(winner=seat, reason="tsumo", winning_tile=self.last_drawn)
        elif action == A_KONG_CLOSED:
            self._closed_kong(seat)
        elif action == A_KONG_ADD:
            self._add_kong(seat)
        else:
            self._discard(seat, action)

        rewards = self._rewards() if self.done else np.zeros(NUM_SEATS, dtype=np.float32)
        return self.observe(self.current), rewards, self.done, {"result": self.result}

    def observe(self, seat: int, reveal_all: bool = False) -> dict:
        """seat 視角能看到的資訊。別家手牌只給張數、暗槓不給牌，除非 reveal_all。"""
        ps = self.players
        me = ps[seat]
        my_turn = (not self.done) and seat == self.current

        def melds_of(s: int) -> list[dict]:
            out = []
            for m in ps[s].melds:
                if m["type"] == "kong_closed" and s != seat and not reveal_all:
                    out.append({"type": "kong_closed", "tiles": None, "from": s})
                else:
                    out.append(dict(m))
            return out

        return {
            "seat": seat,
            "current": None if self.done else self.current,
            "phase": self.phase.value,
            "pending": (
                {"tile": self.pending["tile"], "from": self.pending["from"]}
                if self.phase == Phase.RESPONSE else None
            ),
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
            "melds": [melds_of(s) for s in range(NUM_SEATS)],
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

    # ------------------------------------------------------ 打牌與回應
    def _discard(self, seat: int, t: int) -> None:
        p = self.players[seat]
        tsumogiri = self.just_drew and t == self.last_drawn
        p.hand[t] -= 1
        p.discards.append(t)
        self.log.append({"type": "discard", "seat": seat, "tile": t, "tsumogiri": tsumogiri})
        self.just_drew = False
        self.last_drawn = None

        # 依離打牌者的距離，找出有吃碰槓胡可選的人
        queue = [
            r for r in ((seat + k) % NUM_SEATS for k in (1, 2, 3))
            if self._response_mask(r, t, seat)[:A_PASS].any()
        ]
        if queue:
            self.pending = {"tile": t, "from": seat, "queue": queue, "choices": {}}
            self.phase = Phase.RESPONSE
            self.current = queue[0]
        else:
            self._next_draw(seat)

    def _response_mask(self, seat: int, t: int, discarder: int) -> np.ndarray:
        mask = np.zeros(NUM_ACTIONS, dtype=bool)
        mask[A_PASS] = True
        p = self.players[seat]
        h = p.hand

        with_t = h.copy()
        with_t[t] += 1
        if is_winning_counts(with_t, p.sets_needed):
            mask[A_WIN] = True
        if h[t] >= 2:
            mask[A_PON] = True
        if h[t] >= 3 and len(self.wall) > self.reserved_tiles:
            mask[A_KONG_OPEN] = True

        # 吃：只有下家能吃，而且只能吃數牌
        if seat == (discarder + 1) % NUM_SEATS and t < 27:
            r = t % 9
            if r <= 6 and h[t + 1] and h[t + 2]:
                mask[A_CHI_LOW] = True
            if 1 <= r <= 7 and h[t - 1] and h[t + 1]:
                mask[A_CHI_MID] = True
            if r >= 2 and h[t - 2] and h[t - 1]:
                mask[A_CHI_HIGH] = True
        return mask

    def _respond(self, seat: int, action: int) -> None:
        pd = self.pending
        pd["choices"][seat] = action
        pd["queue"].pop(0)
        if pd["queue"]:
            self.current = pd["queue"][0]
        else:
            self._resolve()

    def _resolve(self) -> None:
        """所有人都回答完，依 胡 > 碰槓 > 吃 結算。同時胡由最靠近放槍者的下家優先。"""
        pd = self.pending
        t, d, choices = pd["tile"], pd["from"], pd["choices"]
        self.pending = None
        order = [(d + k) % NUM_SEATS for k in (1, 2, 3)]

        winners = [s for s in order if choices.get(s) == A_WIN]
        if winners:
            w = winners[0]
            self.players[d].discards.pop()
            self.players[w].hand[t] += 1
            self.log.append({"type": "ron", "seat": w, "from": d, "tile": t})
            self._end(winner=w, reason="ron", winning_tile=t, loser=d)
            return

        for s in order:
            if choices.get(s) in (A_PON, A_KONG_OPEN):
                self._claim(s, d, t, choices[s])
                return

        chi_seat = order[0]
        if choices.get(chi_seat) in CHI_ACTIONS:
            self._claim(chi_seat, d, t, choices[chi_seat])
            return

        self._next_draw(d)

    def _claim(self, seat: int, discarder: int, t: int, action: int) -> None:
        """把打出的牌拿進來組成副露，輪到 seat。"""
        p = self.players[seat]
        self.players[discarder].discards.pop()
        if action == A_PON:
            p.hand[t] -= 2
            meld = {"type": "pon", "tiles": [t, t, t], "from": discarder}
        elif action == A_KONG_OPEN:
            p.hand[t] -= 3
            meld = {"type": "kong_open", "tiles": [t, t, t, t], "from": discarder}
        else:
            tiles = chi_tiles(action, t)
            for x in tiles:
                if x != t:
                    p.hand[x] -= 1
            meld = {"type": "chi", "tiles": tiles, "from": discarder, "called": t}
        p.melds.append(meld)
        self.log.append({"type": meld["type"], "seat": seat, "from": discarder, "tile": t, "tiles": meld["tiles"]})

        self.phase = Phase.DISCARD
        self.current = seat
        self.just_drew = False
        self.last_drawn = None
        if action == A_KONG_OPEN:
            self._draw_replacement(seat)

    # ------------------------------------------------------------ 槓
    def _closed_kong_tiles(self, seat: int) -> list[int]:
        return [int(x) for x in np.flatnonzero(self.players[seat].hand == 4)]

    def _add_kong_tiles(self, seat: int) -> list[int]:
        p = self.players[seat]
        return [m["tiles"][0] for m in p.melds if m["type"] == "pon" and p.hand[m["tiles"][0]] >= 1]

    def _pick(self, candidates: list[int]) -> int:
        """動作編碼只有一個暗槓 / 加槓，有多個可選時：剛摸的那張優先，否則選編號最小的。"""
        return self.last_drawn if self.last_drawn in candidates else min(candidates)

    def _closed_kong(self, seat: int) -> None:
        t = self._pick(self._closed_kong_tiles(seat))
        p = self.players[seat]
        p.hand[t] -= 4
        p.melds.append({"type": "kong_closed", "tiles": [t, t, t, t], "from": seat})
        self.log.append({"type": "kong_closed", "seat": seat, "tile": t})
        self._draw_replacement(seat)

    def _add_kong(self, seat: int) -> None:
        t = self._pick(self._add_kong_tiles(seat))
        p = self.players[seat]
        p.hand[t] -= 1
        for m in p.melds:
            if m["type"] == "pon" and m["tiles"][0] == t:
                m["type"] = "kong_add"
                m["tiles"] = [t, t, t, t]
                break
        self.log.append({"type": "kong_add", "seat": seat, "tile": t})
        self._draw_replacement(seat)

    # -------------------------------------------------------------- 摸牌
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

    def _next_draw(self, discarder: int) -> None:
        self.phase = Phase.DISCARD
        self.current = (discarder + 1) % NUM_SEATS
        self._draw(self.current)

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

    def _draw_replacement(self, seat: int) -> None:
        """槓之後從牌尾補一張（宣告槓之前已確認牌牆夠）。"""
        t = self._receive(seat, from_back=True)
        self.players[seat].hand[t] += 1
        self.last_drawn = t
        self.just_drew = True
        self.log.append({"type": "draw", "seat": seat, "tile": t, "replacement": True})

    # -------------------------------------------------------------- 結束
    def _end(self, winner: int | None, reason: str,
             winning_tile: int | None = None, loser: int | None = None) -> None:
        self.phase = Phase.END
        self.pending = None
        self.result = {
            "winner": winner,
            "reason": reason,  # "tsumo" | "ron" | "exhaustive"
            "winning_tile": winning_tile,
            "loser": loser,
            "turn": self.turn,
        }
        self.log.append({"type": "end", **self.result})

    def _rewards(self) -> np.ndarray:
        """暫用計分（之後改成台數）：自摸 +1 / 其他三家各 -1/3；放槍胡 +1 / 放槍者 -1。"""
        r = np.zeros(NUM_SEATS, dtype=np.float32)
        res = self.result
        if not res or res["winner"] is None:
            return r
        w = res["winner"]
        if res["reason"] == "ron":
            r[w], r[res["loser"]] = 1.0, -1.0
        else:
            r[:] = -1.0 / 3
            r[w] = 1.0
        return r
