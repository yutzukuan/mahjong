"""第一階段：模仿學習（behavior cloning）。先讓網路學會照規則型 bot 的建議打，再交給 PPO 往上練。

這是 Suphx 的做法改版：Suphx 先用人類牌譜做監督學習，台麻沒有牌譜，所以改成模仿我們自己的規則型 bot。
從零開始的 PPO 幾千局都胡不了牌（試過，胡牌率 0%），有了這一步一開始就有規則型 bot 的水準。

    python -m rl.pretrain --games 5000 --out runs/bc.zip
    python -m rl.train --init runs/bc.zip --steps 1000000 --envs 8

同時也訓練 value head 預測「這局接下來的 reward」，PPO 接手時比較穩。
"""
from __future__ import annotations

import argparse
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

import numpy as np
import torch
import torch.nn.functional as F
from sb3_contrib import MaskablePPO

from agents.rule_agent import RuleAgent
from rl.gym_env import POINT_SCALE, MahjongGymEnv
from rl.train import PPO_KWARGS


def collect(args) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """用規則型 bot（失誤 0）坐 0 號打 games 局，記下每個決定的 (觀察, 合法動作, 動作, 之後的 reward)。"""
    games, seed, noise, danger = args
    env = MahjongGymEnv(noise=noise, seed=seed, danger_path=danger)
    teacher = RuleAgent(noise=0.0, seed=seed)
    X, M, A, G = [], [], [], []
    for _ in range(games):
        obs, _ = env.reset()
        start = len(X)
        rewards = []
        done = False
        while not done:
            mask = env.action_masks()
            a = teacher.act(env.env.observe(0), mask)
            X.append(obs)
            M.append(mask)
            A.append(a)
            obs, r, done, _, _ = env.step(a)
            rewards.append(r)
        # 每一步之後拿到的 reward 總和（gamma≈1，一局很短）
        ret = np.cumsum(rewards[::-1])[::-1]
        G.extend(ret.tolist())
        assert len(G) == len(X) and len(X) - start == len(rewards)
    return np.array(X, np.float32), np.array(M, bool), np.array(A, np.int64), np.array(G, np.float32)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=5000)
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--noise", type=float, nargs=3, default=[0.1, 0.2, 0.3])
    ap.add_argument("--data", default="runs/bc_data.npz", help="收集到的資料存這裡；檔案已存在就直接用")
    ap.add_argument("--out", default="runs/bc.zip")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--danger", default=None, help="危險度模型；有給的話觀察向量會含放槍機率（訓練、評估都要給同一個）")
    args = ap.parse_args()
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)

    if os.path.exists(args.data):
        d = np.load(args.data)
        X, M, A, G = d["X"], d["M"], d["A"], d["G"]
        print(f"讀取 {args.data}：{len(X)} 筆")
    else:
        t0 = time.time()
        chunks = [min(100, args.games - k) for k in range(0, args.games, 100)]
        parts = []
        with ProcessPoolExecutor(args.workers) as ex:
            futs = [ex.submit(collect, (n, args.seed * 100_000 + i, args.noise, args.danger))
                    for i, n in enumerate(chunks)]
            for f in as_completed(futs):
                parts.append(f.result())
                finished = sum(1 for x in futs if x.done())
                el = time.time() - t0
                print(f"  收集中 {min(finished * 100, args.games)}/{args.games} 局"
                      f"（{el / 60:.1f} 分，大約還要 {el / finished * (len(futs) - finished) / 60:.1f} 分）", flush=True)
        X, M, A, G = (np.concatenate([p[k] for p in parts]) for k in range(4))
        np.savez_compressed(args.data, X=X, M=M, A=A, G=G)
        print(f"收集 {args.games} 局、{len(X)} 個決定，花 {(time.time() - t0) / 60:.1f} 分鐘，存到 {args.data}")

    model = MaskablePPO("MlpPolicy", MahjongGymEnv(noise=args.noise, danger_path=args.danger), seed=args.seed,
                        device="cpu", **PPO_KWARGS)
    policy = model.policy
    opt = torch.optim.Adam(policy.parameters(), lr=1e-3)

    rng = np.random.default_rng(args.seed)
    idx = rng.permutation(len(X))
    n_val = max(1, len(X) // 10)
    val, tr = idx[:n_val], idx[n_val:]
    Xt, Mt, At, Gt = map(torch.as_tensor, (X, M, A, G))

    def forward(ix):
        feats = policy.extract_features(Xt[ix])
        pi, vf = policy.mlp_extractor(feats)
        logits = policy.action_net(pi).masked_fill(~Mt[ix], -1e8)
        return logits, policy.value_net(vf).squeeze(-1)

    for ep in range(args.epochs):
        policy.train()
        rng.shuffle(tr)
        for b in range(0, len(tr), 512):
            ix = torch.as_tensor(tr[b:b + 512])
            logits, v = forward(ix)
            loss = F.cross_entropy(logits, At[ix]) + 0.5 * F.mse_loss(v, Gt[ix])
            opt.zero_grad()
            loss.backward()
            opt.step()
        policy.eval()
        with torch.no_grad():
            ix = torch.as_tensor(val)
            logits, v = forward(ix)
            acc = (logits.argmax(-1) == At[ix]).float().mean().item()
            vloss = F.mse_loss(v, Gt[ix]).item()
        print(f"epoch {ep + 1}/{args.epochs}  驗證集動作一致率 {acc:.1%}  value MSE {vloss:.3f}")

    model.save(args.out)
    print(f"存好了：{args.out}（reward 單位：點數 / {POINT_SCALE:g}）")


if __name__ == "__main__":
    main()
