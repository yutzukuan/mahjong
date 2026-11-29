"""W2：吃碰槓胡與優先權。每個測試都手排牌型，不靠隨機。"""
import pytest

from core.env import (
    A_CHI_HIGH, A_CHI_LOW, A_CHI_MID, A_KONG_ADD, A_KONG_CLOSED, A_KONG_OPEN,
    A_PASS, A_PON, A_WIN, MahjongEnv, Phase,
)
from core.tiles import tiles_to_counts

M1, M2, M3, M4, M5, M6, M7 = 0, 1, 2, 3, 4, 5, 6
S9 = 26
EAST, SOUTH, WEST, NORTH, RED = 27, 28, 29, 30, 31

# 等九條單吊：一二三萬 四五六萬 七八九萬 一二三筒 四五六筒 + 九條
WAIT_S9 = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, S9]


def setup(hands: dict[int, list[int]], current: int, drawn: int | None = None) -> MahjongEnv:
    """手排四家手牌，輪到 current 打牌。沒列到的座位手牌是空的，不會參與回應。"""
    env = MahjongEnv()
    env.reset(seed=0)
    for p in env.players:
        p.hand[:] = 0
        p.melds.clear()
        p.discards.clear()
    for s, tiles in hands.items():
        env.players[s].hand[:] = tiles_to_counts(tiles)
    env.current = current
    env.phase = Phase.DISCARD
    env.pending = None
    env.just_drew = drawn is not None
    env.last_drawn = drawn
    return env


def test_chi_only_from_left_player():
    # 上家（3）打五萬，自家（0）有四萬六萬可以吃；對家（2）也有四萬六萬但不能吃
    env = setup({3: [M5, EAST], 0: [M4, M6, NORTH], 2: [M4, M6, WEST]}, current=3)
    env.step(M5)
    assert env.phase == Phase.RESPONSE and env.current == 0
    mask = env.legal_actions(0)
    assert mask[A_CHI_MID] and not mask[A_CHI_LOW] and not mask[A_CHI_HIGH]
    env.step(A_CHI_MID)
    assert env.players[0].melds[0]["tiles"] == [M4, M5, M6]
    assert env.current == 0 and env.phase == Phase.DISCARD
    assert env.players[3].discards == []
    assert not env.just_drew  # 吃完直接打牌，不能自摸


def test_chi_variants():
    # 打三萬，手上有 一二 / 二四 / 四五 三種吃法
    env = setup({3: [M3], 0: [M1, M2, M4, M5]}, current=3)
    env.step(M3)
    mask = env.legal_actions(0)
    assert mask[A_CHI_LOW] and mask[A_CHI_MID] and mask[A_CHI_HIGH]


def test_no_chi_across_suits_or_honors():
    # 打九萬，手上有一筒二筒，不能跨花色吃
    env = setup({3: [8], 0: [9, 10, EAST]}, current=3)
    env.step(8)
    assert env.phase == Phase.DISCARD  # 沒人能回應，直接輪下家摸牌
    # 打東，手上有南西，字牌不能吃
    env = setup({3: [EAST], 0: [SOUTH, WEST, NORTH]}, current=3)
    env.step(EAST)
    assert env.phase == Phase.DISCARD


def test_pon_beats_chi():
    # 上家打五萬：自家能吃，對家能碰 → 先問對家；對家碰了就不用問自家
    env = setup({3: [M5, EAST], 0: [M4, M6, NORTH], 2: [M5, M5, WEST]}, current=3)
    env.step(M5)
    assert env.current == 2
    env.step(A_PON)
    assert env.current == 2 and env.phase == Phase.DISCARD
    assert env.players[2].melds[0] == {"type": "pon", "tiles": [M5, M5, M5], "from": 3}
    assert env.players[0].melds == []


def test_everyone_passes_then_next_draws():
    env = setup({3: [M5, EAST], 0: [M4, M6, NORTH], 2: [M5, M5, WEST]}, current=3)
    env.step(M5)
    env.step(A_PASS)
    env.step(A_PASS)
    assert env.phase == Phase.DISCARD and env.current == 0
    assert env.players[3].discards == [M5]
    assert env.just_drew


def test_ron_and_closest_player_wins():
    # 自家打九條，下家和對家都聽九條 → 下家截胡
    env = setup({0: [S9, EAST], 1: list(WAIT_S9), 2: list(WAIT_S9)}, current=0)
    env.step(S9)
    assert env.current == 1 and env.legal_actions(1)[A_WIN]
    env.step(A_WIN)  # 下家喊胡
    env.step(A_WIN)  # 對家也喊胡
    assert env.done
    assert env.result["winner"] == 1
    assert env.result["reason"] == "ron" and env.result["loser"] == 0
    assert env.players[1].hand_size == 17


def test_ron_rewards():
    env = setup({0: [S9, EAST], 1: list(WAIT_S9)}, current=0)
    env.step(S9)
    _, rewards, done, _ = env.step(A_WIN)
    assert done and rewards[1] > 0 and rewards[1] == -rewards[0]
    assert rewards[2] == rewards[3] == 0


def test_win_beats_pon():
    # 下家可以碰九條，對家可以胡 → 對家胡
    env = setup({0: [S9, EAST], 1: [S9, S9, NORTH], 2: list(WAIT_S9)}, current=0)
    env.step(S9)
    assert env.current == 2  # 能胡的先問
    env.step(A_WIN)
    assert env.done and env.result["winner"] == 2

    # 對家不胡，才問下家要不要碰
    env = setup({0: [S9, EAST], 1: [S9, S9, NORTH], 2: list(WAIT_S9)}, current=0)
    env.step(S9)
    env.step(A_PASS)
    assert env.current == 1
    env.step(A_PON)
    assert env.players[1].melds[0]["type"] == "pon"


def test_open_kong_draws_replacement():
    env = setup({3: [RED, EAST], 0: [RED, RED, RED, NORTH]}, current=3)
    wall_before = len(env.wall)
    env.step(RED)
    assert env.legal_actions(0)[A_KONG_OPEN]
    env.step(A_KONG_OPEN)
    assert env.players[0].melds[0]["type"] == "kong_open"
    assert env.current == 0 and env.just_drew
    assert len(env.wall) < wall_before  # 從牌尾補了一張


def test_closed_kong():
    env = setup({0: [EAST] * 4 + [M1, M2, M3]}, current=0, drawn=EAST)
    assert env.legal_actions(0)[A_KONG_CLOSED]
    env.step(A_KONG_CLOSED)
    assert env.players[0].melds[0] == {"type": "kong_closed", "tiles": [EAST] * 4, "from": 0}
    assert env.players[0].hand[EAST] == 0 and env.just_drew


def test_closed_kong_hidden_from_others():
    env = setup({0: [EAST] * 4 + [M1, M2, M3]}, current=0, drawn=EAST)
    env.step(A_KONG_CLOSED)
    assert env.observe(1)["melds"][0][0]["tiles"] is None
    assert env.observe(0)["melds"][0][0]["tiles"] == [EAST] * 4


def test_add_kong():
    env = setup({0: [EAST, M1, M2]}, current=0, drawn=EAST)
    env.players[0].melds.append({"type": "pon", "tiles": [EAST] * 3, "from": 2})
    assert env.legal_actions(0)[A_KONG_ADD]
    env.step(A_KONG_ADD)
    assert env.players[0].melds[0]["type"] == "kong_add"
    assert env.players[0].melds[0]["tiles"] == [EAST] * 4


def test_tsumo_after_pon_uses_fewer_sets():
    # 碰了一組之後，手牌只要 4 組 + 1 對（14 張）就能胡
    hand = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, S9, S9]
    env = setup({0: hand}, current=0, drawn=S9)
    env.players[0].melds.append({"type": "pon", "tiles": [EAST] * 3, "from": 2})
    assert env.legal_actions(0)[A_WIN]


def test_cannot_kong_or_pon_when_not_your_response():
    env = setup({3: [M5, EAST], 0: [M4, M6, NORTH], 2: [M5, M5, WEST]}, current=3)
    env.step(M5)
    assert not env.legal_actions(0).any()  # 先問能碰的對家，還沒輪到能吃的自家
    with pytest.raises(ValueError):
        env.step(A_CHI_MID)  # 現在是對家在回答，對家不能吃
