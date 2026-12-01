"""危險度模型：從看得到的資訊，預測「現在打這張牌會不會放槍」。

為什麼要它：DRL 學不會防守，主要是放槍的訊號太稀疏（一局最多放一次，還混在一大堆隨機性裡）。
但在模擬器裡，每一次出牌我們都看得到三家的真實手牌，可以直接算出「34 種牌各自打出去會不會被胡」。
用這個當監督學習的標籤，每次出牌就有 34 個答案，比等 PPO 自己發現有效率得多。
（概念跟 Suphx 的 oracle guiding 一樣：訓練時偷看別人的牌，用的時候不看。）

    python -m rl.danger --games 3000             # 收集資料 + 訓練，存成 runs/danger.pt
    python -m rl.danger --games 0 --eval-only    # 只看現有模型的準確度

訓練好之後：
  - rl/obs.py 的「危險度」欄位會填上預測值（DRL 的輸入多了這 34 維）
  - agents/defense_agent.py 用它做「會防守的規則型 bot」
  - 解釋時可以說「打八條有 23% 機率放槍」
"""
from __future__ import annotations

import argparse
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from agents.rule_agent import RuleAgent
from core.env import MahjongEnv
from core.rules import is_winning_counts
from core.tiles import EAST
from rl.obs import BASE_DIM, encode_base

N = 34
CHUNK = 100


class DangerNet(nn.Module):
    def __init__(self, dim: int = BASE_DIM, hidden: int = 256):
        super().__init__()
        self.net = nn.Sequential(nn.Linear(dim, hidden), nn.ReLU(), nn.Linear(hidden, hidden), nn.ReLU(),
                                 nn.Linear(hidden, N))

    def forward(self, x):
        return self.net(x)

    @torch.no_grad()
    def predict(self, base: np.ndarray) -> np.ndarray:
        """一筆 encode_base() 的向量 → 34 種牌各自放槍的機率。"""
        return torch.sigmoid(self(torch.as_tensor(base[None], dtype=torch.float32)))[0].numpy()


def load(path: str) -> DangerNet:
    m = DangerNet()
    m.load_state_dict(torch.load(path, map_location="cpu"))
    m.eval()
    return m


def set_model(path: str | None) -> DangerNet | None:
    """載入模型並交給 rl.obs，之後 encode() 就會填危險度。"""
    from rl.obs import set_danger_model
    m = load(path) if path else None
    set_danger_model(m)
    return m


def deal_in_labels(env: MahjongEnv, seat: int) -> np.ndarray:
    """看三家真實手牌：34 種牌各自打出去會不會有人能胡。"""
    y = np.zeros(N, dtype=np.float32)
    for o in range(4):
        if o == seat:
            continue
        p = env.players[o]
        need = 5 - len(p.melds)
        c = p.hand.copy()
        for t in range(N):
            c[t] += 1
            if is_winning_counts(c, need):
                y[t] = 1
            c[t] -= 1
    return y


def collect(args) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """四家都用規則型 bot 打，記下每一次出牌時的 (看得到的資訊, 手上有哪些牌, 34 種牌的放槍標籤)。"""
    games, seed, noise = args
    rng = np.random.default_rng(seed)
    env = MahjongEnv()
    X, H, Y = [], [], []
    for g in range(games):
        bots = [RuleAgent(noise=float(rng.choice(noise)), seed=int(rng.integers(1 << 30))) for _ in range(4)]
        env.reset(seed=int(rng.integers(1 << 30)), dealer=int(rng.integers(4)), round_wind=EAST + int(rng.integers(4)))
        while not env.done:
            s = env.current
            obs, mask = env.observe(s), env.legal_actions(s)
            if obs["phase"] == "discard" and mask[:N].sum() > 1:
                X.append(encode_base(obs, mask))
                H.append(mask[:N].astype(bool))
                Y.append(deal_in_labels(env, s))
            env.step(bots[s].act(obs, mask))
    return np.array(X, np.float32), np.array(H, bool), np.array(Y, np.float32)


def auc(scores: np.ndarray, labels: np.ndarray) -> float:
    pos, neg = scores[labels > 0.5], scores[labels < 0.5]
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    order = np.argsort(np.concatenate([pos, neg]))
    ranks = np.empty(len(order))
    ranks[order] = np.arange(1, len(order) + 1)
    return float((ranks[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def report(model: DangerNet, X, H, Y) -> None:
    with torch.no_grad():
        p = torch.sigmoid(model(torch.as_tensor(X))).numpy()
    s, y = p[H], Y[H]
    print(f"  手上的牌裡會放槍的比例 {y.mean():.2%}；AUC {auc(s, y):.3f}（0.5 = 亂猜，1 = 全對）")
    # 每次出牌時「模型覺得最安全的牌」實際放槍的比例 vs 隨便打一張
    safest = [Y[i][H[i]][np.argmin(p[i][H[i]])] for i in range(len(X))]
    print(f"  打模型認為最安全的牌，放槍機率 {np.mean(safest):.2%}（隨便打一張是 {y.mean():.2%}）")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=3000)
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--noise", type=float, nargs="+", default=[0.0, 0.1, 0.2, 0.3], help="bot 失誤率，每局隨機抽")
    ap.add_argument("--epochs", type=int, default=10)
    ap.add_argument("--data", default="runs/danger_data.npz")
    ap.add_argument("--out", default="runs/danger.pt")
    ap.add_argument("--eval-only", action="store_true")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)

    if os.path.exists(args.data):
        d = np.load(args.data)
        X, H, Y = d["X"], d["H"], d["Y"]
        print(f"讀取 {args.data}：{len(X)} 次出牌")
    else:
        t0 = time.time()
        # 切成每 100 局一包，做完一包就印進度（不然跑十幾分鐘都沒有輸出，看起來像當掉）
        chunks = [min(CHUNK, args.games - k) for k in range(0, args.games, CHUNK)]
        parts, done = [], 0
        with ProcessPoolExecutor(args.workers) as ex:
            futs = [ex.submit(collect, (n, args.seed * 100_000 + i, args.noise)) for i, n in enumerate(chunks)]
            for f in as_completed(futs):
                parts.append(f.result())
                finished = sum(1 for x in futs if x.done())
                el = time.time() - t0
                left = el / finished * (len(futs) - finished)
                print(f"  收集中 {min(finished * CHUNK, args.games)}/{args.games} 局"
                      f"（{el / 60:.1f} 分，大約還要 {left / 60:.1f} 分）", flush=True)
        X, H, Y = (np.concatenate([p[k] for p in parts]) for k in range(3))
        np.savez_compressed(args.data, X=X, H=H, Y=Y)
        print(f"收集 {args.games} 局、{len(X)} 次出牌，花 {(time.time() - t0) / 60:.1f} 分鐘")

    rng = np.random.default_rng(args.seed)
    idx = rng.permutation(len(X))
    n_val = max(1, len(X) // 10)
    val, tr = idx[:n_val], idx[n_val:]

    if args.eval_only:
        model = load(args.out)
        report(model, X[val], H[val], Y[val])
        return

    model = DangerNet()
    opt = torch.optim.Adam(model.parameters(), lr=1e-3)
    Xt, Ht, Yt = map(torch.as_tensor, (X, H, Y))
    for ep in range(args.epochs):
        model.train()
        rng.shuffle(tr)
        for b in range(0, len(tr), 512):
            ix = torch.as_tensor(tr[b:b + 512])
            logits = model(Xt[ix])
            # 不加權，輸出才會是校準過的機率（解釋時要說「X% 會放槍」）
            loss = F.binary_cross_entropy_with_logits(logits, Yt[ix], reduction="none")
            loss = (loss * Ht[ix]).sum() / Ht[ix].sum()  # 只算手上有的牌
            opt.zero_grad()
            loss.backward()
            opt.step()
        model.eval()
        print(f"epoch {ep + 1}/{args.epochs}")
        report(model, X[val], H[val], Y[val])
    torch.save(model.state_dict(), args.out)
    print(f"存好了：{args.out}")


if __name__ == "__main__":
    main()
