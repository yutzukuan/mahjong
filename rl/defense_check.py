"""檢查危險度模型在「挑牌」時到底有沒有用，用的是變異很小的反事實比較。

在同一批牌局、同一個時間點，比較三種打法打出去的那張牌「當下會不會放槍」（看三家真實手牌）：
  規則型 bot：照牌效建議
  防守 bot  ：牌效 + 危險度模型（不同 caution / threshold）
  完美防守  ：偷看別人手牌，代表危險度模型的上限

    python -m rl.defense_check --danger runs/danger.pt --games 300
    python -m rl.defense_check --danger runs/danger.pt --games 300 --upper-bound 300

--upper-bound N：另外實際打 N 局，比較規則型 bot 和「完美防守」的胡牌率、放槍率、平均點數，
看防守做到極致能多賺多少（我們試過 300 局：放槍 15.7% → 0%，平均 −0.81 → −0.16 點）。
"""
from __future__ import annotations

import argparse
import random

import numpy as np

from agents.defense_agent import DefenseAgent
from agents.rule_agent import RuleAgent
from analysis.advisor import advise
from core.env import A_WIN, MahjongEnv
from core.tiles import EAST
from rl.danger import deal_in_labels


def counterfactual(danger: str, games: int, configs) -> None:
    ds = [DefenseAgent(danger, caution=c, threshold=t) for c, t in configs]
    env = MahjongEnv()
    bots = [RuleAgent(0.0, seed=k) for k in range(4)]
    rule, best_possible = [], []
    picked = [[] for _ in ds]
    changed = [[] for _ in ds]
    for g in range(games):
        env.reset(seed=900 + g, dealer=g % 4)
        while not env.done:
            s = env.current
            obs, mask = env.observe(s), env.legal_actions(s)
            a = bots[s].act(obs, mask)
            if obs["phase"] == "discard" and a < 34 and mask[:34].sum() > 1:
                y = deal_in_labels(env, s)
                best = set(advise(obs, mask).get("best_tiles") or [a])
                rule.append(y[a])
                best_possible.append(y[mask[:34]].min())
                for k, d in enumerate(ds):
                    b, _ = d.choose(obs, mask)
                    picked[k].append(y[b])
                    changed[k].append(b not in best)  # 放棄牌效最佳、為了防守退一步
            env.step(a)
    print(f"{len(rule)} 次出牌，打出去那張當下就放槍的比例：")
    print(f"  規則型 bot         {np.mean(rule):.2%}")
    for (c, t), p, ch in zip(configs, picked, changed):
        print(f"  防守 c={c:g} th={t:g}   {np.mean(p):.2%}（{np.mean(ch):.1%} 的時候放棄牌效最佳的牌）")
    print(f"  完美防守（上限）   {np.mean(best_possible):.2%}")


def upper_bound(games: int, caution: float = 8.0) -> None:
    def run(oracle: bool):
        env, rng, out = MahjongEnv(), random.Random(7), []
        for _ in range(games):
            seed, dealer, wind = rng.randrange(1 << 30), rng.randrange(4), EAST + rng.randrange(4)
            opp = [RuleAgent(0.0, seed=seed * 7 + k) for k in range(3)]
            env.reset(seed=seed, dealer=dealer, round_wind=wind)
            while not env.done:
                s = env.current
                obs, mask = env.observe(s), env.legal_actions(s)
                if s != 0:
                    a = opp[s - 1].act(obs, mask)
                elif mask[A_WIN]:
                    a = A_WIN
                else:
                    adv = advise(obs, mask)
                    a = adv["action"]
                    if oracle and adv["kind"] == "discard" and a < 34 and len(adv["options"]) > 1:
                        y, b = deal_in_labels(env, 0), adv["options"][0]
                        a = min(adv["options"], key=lambda o: (o["shanten"] - b["shanten"])
                                + 0.5 * max(0, b["ukeire_count"] - o["ukeire_count"]) / max(b["ukeire_count"], 1)
                                + caution * y[o["tile"]])["tile"]
                env.step(a)
            r = env.result
            out.append((r["points"][0], 0 in r["winners"], r.get("loser") == 0 and r["reason"] == "ron"))
        pts = np.array([x[0] for x in out])
        name = "完美防守" if oracle else "規則型 bot"
        print(f"  {name:<8} 胡 {np.mean([x[1] for x in out]):.1%}  放槍 {np.mean([x[2] for x in out]):.1%}  平均 {pts.mean():+.2f} 點")

    print(f"{games} 局實際打（三家不失誤）：")
    run(False)
    run(True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--danger", required=True)
    ap.add_argument("--games", type=int, default=300)
    ap.add_argument("--configs", nargs="+", default=["8,0.08", "15,0.05", "30,0.03"],
                    help="防守 bot 的 caution,threshold 組合")
    ap.add_argument("--upper-bound", type=int, default=0)
    args = ap.parse_args()
    counterfactual(args.danger, args.games, [tuple(map(float, c.split(","))) for c in args.configs])
    if args.upper_bound:
        upper_bound(args.upper_bound)


if __name__ == "__main__":
    main()
