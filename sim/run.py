"""批次模擬：四家都用同一種 agent，統計勝率與速度。

python -m sim.run --games 200                     # 四家規則 bot，失誤率 0
python -m sim.run --games 200 --noise 0 0 0.3 0.3 # 各家失誤率不同
python -m sim.run --games 1000 --agent random
"""
from __future__ import annotations

import argparse
import time
from collections import Counter

from agents.random_agent import RandomAgent
from agents.rule_agent import RuleAgent
from core.env import MahjongEnv

SEAT_NAMES = ["自家", "下家", "對家", "上家"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=200)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--agent", choices=["rule", "random"], default="rule")
    ap.add_argument("--noise", type=float, nargs=4, default=[0, 0, 0, 0], help="四家的失誤率")
    args = ap.parse_args()

    if args.agent == "rule":
        agents = [RuleAgent(noise=x, seed=args.seed + i) for i, x in enumerate(args.noise)]
    else:
        agents = [RandomAgent(seed=args.seed + i) for i in range(4)]

    env = MahjongEnv()
    reasons, wins, deal_in, turns = Counter(), Counter(), Counter(), []
    t0 = time.perf_counter()
    for g in range(args.games):
        # 莊家輪流，避免莊家多摸一張的優勢集中在同一家
        env.reset(seed=args.seed + g, dealer=g % 4)
        while not env.done:
            s = env.current
            env.step(agents[s].act(env.observe(s), env.legal_actions(s)))
        r = env.result
        reasons[r["reason"]] += 1
        if r["winner"] is not None:
            wins[r["winner"]] += 1
        if r["reason"] == "ron":
            deal_in[r["loser"]] += 1
        turns.append(r["turn"])
    dt = time.perf_counter() - t0

    n = args.games
    print(f"{n} 局，{dt:.1f} 秒（{n / dt:.1f} 局/秒）")
    print(f"自摸 {reasons['tsumo']}　放槍胡 {reasons['ron']}　流局 {reasons['exhaustive']}")
    for s in range(4):
        tag = f"失誤率 {args.noise[s]:.0%}" if args.agent == "rule" else "隨機"
        print(f"{SEAT_NAMES[s]}（{tag}）：胡 {wins[s] / n:6.1%}　放槍 {deal_in[s] / n:6.1%}")
    print(f"平均摸牌次數：{sum(turns) / n:.1f}")


if __name__ == "__main__":
    main()
