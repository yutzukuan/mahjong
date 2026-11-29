"""出牌建議：建議一定合法、解釋裡的數字和計算結果一致、吃碰槓判斷正確。"""
import re

import numpy as np

from agents.random_agent import RandomAgent
from agents.rule_agent import RuleAgent
from analysis.advisor import advise, label
from core.env import (
    A_CHI_MID, A_KONG_CLOSED, A_PASS, A_PON, A_WIN, MahjongEnv, Phase,
)
from core.shanten import shanten
from core.tiles import tiles_to_counts

EAST, NORTH = 27, 30
# 一二三萬 四五萬 二三四筒 六六筒 五六七條 八八九條 東
EXAMPLE = [0, 1, 2, 3, 4, 10, 11, 12, 14, 14, 22, 23, 24, 25, 25, 26, EAST]


def setup(hands, current, drawn=None):
    env = MahjongEnv()
    env.reset(seed=0)
    for p in env.players:
        p.hand[:] = 0
        p.melds.clear()
        p.discards.clear()
    for s, tiles in hands.items():
        env.players[s].hand[:] = tiles_to_counts(tiles)
    env.current, env.phase, env.pending = current, Phase.DISCARD, None
    env.just_drew, env.last_drawn = drawn is not None, drawn
    return env


def test_example_hand_recommends_east():
    env = setup({0: EXAMPLE}, 0, drawn=EAST)
    a = advise(env.observe(0), env.legal_actions(0))
    assert a["action"] == EAST and a["best_tiles"] == [EAST]
    top = a["options"][0]
    assert (top["shanten"], top["ukeire_count"]) == (1, 18)
    assert "18 張" in a["explain"] and "東" in a["explain"]
    nine = next(o for o in a["options"] if o["tile"] == 26)
    assert nine["ukeire_count"] == 11 and "少 7 張" in nine["note"]


def test_numbers_in_explanation_match_options():
    """解釋裡出現的每個「N 張」都要能在 options 裡找到。"""
    rng = np.random.default_rng(0)
    env = MahjongEnv()
    bots = [RandomAgent(seed=i) for i in range(4)]
    checked = 0
    for g in range(30):
        env.reset(seed=g)
        while not env.done:
            s = env.current
            mask = env.legal_actions(s)
            if env.phase == Phase.DISCARD and not mask[A_WIN]:
                a = advise(env.observe(s), mask)
                counts = {o["ukeire_count"] for o in a["options"]}
                for n in re.findall(r"(\d+) 張", a["explain"]):
                    assert int(n) in counts, a["explain"]
                assert a["options"][0]["shanten"] <= min(o["shanten"] for o in a["options"])
                checked += 1
            env.step(bots[s].act(env.observe(s), mask))
    assert checked > 500


def test_advice_is_always_legal_and_rule_bots_finish():
    env = MahjongEnv()
    agents = [RuleAgent(noise=x, seed=i) for i, x in enumerate([0, 0.1, 0.2, 0.3])]
    reasons = {}
    for g in range(40):
        env.reset(seed=g)
        while not env.done:
            s = env.current
            mask = env.legal_actions(s)
            a = advise(env.observe(s), mask)
            assert mask[a["action"]], a
            env.step(agents[s].act(env.observe(s), mask))
            assert env.total_tiles() == 144
        reasons[env.result["reason"]] = reasons.get(env.result["reason"], 0) + 1
    # 照牌效打，和亂打不同，應該常常有人胡
    assert reasons.get("tsumo", 0) + reasons.get("ron", 0) >= 20


def test_win_is_recommended():
    win = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 26, 26]
    env = setup({0: win}, 0, drawn=26)
    a = advise(env.observe(0), env.legal_actions(0))
    assert a["action"] == A_WIN


def test_pon_recommended_when_it_reduces_shanten():
    # 自家：一二三萬 四五六萬 七八九萬 一二三筒 中中 + 東 北 南西 → 碰中可以前進
    hand = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 31, 31, EAST, NORTH]
    env = setup({3: [31, 33], 0: hand}, 3)
    env.step(31)
    assert env.current == 0 and env.phase == Phase.RESPONSE
    a = advise(env.observe(0), env.legal_actions(0))
    assert a["action"] == A_PON, a["explain"]
    assert a["claims"][0]["shanten"] < a["pass"]["shanten"]
    assert "碰中" in a["explain"]


def test_pass_recommended_when_claim_does_not_help():
    # 已經聽牌（四五筒等三筒、六筒）；上家打六萬，可以用四五萬或五七萬吃，
    # 但吃完還要打一張，最好也只是回到聽牌，所以建議過
    hand = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 26, 26]
    assert shanten(tiles_to_counts(hand), 5) == 0
    env = setup({3: [5, 33], 0: hand}, 3)
    env.step(5)
    mask = env.legal_actions(0)
    assert mask[A_CHI_MID] or mask[A_PON] or mask[34] or mask[36]
    assert not mask[A_WIN]
    a = advise(env.observe(0), mask)
    assert a["action"] == A_PASS
    assert "建議過" in a["explain"] and "聽牌" in a["explain"]


def test_closed_kong_suggested_when_harmless():
    hand = [EAST] * 4 + [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 26]
    env = setup({0: hand}, 0, drawn=EAST)
    env.discard_count = 8  # 過了 MIGI 的時機，不然會建議喊 MIGI
    a = advise(env.observe(0), env.legal_actions(0))
    assert a["action"] == A_KONG_CLOSED and "暗槓東" in a["explain"]


def test_label():
    assert label(-1) == "胡牌" and label(0) == "聽牌" and label(2) == "二向聽"


def test_migi_recommended_when_tenpai_possible():
    from core.env import A_MIGI
    hand = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 26, EAST]
    env = setup({0: hand}, 0, drawn=EAST)
    env.discard_count, env.any_meld = 0, False
    a = advise(env.observe(0), env.legal_actions(0))
    assert a["action"] == A_MIGI and "MIGI" in a["explain"]
    env.step(A_MIGI)
    a = advise(env.observe(0), env.legal_actions(0))
    assert a["action"] in (EAST, 26)
