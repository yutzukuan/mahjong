import numpy as np
import pytest

from agents.random_agent import RandomAgent
from core.env import A_WIN, NUM_ACTIONS, MahjongEnv
from core.rules import is_winning_counts
from core.tiles import build_wall, tiles_to_counts


def test_wall_has_144_tiles():
    w = build_wall()
    assert len(w) == 144
    assert all(w.count(t) == 4 for t in range(34))
    assert sorted(w[-8:]) == list(range(34, 42))


def test_reset_hand_sizes():
    env = MahjongEnv()
    for seed in range(50):
        env.reset(seed=seed, dealer=seed % 4)
        sizes = [p.hand_size for p in env.players]
        assert sizes[env.dealer] == 17
        assert all(sizes[s] == 16 for s in range(4) if s != env.dealer)
        assert env.total_tiles() == 144


# 一萬二萬三萬 四萬五萬六萬 七萬八萬九萬 一筒二筒三筒 四筒五筒六筒 + 九條九條
WIN_17 = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 26, 26]


def test_winning_basic():
    assert is_winning_counts(tiles_to_counts(WIN_17), num_sets=5)


def test_winning_honors_triplets():
    # 東東東 南南南 西西西 北北北 中中中 白白
    tiles = [27] * 3 + [28] * 3 + [29] * 3 + [30] * 3 + [31] * 3 + [33] * 2
    assert is_winning_counts(tiles_to_counts(tiles), num_sets=5)


def test_not_winning():
    tiles = WIN_17[:-1] + [25]  # 對子拆掉
    assert not is_winning_counts(tiles_to_counts(tiles), num_sets=5)
    # 字牌不能組順子：東南西
    tiles = [27, 28, 29] + WIN_17[3:]
    assert not is_winning_counts(tiles_to_counts(tiles), num_sets=5)
    # 九萬一筒二筒不能跨花色組順子
    tiles = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 26, 26]
    tiles[6:9] = [8, 9, 10]
    assert not is_winning_counts(tiles_to_counts(tiles), num_sets=5)


def test_random_games_conserve_tiles():
    env = MahjongEnv()
    agents = [RandomAgent(seed=i) for i in range(4)]
    for g in range(300):
        env.reset(seed=g)
        while not env.done:
            s = env.current
            mask = env.legal_actions(s)
            assert mask.shape == (NUM_ACTIONS,) and mask.any()
            env.step(agents[s].act(env.observe(s), mask))
            assert env.total_tiles() == 144
        assert env.result["reason"] in ("tsumo", "exhaustive")


def test_illegal_action_raises():
    env = MahjongEnv()
    env.reset(seed=0)
    hand = env.players[env.current].hand
    missing = int(np.flatnonzero(hand == 0)[0])
    with pytest.raises(ValueError):
        env.step(missing)


def test_other_hands_hidden():
    env = MahjongEnv()
    obs = env.reset(seed=3)
    assert obs["all_hands"] is None
    assert len(obs["hand"]) == 17


def test_websocket_plays_full_game(monkeypatch):
    monkeypatch.setenv("MAHJONG_BOT_DELAY", "0")
    from fastapi.testclient import TestClient
    from server.main import app

    seen = set()
    with TestClient(app).websocket_connect("/ws") as ws:
        for _ in range(2000):
            msg = ws.receive_json()
            if msg["type"] == "game_over":
                assert msg["state"]["all_hands"] is not None
                assert "discard" in seen, "前端收不到打牌事件"
                return
            if msg["type"] == "state":
                assert (msg["advice"] is not None) == msg["your_turn"]
                if msg["your_turn"]:
                    assert msg["advice"]["action"] in msg["legal"]
            for ev in msg.get("events", []):
                seen.add(ev["type"])
                if ev["type"] == "draw" and ev["seat"] != 0:
                    assert "tile" not in ev, "別家摸的牌外洩"
            if msg["type"] == "state" and msg["your_turn"]:
                legal = msg["legal"]
                ws.send_json({"type": "action", "action": A_WIN if A_WIN in legal else legal[0]})
        pytest.fail("牌局沒有結束")


def test_tsumo_path():
    """把手牌直接設成胡牌型，確認 env 會開放自摸並正確結束。"""
    env = MahjongEnv()
    env.reset(seed=0)
    seat = env.current
    env.players[seat].hand[:] = tiles_to_counts(WIN_17)
    env.last_drawn, env.just_drew = 26, True
    assert env.legal_actions(seat)[A_WIN]
    _, rewards, done, info = env.step(A_WIN)
    assert done and info["result"]["reason"] == "tsumo"
    assert rewards[seat] > 0 and abs(rewards.sum()) < 1e-6
    assert all(rewards[o] < 0 for o in range(4) if o != seat)
