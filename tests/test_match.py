"""底 3 點、莊家／連莊台、打一將的輪莊。"""
from core.env import A_WIN, MahjongEnv
from core.match import Match
from core.scoring import BASE_POINTS, WinContext, score_hand
from core.tiles import EAST, tiles_to_counts
from tests.test_rules_w2 import S9, WAIT_S9, setup

SOUTH, NORTH = EAST + 1, EAST + 3


def ron(dealer, streak, discarder, winner):
    env = setup({discarder: [S9, EAST], winner: WAIT_S9}, discarder)
    env.dealer, env.streak = dealer, streak
    env.step(S9)
    while not env.done:
        env.step(A_WIN)
    return env.result


def test_payment_is_base_3_plus_tai():
    r = ron(dealer=0, streak=0, discarder=2, winner=1)   # 莊家沒參與
    sc = r["scores"][0]
    pay = sc["payments"][0]
    assert pay["tai"] == sc["tai"] and pay["points"] == BASE_POINTS + sc["tai"]
    assert r["points"][1] == pay["points"] and r["points"][2] == -pay["points"]


def test_dealer_win_shows_dealer_items_and_total():
    r = ron(dealer=1, streak=2, discarder=2, winner=1)   # 莊家連 2 胡牌
    sc = r["scores"][0]
    assert [tuple(x) for x in sc["dealer_items"]] == [("莊家", 1), ("連2拉2", 4)]
    assert sc["total_tai"] == sc["tai"] + 5
    assert sc["payments"][0]["tai"] == sc["total_tai"]


def test_dealer_pays_streak_tai_when_dealing_in():
    r = ron(dealer=2, streak=1, discarder=2, winner=1)   # 莊家連 1 放槍
    sc = r["scores"][0]
    assert sc["dealer_items"] == [] and sc["total_tai"] == sc["tai"]
    assert sc["payments"][0]["tai"] == sc["tai"] + 3     # 莊家 1 + 連1拉1 2


def test_tsumo_only_dealer_payment_has_dealer_tai():
    env = setup({1: WAIT_S9 + [S9]}, 1, drawn=S9)
    env.dealer, env.streak = 0, 0
    env.step(A_WIN)
    pays = {p["from"]: p for p in env.result["scores"][0]["payments"]}
    base = env.result["scores"][0]["tai"]
    assert pays[0]["tai"] == base + 1 and pays[2]["tai"] == pays[3]["tai"] == base
    assert abs(sum(env.result["points"])) < 1e-6


def test_no_river_bottom_but_sea_bottom_counts():
    hand = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, S9, S9]
    kw = dict(seat=1, dealer=0, round_wind=EAST, hand=tiles_to_counts(hand).tolist(),
              melds=[], flowers=[], winning_tile=S9, last_tile=True)
    ron_items = dict(map(tuple, score_hand(WinContext(tsumo=False, **kw))["items"]))
    tsumo_items = dict(map(tuple, score_hand(WinContext(tsumo=True, **kw))["items"]))
    assert "河底撈魚" not in ron_items and "海底撈月" not in ron_items
    assert tsumo_items["海底撈月"] == 1


def fake(winners, dealer_continues):
    return {"points": [0, 0, 0, 0], "winners": winners, "reason": "x", "dealer_continues": dealer_continues}


def test_dealer_keeps_on_win_or_draw_and_passes_otherwise():
    m = Match()
    m.finish_hand(fake([0], True))
    assert (m.dealer, m.streak) == (0, 1)
    m.finish_hand(fake([], True))        # 流局也連莊
    assert (m.dealer, m.streak) == (0, 2)
    m.finish_hand(fake([2], False))
    assert (m.dealer, m.streak, m.round_wind) == (1, 0, EAST)


def test_round_wind_advances_and_match_ends_after_north():
    m = Match()
    for _ in range(4):
        m.finish_hand(fake([1], False))
    assert (m.dealer, m.round_wind) == (0, SOUTH)
    for _ in range(11):
        m.finish_hand(fake([1], False))
    assert m.round_wind == NORTH and not m.over
    m.finish_hand(fake([1], False))
    assert m.over and m.hand_no == 16


def test_match_runs_with_real_games_and_totals_zero_sum():
    from agents.rule_agent import RuleAgent
    env, m = MahjongEnv(), Match(seed=5)
    agents = [RuleAgent(noise=0.2, seed=i) for i in range(4)]
    for _ in range(12):
        m.start_hand(env)
        assert env.dealer == m.dealer and env.streak == m.streak
        while not env.done:
            s = env.current
            env.step(agents[s].act(env.observe(s), env.legal_actions(s)))
        m.finish_hand(env.result)
    assert abs(sum(m.totals)) < 1e-6 and len(m.history) == 12


def test_east_only_match_ends_after_four_dealers():
    m = Match(rounds=1)
    for _ in range(3):
        m.finish_hand(fake([1], False))
    assert not m.over
    m.finish_hand(fake([1], False))
    assert m.over and len(m.info(full=True)["history"]) == 4


def test_wall_info_tracks_front_and_back_draws():
    env = MahjongEnv()
    for seed in range(20):
        env.reset(seed=seed, dealer=seed % 4)
        w = env.wall_info()
        assert all(1 <= d <= 6 for d in w["dice"]) and w["open_stack"] == sum(w["dice"])
        assert w["open_seat"] == (env.dealer + sum(w["dice"]) - 1) % 4
        # 發完牌、莊家摸第 17 張：牌頭至少摸了 65 張，補花從牌尾補
        assert w["front_taken"] == 65 and w["back_taken"] == len(sum((p.flowers for p in env.players), []))
        assert w["front_taken"] + w["back_taken"] + len(env.wall) == 144


def test_dice_do_not_change_the_deal():
    """骰子在洗牌之後才擲，剩下的牌牆就是原本洗好的牌扣掉牌頭、牌尾拿走的。"""
    import random
    from core.tiles import build_wall
    env = MahjongEnv()
    env.reset(seed=2001)
    wall = build_wall()
    random.Random(2001).shuffle(wall)
    w = env.wall_info()
    assert list(env.wall) == wall[w["front_taken"]:144 - w["back_taken"]]
