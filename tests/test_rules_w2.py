"""W2 補完：一炮三響、MIGI、八仙過海、七搶一、莊家台與支付。"""
import pytest

from core.env import A_MIGI, A_PASS, A_PON, A_WIN, MahjongEnv, Phase
from core.tiles import tiles_to_counts

S9, EAST, NORTH = 26, 27, 30
WAIT_S9 = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, S9]


def setup(hands, current, drawn=None):
    env = MahjongEnv()
    env.reset(seed=0)
    for p in env.players:
        p.hand[:] = 0
        p.melds.clear()
        p.discards.clear()
        p.flowers.clear()
    for s, tiles in hands.items():
        env.players[s].hand[:] = tiles_to_counts(tiles)
    env.current, env.phase, env.pending = current, Phase.DISCARD, None
    env.just_drew, env.last_drawn = drawn is not None, drawn
    env.discard_count, env.any_meld = 0, False
    return env


def test_triple_ron_all_three_win():
    env = setup({0: [S9, EAST], 1: WAIT_S9, 2: WAIT_S9, 3: WAIT_S9}, 0)
    env.step(S9)
    for _ in range(3):
        env.step(A_WIN)
    r = env.result
    assert env.done and r["winners"] == [1, 2, 3] and r["loser"] == 0
    assert len(r["scores"]) == 3 and all(len(s["payments"]) == 1 for s in r["scores"])
    assert abs(sum(r["points"])) < 1e-6 and r["points"][0] < 0


def test_two_rons_closest_wins():
    env = setup({0: [S9, EAST], 1: WAIT_S9, 3: WAIT_S9}, 0)
    env.step(S9)
    env.step(A_WIN)
    env.step(A_WIN)
    assert env.result["winners"] == [1]


def test_dealer_tai_only_when_dealer_involved():
    env = setup({2: [S9, EAST], 1: WAIT_S9}, 2)   # 莊家是 0，沒參與
    env.step(S9)
    env.step(A_WIN)
    assert env.result["scores"][0]["payments"][0]["dealer_items"] == []
    env = setup({0: [S9, EAST], 1: WAIT_S9}, 0)   # 莊家放槍
    env.step(S9)
    env.step(A_WIN)
    pay = env.result["scores"][0]["payments"][0]
    assert [tuple(x) for x in pay["dealer_items"]] == [("莊家", 1)]


def test_migi_declare_lock_and_must_win():
    # 自家摸牌後打東就聽九條，可以喊 MIGI
    env = setup({0: WAIT_S9 + [EAST], 1: [S9, NORTH, NORTH, 0, 1]}, 0, drawn=EAST)
    mask = env.legal_actions(0)
    assert mask[A_MIGI]
    env.step(A_MIGI)
    mask = env.legal_actions(0)
    # 只能打讓自己聽牌的牌：打東聽九條、打九條聽東都可以；打一萬就不聽了
    assert mask[EAST] and mask[S9] and not mask[0]
    env.step(EAST)
    assert env.migi[0] and any(e["type"] == "migi" for e in env.log)

    # 下家打九條：自家只能胡，不能過
    env.current, env.phase = 1, Phase.DISCARD
    env.just_drew, env.last_drawn = True, S9
    env.step(S9)
    assert env.current == 0
    mask = env.legal_actions(0)
    assert mask[A_WIN] and not mask[A_PASS] and not mask[A_PON]
    env.step(A_WIN)
    items = dict(map(tuple, env.result["scores"][0]["items"]))
    assert items["MIGI"] == 8 and "門清" not in items


def test_migi_locked_hand_only_discards_drawn_tile():
    env = setup({0: WAIT_S9 + [EAST]}, 0, drawn=EAST)
    env.step(A_MIGI)
    env.step(EAST)
    env.phase, env.current, env.pending = Phase.DISCARD, 0, None
    env.players[0].hand[NORTH] += 1
    env.just_drew, env.last_drawn = True, NORTH
    mask = env.legal_actions(0)
    assert mask.sum() == 1 and mask[NORTH]


def test_migi_not_allowed_after_eight_discards_or_melds():
    env = setup({0: WAIT_S9 + [EAST]}, 0, drawn=EAST)
    env.discard_count = 8
    assert not env.legal_actions(0)[A_MIGI]
    env = setup({0: WAIT_S9 + [EAST]}, 0, drawn=EAST)
    env.any_meld = True
    assert not env.legal_actions(0)[A_MIGI]
    env = setup({0: [0, 4, 8, 12, 16, 20, 24, 27, 28, 29, 30, 31, 32, 33, 1, 5, 9]}, 0, drawn=9)
    assert not env.legal_actions(0)[A_MIGI]   # 打哪張都不會聽牌


def test_pon_blocks_migi_for_everyone():
    env = setup({3: [S9, EAST], 0: [S9, S9, NORTH]}, 3)
    env.step(S9)
    env.step(A_PON)
    assert env.any_meld


def test_eight_flowers_and_seven_rob_one():
    env = setup({}, 0)
    env.players[1].flowers = list(range(34, 41))   # 下家 7 張花
    env.wall.appendleft(41)                         # 自家下一張摸到第 8 張
    env.current = 3
    env._next_draw(3)
    assert env.done and env.result["reason"] == "seven_rob_one"
    assert env.result["winners"] == [1] and env.result["loser"] == 0

    env = setup({}, 0)
    env.players[0].flowers = list(range(34, 41))
    env.wall.appendleft(41)
    env._next_draw(3)
    assert env.done and env.result["reason"] == "eight_flowers"
    assert env.result["winners"] == [0] and len(env.result["scores"][0]["payments"]) == 3


@pytest.mark.parametrize("seed", range(3))
def test_random_games_points_sum_to_zero(seed):
    from agents.random_agent import RandomAgent
    env = MahjongEnv()
    agents = [RandomAgent(seed=seed * 10 + i) for i in range(4)]
    for g in range(100):
        env.reset(seed=seed * 1000 + g)
        while not env.done:
            s = env.current
            env.step(agents[s].act(env.observe(s), env.legal_actions(s)))
            assert env.total_tiles() == 144
        assert abs(sum(env.result["points"])) < 1e-6


def test_waiting_only_on_fifth_copy_is_not_real():
    from core.scoring import has_real_wait
    from core.shanten import shanten
    # 東東東東 南南南 西西西 北北北 中中中：公式說聽牌，但只等不存在的第五張東
    hand = tiles_to_counts([EAST] * 4 + [28] * 3 + [29] * 3 + [NORTH] * 3 + [31] * 3).tolist()
    assert shanten(hand, 5) == 0 and not has_real_wait(hand, 5)
    assert has_real_wait(tiles_to_counts(WAIT_S9).tolist(), 5)
