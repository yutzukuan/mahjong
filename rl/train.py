"""用 MaskablePPO 訓練出牌 agent（坐 0 號，對三家規則型 bot）。

    python -m rl.pretrain --games 5000                      # 第一階段：先模仿規則型 bot（建議先做）
    python -m rl.train --init runs/bc.zip --steps 1000000   # 第二階段：PPO 從模仿的結果往上練
    python -m rl.train --resume runs/ppo/latest.zip --steps 1000000   # 中斷了接著練

輸出（--out，預設 runs/ppo）：
    latest.zip         最新的模型，每 --save-every 步存一次
    ckpt_<步數>.zip    中途存檔
    progress.csv       每次更新的平均 reward、胡牌率、放槍率、平均點數（evaluate.py / 畫圖用）
"""
from __future__ import annotations

import argparse
import csv
import os
import time
from collections import deque

import numpy as np
from sb3_contrib import MaskablePPO
from stable_baselines3.common.callbacks import BaseCallback
from stable_baselines3.common.vec_env import DummyVecEnv, SubprocVecEnv

from rl.gym_env import MahjongGymEnv


PPO_KWARGS = dict(
    learning_rate=3e-4,
    n_steps=1024,          # 每個環境收集幾步再更新
    batch_size=512,
    n_epochs=4,
    gamma=0.995,           # 一局只有十幾步，reward 幾乎都在最後，折扣要小
    gae_lambda=0.95,
    ent_coef=0.01,
    clip_range=0.2,
    policy_kwargs={"net_arch": [256, 256]},
)


def make_env(rank: int, seed: int, noise, deal_in_penalty: float = 0.0, danger: str | None = None):
    def _init():
        return MahjongGymEnv(noise=noise, seed=seed + rank * 10_007, deal_in_penalty=deal_in_penalty,
                             danger_path=danger)
    return _init


class GameStats(BaseCallback):
    """收集每局結束的 info，每次 rollout 結束寫一行 progress.csv，並定期存檔。"""

    def __init__(self, out: str, save_every: int, window: int = 500):
        super().__init__()
        self.out = out
        self.save_every = save_every
        self.games = deque(maxlen=window)
        self.total_games = 0
        self.next_save = save_every
        self.t0 = time.time()
        self.csv = None

    def _on_training_start(self) -> None:
        path = os.path.join(self.out, "progress.csv")
        new = not os.path.exists(path)
        self.csv_file = open(path, "a", newline="")
        self.csv = csv.writer(self.csv_file)
        if new:
            self.csv.writerow(["steps", "games", "win_rate", "deal_in_rate", "draw_rate", "avg_points", "minutes"])

    def _on_step(self) -> bool:
        for info, done in zip(self.locals["infos"], self.locals["dones"]):
            if done and "points" in info:
                self.games.append(info)
                self.total_games += 1
        if self.num_timesteps >= self.next_save:
            self.model.save(os.path.join(self.out, f"ckpt_{self.num_timesteps}.zip"))
            self.model.save(os.path.join(self.out, "latest.zip"))
            self.next_save += self.save_every
        return True

    def _on_rollout_end(self) -> None:
        if not self.games:
            return
        g = list(self.games)
        row = [
            self.num_timesteps,
            self.total_games,
            np.mean([x["win"] for x in g]),
            np.mean([x["deal_in"] for x in g]),
            np.mean([x["draw"] for x in g]),
            np.mean([x["points"] for x in g]),
            (time.time() - self.t0) / 60,
        ]
        self.csv.writerow([f"{v:.4f}" if isinstance(v, float) else v for v in row])
        self.csv_file.flush()
        print(f"[{row[0]:>9} steps | {row[1]:>6} 局 | {row[6]:5.1f} 分] "
              f"胡 {row[2]:.1%}  放槍 {row[3]:.1%}  流局 {row[4]:.1%}  平均 {row[5]:+.2f} 點")

    def _on_training_end(self) -> None:
        self.model.save(os.path.join(self.out, "latest.zip"))
        if self.csv:
            self.csv_file.close()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--steps", type=int, default=200_000, help="agent 的決定次數（一局大約 15～25 次）")
    ap.add_argument("--envs", type=int, default=4, help="平行幾個環境，建議 = CPU 核心數")
    ap.add_argument("--noise", type=float, nargs=3, default=[0.1, 0.2, 0.3], help="三家 bot 的失誤率")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="runs/ppo")
    ap.add_argument("--save-every", type=int, default=50_000)
    ap.add_argument("--resume", default=None, help="從這個 .zip 接著訓練（含優化器狀態、步數）")
    ap.add_argument("--init", default=None, help="用這個 .zip 的網路當起點（rl.pretrain 的結果），步數從 0 算")
    ap.add_argument("--lr", type=float, default=None, help="學習率；--init 時預設 1e-4，避免一開始就把模仿學到的東西洗掉")
    ap.add_argument("--ent", type=float, default=None, help="entropy 係數，越大越願意嘗試不照建議打；--init 時預設 0.003")
    ap.add_argument("--danger", default=None, help="危險度模型（rl.danger 的輸出），觀察向量會多 34 維放槍機率")
    ap.add_argument("--deal-in-penalty", type=float, default=0.0,
                    help="放槍額外扣的 reward（1.0 = 多扣 10 點），逼 agent 學防守")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    fns = [make_env(i, args.seed, args.noise, args.deal_in_penalty, args.danger) for i in range(args.envs)]
    venv = SubprocVecEnv(fns) if args.envs > 1 else DummyVecEnv(fns)

    if args.resume:
        model = MaskablePPO.load(args.resume, env=venv, device="cpu")
    else:
        kw = dict(PPO_KWARGS)
        if args.init:
            kw.update(learning_rate=1e-4, ent_coef=0.003)
        if args.lr:
            kw["learning_rate"] = args.lr
        if args.ent is not None:
            kw["ent_coef"] = args.ent
        model = MaskablePPO("MlpPolicy", venv, seed=args.seed, verbose=0, device="cpu", **kw)
        if args.init:
            model.policy.load_state_dict(MaskablePPO.load(args.init, device="cpu").policy.state_dict())
            print(f"從 {args.init} 開始")
    model.learn(total_timesteps=args.steps, callback=GameStats(args.out, args.save_every),
                reset_num_timesteps=not args.resume)
    print(f"存好了：{os.path.join(args.out, 'latest.zip')}")


if __name__ == "__main__":
    main()
