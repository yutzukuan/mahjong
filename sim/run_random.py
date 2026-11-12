"""四家都是隨機 agent，批次跑 N 局，確認環境穩定。

python -m sim.run_random --games 1000
python -m sim.run_random --games 1 --verbose
"""
from __future__ import annotations

import argparse
import time
from collections import Counter

from agents.random_agent import RandomAgent
from core.env import MahjongEnv
from core.tiles import tile_name

SEAT_NAMES = ["自家", "下家", "對家", "上家"]


def play_one(env: MahjongEnv, agents: list, seed: int) -> dict:
    env.reset(seed=seed)
    while not env.done:
        s = env.current
        env.step(agents[s].act(env.observe(s), env.legal_actions(s)))
    return env.result


def print_log(env: MahjongEnv) -> None:
    for ev in env.log:
        t = ev["type"]
        if t in ("draw", "discard", "flower"):
            verb = {"draw": "摸", "discard": "打", "flower": "補花"}[t]
            print(f"{SEAT_NAMES[ev['seat']]} {verb} {tile_name(ev['tile'])}")
        elif t in ("chi", "pon", "kong_open"):
            verb = {"chi": "吃", "pon": "碰", "kong_open": "槓"}[t]
            tiles = " ".join(tile_name(x) for x in ev["tiles"])
            print(f"{SEAT_NAMES[ev['seat']]} {verb} {SEAT_NAMES[ev['from']]}的 {tile_name(ev['tile'])}（{tiles}）")
        elif t in ("kong_closed", "kong_add"):
            verb = {"kong_closed": "暗槓", "kong_add": "加槓"}[t]
            print(f"{SEAT_NAMES[ev['seat']]} {verb} {tile_name(ev['tile'])}")
        elif t == "end":
            if ev["winner"] is None:
                print("== 流局 ==")
            elif ev["reason"] == "ron":
                print(f"== {SEAT_NAMES[ev['winner']]} 胡 {SEAT_NAMES[ev['loser']]}的 {tile_name(ev['winning_tile'])} ==")
            else:
                print(f"== {SEAT_NAMES[ev['winner']]} 自摸 {tile_name(ev['winning_tile'])} ==")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--verbose", action="store_true", help="印出第一局完整牌譜")
    args = ap.parse_args()

    env = MahjongEnv()
    agents = [RandomAgent(seed=args.seed + i) for i in range(4)]
    reasons, winners, turns = Counter(), Counter(), []

    t0 = time.perf_counter()
    for g in range(args.games):
        r = play_one(env, agents, seed=args.seed + g)
        assert env.total_tiles() == 144, "牌數不守恆"
        reasons[r["reason"]] += 1
        if r["winner"] is not None:
            winners[r["winner"]] += 1
        turns.append(r["turn"])
        if args.verbose and g == 0:
            print_log(env)
    dt = time.perf_counter() - t0

    print(f"\n{args.games} 局，{dt:.2f} 秒（{args.games / dt:.0f} 局/秒）")
    print(f"結束原因：{dict(reasons)}")
    print(f"各家胡牌次數：{dict(sorted(winners.items()))}")
    print(f"平均巡數：{sum(turns) / len(turns):.1f}")


if __name__ == "__main__":
    main()
