"""比較坐 0 號的玩家：DRL 模型 vs 照建議打的規則型 bot，對手是同樣三家 bot、同樣的牌。

    python -m rl.evaluate --model runs/ppo/latest.zip --games 500

每一局兩種玩家各打一次（同 seed、同莊家、同對手亂數），所以差別只來自 0 號怎麼打。
另外統計 DRL 出牌跟牌效建議一樣的比例：不一樣的那些就是之後要解釋的地方。
"""
from __future__ import annotations

import argparse
import random

import numpy as np

from agents.rule_agent import RuleAgent
from analysis.advisor import advise
from core.env import MahjongEnv
from core.tiles import EAST, tile_name


def play(env: MahjongEnv, me, seed: int, dealer: int, round_wind: int, noise, track_agree=None,
         diffs=None) -> dict:
    opp = [RuleAgent(noise=n, seed=seed * 7 + k) for k, n in enumerate(noise)]
    env.reset(seed=seed, dealer=dealer, round_wind=round_wind)
    while not env.done:
        s = env.current
        obs, mask = env.observe(s), env.legal_actions(s)
        if s == 0:
            a = me.act(obs, mask)
            if track_agree is not None and obs["phase"] == "discard" and a < 34 and mask.sum() > 1:
                adv = advise(obs, mask)
                best = adv.get("best_tiles") or []
                track_agree.append(a in best)
                if a not in best and diffs is not None:
                    diffs.append(describe(obs, mask, a, adv, me))
        else:
            a = opp[s - 1].act(obs, mask)
        env.step(a)
    r = env.result
    return {
        "points": r["points"][0],
        "win": 0 in r["winners"],
        "deal_in": r.get("loser") == 0 and r["reason"] == "ron",
        "draw": not r["winners"],
    }


def describe(obs: dict, mask, action: int, adv: dict, agent) -> str:
    """DRL 沒照牌效建議打的那一手，印成一段文字（之後做解釋的素材）。"""
    hand = " ".join(tile_name(t) for t in sorted(obs["hand"]))
    opt = {o["tile"]: o for o in adv["options"]}
    if hasattr(agent, "probs"):
        probs = agent.probs(obs, mask)
        top = np.argsort(-probs)[:3]
        tops = "　機率：" + "、".join(f"{tile_name(int(t))} {probs[t]:.0%}" for t in top if probs[t] > 0.01)
    else:
        tops = ""
    from rl import obs as obs_mod
    if obs_mod._danger_model is not None:
        dg = obs_mod._danger_model.predict(obs_mod.encode_base(obs, mask))
        tops += f"　放槍機率：{tile_name(action)} {dg[action]:.0%}、{tile_name(adv['best_tiles'][0])} {dg[adv['best_tiles'][0]]:.0%}"
    mine, best = opt.get(action, {}), opt[adv["best_tiles"][0]]
    others = "；".join(
        f"{['下家', '對家', '上家'][k - 1]}副露 {len(obs['melds'][k])} 組、打了 {len(obs['discards'][k])} 張"
        + ("、MIGI" if obs["migi"][k] else "")
        for k in (1, 2, 3)
    )
    return (f"手牌：{hand}\n"
            f"  牌效建議：{'、'.join(tile_name(t) for t in adv['best_tiles'])}"
            f"（{best['shanten']} 向聽，進張 {best['ukeire_count']}）\n"
            f"  實際打：{tile_name(action)}（{mine.get('shanten', '?')} 向聽，進張 {mine.get('ukeire_count', '?')}）"
            f"{tops}\n"
            f"  場況：剩 {obs['live_remaining']} 張；{others}")


def summarize(name: str, rows: list[dict]) -> None:
    pts = np.array([r["points"] for r in rows])
    print(f"{name:<12} 胡 {np.mean([r['win'] for r in rows]):6.1%}   放槍 {np.mean([r['deal_in'] for r in rows]):6.1%}"
          f"   流局 {np.mean([r['draw'] for r in rows]):6.1%}   平均 {pts.mean():+6.2f} 點（±{1.96 * pts.std() / np.sqrt(len(pts)):.2f}）")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=None, help="DRL 模型（--agent drl 時要給）")
    ap.add_argument("--agent", choices=["drl", "defense"], default="drl", help="0 號要測哪一種：DRL 或會防守的規則型 bot")
    ap.add_argument("--danger", default=None, help="危險度模型（defense 一定要；DRL 訓練時有用就要給）")
    ap.add_argument("--caution", type=float, default=30.0, help="defense 的保守程度")
    ap.add_argument("--threshold", type=float, default=0.03, help="defense：建議的牌放槍機率超過這個才考慮換")
    ap.add_argument("--push", type=float, default=0.2,
                    help="defense：向聽數 ≤ 1 時，放槍機率超過這個才換（設成 1 = 快聽牌時一律照牌效打）")
    ap.add_argument("--games", type=int, default=500)
    ap.add_argument("--noise", type=float, nargs=3, default=[0.1, 0.2, 0.3])
    ap.add_argument("--seed", type=int, default=12345)
    ap.add_argument("--diff", type=int, default=5, help="印出幾個 DRL 沒照建議打的例子")
    args = ap.parse_args()

    if args.agent == "drl":
        from rl.agent import DRLAgent  # 需要 torch，放這裡讓 --help 快一點
        drl, name = DRLAgent(args.model, danger=args.danger), "DRL"
    else:
        from agents.defense_agent import DefenseAgent
        drl, name = DefenseAgent(args.danger, caution=args.caution, threshold=args.threshold,
                                 push_danger=args.push), "防守 bot"
    rule = RuleAgent(noise=0.0, seed=0)
    env = MahjongEnv()
    rng = random.Random(args.seed)
    res = {name: [], "規則型 bot": []}
    agree: list[bool] = []
    diffs: list[str] = []
    for g in range(args.games):
        seed, dealer, wind = rng.randrange(1 << 30), rng.randrange(4), EAST + rng.randrange(4)
        res[name].append(play(env, drl, seed, dealer, wind, args.noise, agree, diffs))
        res["規則型 bot"].append(play(env, rule, seed, dealer, wind, args.noise))
        if (g + 1) % 100 == 0:
            print(f"  {g + 1} 局…")

    print(f"\n{args.games} 局，0 號以外三家失誤率 {args.noise}")
    for label, rows in res.items():
        summarize(label, rows)
    # 同一副牌各打一次，直接看差值，比兩邊各自的 ± 範圍準
    diff = np.array([a["points"] - b["points"] for a, b in zip(res[name], res["規則型 bot"])])
    print(f"每局平均多贏 {diff.mean():+.2f} 點（±{1.96 * diff.std() / np.sqrt(len(diff)):.2f}）"
          f"{'，有顯著差異' if abs(diff.mean()) > 1.96 * diff.std() / np.sqrt(len(diff)) else '，還在誤差範圍內'}")
    if agree:
        print(f"{name} 出牌跟牌效建議一樣的比例：{np.mean(agree):.1%}（{len(agree)} 次出牌）")
    for k, d in enumerate(diffs[:args.diff], 1):
        print(f"\n不照建議打的例子 {k}／{len(diffs)}\n  {d}")


if __name__ == "__main__":
    main()
