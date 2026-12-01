"""DRL 環境的基本檢查（沒裝 gymnasium / sb3-contrib 就跳過）。"""
import numpy as np
import pytest

pytest.importorskip("gymnasium")

from analysis.advisor import advise
from core.env import A_WIN, MahjongEnv
from rl.gym_env import MahjongGymEnv
from rl.obs import OBS_DIM, encode


def test_encode_matches_advisor():
    env = MahjongEnv()
    env.reset(seed=3)
    obs, mask = env.observe(0), env.legal_actions(0)
    v = encode(obs, mask)
    assert v.shape == (OBS_DIM,) and np.isfinite(v).all()
    adv = advise(obs, mask)
    eff = 4 * 34 * 3 + 34
    for o in adv["options"]:
        assert v[eff + o["tile"]] * 8 == pytest.approx(o["shanten"])
        assert v[eff + 34 + o["tile"]] * 60 == pytest.approx(o["ukeire_count"])


def test_gym_env_plays_full_games_with_legal_masks():
    env = MahjongGymEnv(seed=1)
    rng = np.random.default_rng(0)
    obs, _ = env.reset()
    games = 0
    while games < 5:
        mask = env.action_masks()
        assert mask.any() and not mask[A_WIN]  # 能胡會自動胡，不會交給 agent
        obs, r, done, _, info = env.step(int(rng.choice(np.flatnonzero(mask))))
        assert obs.shape == (OBS_DIM,) and np.isfinite(r)
        if done:
            games += 1
            assert set(info) == {"points", "win", "deal_in", "draw"}
            env.reset()
