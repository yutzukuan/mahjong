"""打一將：東、南、西、北四圈，每圈四家各當一次莊。

輪莊規則
- 莊家胡（含一炮三響裡有莊家）或流局 → 連莊，streak + 1，下一局莊家加「連 N 拉 N」2N 台。
- 其他情況 → 下莊：莊家換下家，streak 歸 0。
- 莊家轉回起莊的人 → 換下一圈（圈風 東 → 南 → 西 → 北）。北風圈打完 → 一將結束。

用法（server、批次模擬共用）：
    match = Match(seed=2001)
    while not match.over:
        match.start_hand(env)
        ...打到 env.done...
        match.finish_hand(env.result)
"""
from __future__ import annotations

from .tiles import EAST

NORTH = EAST + 3
NUM_SEATS = 4


class Match:
    def __init__(self, first_dealer: int = 0, seed: int | None = None):
        self.first_dealer = first_dealer
        self.seed = seed
        self.dealer = first_dealer
        self.round_wind = EAST
        self.streak = 0
        self.hand_no = 0              # 這一將打到第幾局（0 起算，連莊也算一局）
        self.totals = [0.0] * NUM_SEATS
        self.history: list[dict] = []
        self.over = False

    def start_hand(self, env, seed: int | None = None) -> dict:
        """開下一局。沒給 seed 的話：有 match seed 就用 seed + 局數（可重現），否則隨機。"""
        if seed is None and self.seed is not None:
            seed = self.seed + self.hand_no
        return env.reset(seed=seed, dealer=self.dealer, round_wind=self.round_wind, streak=self.streak)

    def finish_hand(self, result: dict) -> dict:
        """記這局的輸贏並決定下一局的莊家、圈風、連莊數。回傳 info()。"""
        for s in range(NUM_SEATS):
            self.totals[s] += result["points"][s]
        self.history.append({
            "hand_no": self.hand_no, "dealer": self.dealer, "round_wind": self.round_wind,
            "streak": self.streak, "winners": list(result["winners"]), "reason": result["reason"],
            "points": list(result["points"]),
        })
        self.hand_no += 1
        if result["dealer_continues"]:
            self.streak += 1
        else:
            self.streak = 0
            self.dealer = (self.dealer + 1) % NUM_SEATS
            if self.dealer == self.first_dealer:
                if self.round_wind == NORTH:
                    self.over = True
                else:
                    self.round_wind += 1
        return self.info()

    def info(self) -> dict:
        """前端顯示用：下一局（或目前這局）的莊家、圈風、連莊數，與累計輸贏。"""
        return {
            "hand_no": self.hand_no,
            "dealer": self.dealer,
            "round_wind": self.round_wind,
            "streak": self.streak,
            "totals": list(self.totals),
            "over": self.over,
        }
