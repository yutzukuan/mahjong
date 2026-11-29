"""台灣 16 張麻將牌局環境。

W1：洗牌、發牌、補花、摸打、自摸胡、流局。
W2：吃、碰、明槓、暗槓、加槓、放槍胡、回應優先權、台數、MIGI、一炮三響、
    八仙過海、七搶一、莊家／連莊台（莊家輪替見 core/match.py）。
尚未實作：搶槓胡。

Gym 式 API，介面 server、bot、批次模擬、之後的 DRL 訓練共用同一套：
    obs = env.reset(seed)
    mask = env.legal_actions(env.current)
    obs, rewards, done, info = env.step(action)

一律只有 env.current 這一個座位需要決定動作。有人打牌後，可以吃碰槓胡的人
依優先權（能胡 → 能碰槓 → 只能吃，同級離打牌者近的先）變成 current 回答；
有人碰了，只能吃的人就不用問；有人胡了，不能胡的人就不用問。全部回答完才結算。

座位順序：seat + 1 是下家（右手邊），+2 對家，+3 上家（左手邊）。

規則
- 同一張牌兩家胡：截胡，離放槍者最近的下家胡。三家都胡：一炮三響，三家都算胡。
- MIGI：全場打出的牌還不到 8 張、而且全場沒人吃碰槓（含暗槓）時，打出某張牌後能聽牌
  就可以喊。先送 A_MIGI，再打一張讓自己聽牌的牌。喊完牌就鎖住：只能摸什麼打什麼，
  也不能吃碰槓；遇到胡的牌一定要胡（不能過水）。胡了加 8 台。
- 八仙過海：一個人集滿 8 張花直接胡。七搶一：有人手上 7 張花，別人摸到第 8 張，
  7 張花的人胡，摸到的人賠。
"""
from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass, field
from enum import Enum

import numpy as np

from .rules import is_winning_counts
from .scoring import WinContext, dealer_items, has_real_wait, payment_points, score_hand
from .shanten import shanten
from .tiles import (
    EAST, NUM_FLOWERS, NUM_TILE_TYPES, build_wall, counts_to_tiles, is_flower,
)

NUM_SEATS = 4
HAND_SIZE = 16
RESERVED_TILES = 16  # 牌牆最後 16 張不摸，剩到這裡就流局
MIGI_DISCARD_LIMIT = 8  # 全場打出的牌少於這個數字時才能喊 MIGI

# ---- 動作編碼：44 個，DRL 的 output layer 大小（0–42 和 W1 相同，43 是 W2 加的 MIGI）----
NUM_ACTIONS = 44
# 0-33: 打出第 i 種牌
A_CHI_LOW, A_CHI_MID, A_CHI_HIGH = 34, 35, 36  # 被吃的牌在順子的 低 / 中 / 高 位置
A_PON = 37
A_KONG_OPEN, A_KONG_ADD, A_KONG_CLOSED = 38, 39, 40
A_WIN = 41
A_PASS = 42
A_MIGI = 43

CHI_ACTIONS = (A_CHI_LOW, A_CHI_MID, A_CHI_HIGH)
ACTION_NAMES = {
    A_CHI_LOW: "吃", A_CHI_MID: "吃", A_CHI_HIGH: "吃",
    A_PON: "碰", A_KONG_OPEN: "槓", A_KONG_ADD: "加槓", A_KONG_CLOSED: "暗槓",
    A_WIN: "胡", A_PASS: "過", A_MIGI: "MIGI",
}


def chi_tiles(action: int, t: int) -> list[int]:
    """吃 t 這張牌時，組成的順子（由小到大）。"""
    offset = {A_CHI_LOW: 0, A_CHI_MID: 1, A_CHI_HIGH: 2}[action]
    start = t - offset
    return [start, start + 1, start + 2]


class Phase(str, Enum):
    DISCARD = "discard"    # current 要打牌（剛摸牌時也可以自摸、暗槓、加槓、喊 MIGI）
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
    def reset(self, seed: int | None = None, dealer: int = 0, round_wind: int = EAST,
              streak: int = 0) -> dict:
        """streak：莊家已經連莊幾次（連 N 拉 N 用）。一將裡的輪替由 core.match.Match 決定。"""
        self.rng = random.Random(seed)
        wall = build_wall()
        self.rng.shuffle(wall)
        self.wall: deque[int] = deque(wall)
        # 擲骰開門：只影響牌墩的畫法（從哪裡開始摸），不影響牌序，同一個 seed 發的牌不變
        self.dice = [self.rng.randint(1, 6) for _ in range(3)]
        self.front_taken = 0              # 從牌頭摸走幾張
        self.back_taken = 0               # 從牌尾補走幾張（補花、槓）
        self.players = [Player() for _ in range(NUM_SEATS)]
        self.dealer = dealer
        self.round_wind = round_wind
        self.streak = streak
        self.turn = 0
        self.last_drawn: int | None = None
        self.just_drew = False
        self.replacement = False          # 剛摸的牌是槓完補的（槓上開花用）
        self.pending = None
        self.discard_count = 0            # 全場打出幾張牌（MIGI 用）
        self.any_meld = False             # 全場有沒有人吃碰槓過（MIGI 用）
        self.migi = [False] * NUM_SEATS   # 誰已經喊了 MIGI（牌鎖住）
        self.migi_pending: int | None = None  # 送了 A_MIGI、還沒打牌的人
        self.log: list[dict] = []
        self.result = None
        self.phase = Phase.DISCARD

        # 發牌：從莊家開始輪流，每人 16 張；摸到花牌立刻補（從牌尾補）
        for _ in range(HAND_SIZE):
            for i in range(NUM_SEATS):
                seat = (dealer + i) % NUM_SEATS
                t = self._receive(seat, from_back=False)
                if t is None:  # 發牌中就八仙過海或七搶一
                    return self.observe(seat)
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
        can_win = self.just_drew and is_winning_counts(p.hand, p.sets_needed)

        if self.migi[seat]:
            # 已喊 MIGI：能胡就一定要胡，否則只能打剛摸到的牌
            if can_win:
                mask[A_WIN] = True
            else:
                mask[self.last_drawn] = True
            return mask

        if self.migi_pending == seat:
            # 正在喊 MIGI：只能打讓自己聽牌的牌
            for d in self._tenpai_discards(seat):
                mask[d] = True
            return mask

        mask[:NUM_TILE_TYPES] = p.hand > 0
        if self.just_drew:
            if can_win:
                mask[A_WIN] = True
            can_replace = len(self.wall) > self.reserved_tiles
            if can_replace and self._closed_kong_tiles(seat):
                mask[A_KONG_CLOSED] = True
            if can_replace and self._add_kong_tiles(seat):
                mask[A_KONG_ADD] = True
            if self._can_migi(seat):
                mask[A_MIGI] = True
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
            self._end(
                winners=[seat], reason="tsumo", winning_tile=self.last_drawn,
                last_tile=len(self.wall) <= self.reserved_tiles,
            )
        elif action == A_MIGI:
            self.migi_pending = seat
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
            "streak": self.streak,
            "turn": self.turn,
            "wall_remaining": len(self.wall),
            "live_remaining": max(0, len(self.wall) - self.reserved_tiles),
            "discard_count": self.discard_count,
            "wall_info": self.wall_info(),
            "hand": counts_to_tiles(me.hand),
            "hand_counts": me.hand.astype(int).tolist(),
            "last_drawn": self.last_drawn if (my_turn and self.just_drew) else None,
            "hand_sizes": [q.hand_size for q in ps],
            "flowers": [list(q.flowers) for q in ps],
            "melds": [melds_of(s) for s in range(NUM_SEATS)],
            "discards": [list(q.discards) for q in ps],
            "migi": list(self.migi),
            "migi_pending": self.migi_pending == seat,
            "all_hands": [counts_to_tiles(q.hand) for q in ps] if reveal_all else None,
            "result": self.result,
        }

    @property
    def open_seat(self) -> int:
        """在誰面前開門。這家的門風是東，往下家依序南、西、北；正花也照這個算。"""
        return (self.dealer + sum(self.dice) - 1) % NUM_SEATS

    def wall_info(self) -> dict:
        """畫牌墩用。

        四家面前各一道 18 墩（每墩上下兩張）。骰子點數和從莊家開始逆時針數
        （莊家 1、下家 2、對家 3、上家 4、莊家 5…）決定在誰面前開門，
        再從那道牌墩的右端（以牌墩主人看）數過點數那麼多墩，從下一墩開始順時針摸。
        開門處右邊的牌墩就是牌尾，補花、槓從那裡補。
        """
        total = sum(self.dice)
        return {
            "dice": list(self.dice),
            "open_seat": self.open_seat,
            "open_stack": total,
            "front_taken": self.front_taken,
            "back_taken": self.back_taken,
            "reserved": self.reserved_tiles,
        }

    def total_tiles(self) -> int:
        """所有位置的牌加起來，任何時刻都必須是 144。測試用。"""
        n = len(self.wall)
        for p in self.players:
            n += p.hand_size + len(p.discards) + len(p.flowers)
            n += sum(len(m["tiles"]) for m in p.melds)
        return n

    # ------------------------------------------------------------ MIGI
    def _tenpai_discards(self, seat: int) -> list[int]:
        """打哪些牌之後會聽牌。只等手上已有 4 張的牌（不存在的第 5 張）不算聽牌。"""
        h = self.players[seat].hand.astype(int).tolist()
        out = []
        for d in range(NUM_TILE_TYPES):
            if h[d]:
                h[d] -= 1
                if shanten(h, 5) == 0 and has_real_wait(h, 5):
                    out.append(d)
                h[d] += 1
        return out

    def _can_migi(self, seat: int) -> bool:
        return (
            not self.migi[seat]
            and self.migi_pending is None
            and not self.any_meld
            and self.discard_count < MIGI_DISCARD_LIMIT
            and bool(self._tenpai_discards(seat))
        )

    # ------------------------------------------------------ 打牌與回應
    def _discard(self, seat: int, t: int) -> None:
        p = self.players[seat]
        tsumogiri = self.just_drew and t == self.last_drawn
        p.hand[t] -= 1
        p.discards.append(t)
        self.discard_count += 1
        self.log.append({"type": "discard", "seat": seat, "tile": t, "tsumogiri": tsumogiri})
        if self.migi_pending == seat:
            self.migi[seat] = True
            self.migi_pending = None
            self.log.append({"type": "migi", "seat": seat, "tile": t})
        self.just_drew = False
        self.replacement = False
        self.last_drawn = None

        # 找出有吃碰槓胡可選的人，依優先權排：能胡 → 能碰槓 → 只能吃；同級的離打牌者近的先
        ranks = {}
        for k in (1, 2, 3):
            r = (seat + k) % NUM_SEATS
            m = self._response_mask(r, t, seat)
            if m[:A_PASS].any():
                ranks[r] = 0 if m[A_WIN] else 1 if (m[A_PON] or m[A_KONG_OPEN]) else 2
        queue = sorted(ranks, key=lambda r: (ranks[r], (r - seat) % NUM_SEATS))
        if queue:
            self.pending = {"tile": t, "from": seat, "queue": queue, "choices": {}, "ranks": ranks}
            self.phase = Phase.RESPONSE
            self.current = queue[0]
        else:
            self._next_draw(seat)

    def _response_mask(self, seat: int, t: int, discarder: int) -> np.ndarray:
        mask = np.zeros(NUM_ACTIONS, dtype=bool)
        p = self.players[seat]
        h = p.hand

        with_t = h.copy()
        with_t[t] += 1
        can_win = is_winning_counts(with_t, p.sets_needed)

        if self.migi[seat]:
            # 已喊 MIGI：不能吃碰槓，能胡就一定要胡
            if can_win:
                mask[A_WIN] = True
            return mask

        mask[A_PASS] = True
        if can_win:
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
        # 有人宣告了，比它小的就不用再問：胡 → 只剩能胡的；碰槓 → 只剩能胡的；吃 → 後面本來就沒人
        claimed = 0 if action == A_WIN else 1 if action in (A_PON, A_KONG_OPEN) else 2 if action in CHI_ACTIONS else None
        if claimed is not None:
            cut = max(claimed, 1)
            pd["queue"] = [r for r in pd["queue"] if pd["ranks"][r] < cut]
        if pd["queue"]:
            self.current = pd["queue"][0]
        else:
            self._resolve()

    def _resolve(self) -> None:
        """所有人都回答完，依 胡 > 碰槓 > 吃 結算。

        一家胡：那家胡。兩家胡：截胡，離放槍者最近的下家胡。三家胡：一炮三響。
        """
        pd = self.pending
        t, d, choices = pd["tile"], pd["from"], pd["choices"]
        self.pending = None
        order = [(d + k) % NUM_SEATS for k in (1, 2, 3)]

        winners = [s for s in order if choices.get(s) == A_WIN]
        if winners:
            if len(winners) < 3:
                winners = winners[:1]
            self.players[d].discards.pop()
            self.log.append({"type": "ron", "seats": winners, "from": d, "tile": t})
            self._end(
                winners=winners, reason="ron", winning_tile=t, loser=d,
                last_tile=len(self.wall) <= self.reserved_tiles,
            )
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
        self.any_meld = True
        self.log.append({"type": meld["type"], "seat": seat, "from": discarder, "tile": t, "tiles": meld["tiles"]})

        self.phase = Phase.DISCARD
        self.current = seat
        self.just_drew = False
        self.replacement = False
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
        self.any_meld = True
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
        self.any_meld = True
        self.log.append({"type": "kong_add", "seat": seat, "tile": t})
        self._draw_replacement(seat)

    # -------------------------------------------------------------- 摸牌
    def _take(self, from_back: bool) -> int:
        if from_back:
            self.back_taken += 1
            return self.wall.pop()
        self.front_taken += 1
        return self.wall.popleft()

    def _receive(self, seat: int, from_back: bool) -> int | None:
        """拿一張牌；是花牌就亮出來並從牌尾補，直到拿到非花牌。

        補花時出現八仙過海或七搶一就直接結束，回傳 None。
        """
        t = self._take(from_back)
        while is_flower(t):
            self.players[seat].flowers.append(t)
            self.log.append({"type": "flower", "seat": seat, "tile": t})
            if self._flower_win(seat):
                return None
            t = self._take(from_back=True)
        return t

    def _flower_win(self, seat: int) -> bool:
        if len(self.players[seat].flowers) == NUM_FLOWERS:
            self._end(winners=[seat], reason="eight_flowers")
            return True
        holder = next(
            (o for o in range(NUM_SEATS) if o != seat and len(self.players[o].flowers) == NUM_FLOWERS - 1),
            None,
        )
        if holder is not None:
            self._end(winners=[holder], reason="seven_rob_one", loser=seat)
            return True
        return False

    def _next_draw(self, discarder: int) -> None:
        self.phase = Phase.DISCARD
        self.current = (discarder + 1) % NUM_SEATS
        self._draw(self.current)

    def _draw(self, seat: int) -> None:
        if len(self.wall) <= self.reserved_tiles:
            self._end(winners=[], reason="exhaustive")
            return
        t = self._receive(seat, from_back=False)
        if t is None:
            return
        self.players[seat].hand[t] += 1
        self.last_drawn = t
        self.just_drew = True
        self.replacement = False
        self.turn += 1
        self.log.append({"type": "draw", "seat": seat, "tile": t})

    def _draw_replacement(self, seat: int) -> None:
        """槓之後從牌尾補一張（宣告槓之前已確認牌牆夠）。"""
        t = self._receive(seat, from_back=True)
        if t is None:
            return
        self.players[seat].hand[t] += 1
        self.last_drawn = t
        self.just_drew = True
        self.replacement = True
        self.log.append({"type": "draw", "seat": seat, "tile": t, "replacement": True})

    # -------------------------------------------------------------- 結束
    def _score(self, seat: int, reason: str, winning_tile: int | None, last_tile: bool) -> dict:
        p = self.players[seat]
        hand = p.hand.astype(int).tolist()
        if reason == "ron":
            hand[winning_tile] += 1  # 放槍的那張算進手牌（實體牌已從牌河拿走）
        ctx = WinContext(
            seat=seat, dealer=self.dealer, round_wind=self.round_wind, east_seat=self.open_seat,
            hand=hand, melds=p.melds, flowers=p.flowers,
            winning_tile=winning_tile if reason in ("tsumo", "ron") else None,
            tsumo=reason != "ron" and reason != "seven_rob_one",
            migi=self.migi[seat],
            kong_replacement=self.replacement,
            last_tile=last_tile,
            special=reason if reason in ("eight_flowers", "seven_rob_one") else None,
        )
        return score_hand(ctx)

    def _end(self, winners: list[int], reason: str, winning_tile: int | None = None,
             loser: int | None = None, last_tile: bool = False) -> None:
        self.phase = Phase.END
        self.pending = None
        self.migi_pending = None

        # 莊家台：莊家胡 → 每筆都加；別人胡 → 只有莊家付的那筆加
        d_items = dealer_items(self.streak)
        d_tai = sum(t for _, t in d_items)
        scores = []
        points = [0.0] * NUM_SEATS
        for w in winners:
            s = self._score(w, reason, winning_tile, last_tile)
            payers = [loser] if loser is not None else [o for o in range(NUM_SEATS) if o != w]
            payments = []
            for payer in payers:
                extra = d_items if self.dealer in (w, payer) else []
                tai = s["tai"] + (d_tai if extra else 0)
                amount = payment_points(tai)
                payments.append({"from": payer, "tai": tai, "points": amount, "dealer_items": extra})
                points[w] += amount
                points[payer] -= amount
            scores.append({
                "seat": w, **s,
                "dealer_items": d_items if w == self.dealer else [],
                "total_tai": s["tai"] + (d_tai if w == self.dealer else 0),
                "payments": payments,
            })

        if winners and reason == "ron":
            self.players[winners[0]].hand[winning_tile] += 1  # 實體牌給第一個胡的人，手牌攤開時看得到

        self.result = {
            "winner": winners[0] if winners else None,
            "winners": list(winners),
            "reason": reason,  # tsumo | ron | exhaustive | eight_flowers | seven_rob_one
            "winning_tile": winning_tile,
            "loser": loser,
            "turn": self.turn,
            "scores": scores,
            "points": points,
            "dealer": self.dealer,
            "streak": self.streak,
            # 莊家胡或流局 → 連莊；否則下莊
            "dealer_continues": not winners or self.dealer in winners,
        }
        self.log.append({"type": "end", **{k: self.result[k] for k in ("winner", "winners", "reason", "winning_tile", "loser")}})

    def _rewards(self) -> np.ndarray:
        """每家這局的輸贏：每筆支付 = 底 3 點 + 台數 × 1 點。四家加起來是 0。"""
        return np.array(self.result["points"], dtype=np.float32)
