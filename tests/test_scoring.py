"""台數：每個測試手排一副牌，對照台數表算出來的結果。"""
from core.scoring import WinContext, score_hand
from core.tiles import tiles_to_counts

M = lambda n: n - 1          # 一萬 = M(1)
P = lambda n: 8 + n          # 一筒 = P(1)
S = lambda n: 17 + n         # 一條 = S(1)
E, SO, W, N, RED, GREEN, WHITE = 27, 28, 29, 30, 31, 32, 33


def score(tiles, win, tsumo, seat=1, dealer=0, melds=None, flowers=None, **kw):
    ctx = WinContext(
        seat=seat, dealer=dealer, round_wind=E, hand=tiles_to_counts(tiles).tolist(),
        melds=melds or [], flowers=flowers or [], winning_tile=win, tsumo=tsumo, **kw,
    )
    r = score_hand(ctx)
    return r["tai"], dict((name, t) for name, t in r["items"])


def test_pinghu_ron():
    # 五組順子＋二萬對，兩面聽（三六條），放槍胡
    hand = [M(1), M(2), M(3), M(4), M(5), M(6), P(2), P(3), P(4), P(5), P(6), P(7),
            S(4), S(5), S(6), M(8), M(8)]
    tai, items = score(hand, win=S(6), tsumo=False)
    assert items == {"門清": 1, "平胡": 2}
    assert tai == 3


def test_menqing_tsumo_is_three():
    hand = [M(1), M(2), M(3), M(4), M(5), M(6), P(2), P(3), P(4), P(5), P(6), P(7),
            S(4), S(5), S(6), M(8), M(8)]
    tai, items = score(hand, win=S(6), tsumo=True)
    assert items["門清自摸"] == 3 and "門清" not in items and "自摸" not in items
    assert "平胡" not in items  # 自摸不算平胡


def test_migi_replaces_menqing():
    hand = [M(1), M(2), M(3), M(4), M(5), M(6), P(2), P(3), P(4), P(5), P(6), P(7),
            S(4), S(5), S(6), M(8), M(8)]
    tai, items = score(hand, win=S(6), tsumo=True, migi=True)
    assert items["MIGI"] == 8 and items["自摸"] == 1
    assert "門清自摸" not in items and "門清" not in items
    tai, items = score(hand, win=S(6), tsumo=False, migi=True)
    assert items["MIGI"] == 8 and "門清" not in items and "自摸" not in items


def test_single_wait():
    # 單吊九條
    hand = [M(1), M(2), M(3), M(4), M(5), M(6), M(7), M(8), M(9), P(1), P(2), P(3),
            P(4), P(5), P(6), S(9), S(9)]
    _, items = score(hand, win=S(9), tsumo=False)
    assert items["獨聽"] == 1 and "平胡" not in items


def test_pengpenghu_and_concealed_triplets():
    hand = [M(1)] * 3 + [P(5)] * 3 + [S(7)] * 3 + [E] * 3 + [N] * 3 + [RED] * 2
    tai, items = score(hand, win=RED, tsumo=True, seat=0)
    assert items["碰碰胡"] == 4
    assert items["五暗刻"] == 8
    assert items["門風"] == 1 and items["圈風"] == 1  # 莊家是東、東風局
    assert "三元牌" not in items                     # 紅中只是對子


def test_ron_completed_triplet_is_not_concealed():
    # 放槍胡北，北北北這組不是暗刻
    hand = [M(1)] * 3 + [P(5)] * 3 + [S(7)] * 3 + [N] * 3 + [M(2), M(3), M(4)] + [RED] * 2
    _, items = score(hand, win=N, tsumo=False)
    assert items["三暗刻"] == 2 and "四暗刻" not in items


def test_dragons():
    big = [RED] * 3 + [GREEN] * 3 + [WHITE] * 3 + [M(1), M(2), M(3), P(4), P(5), P(6), S(8), S(8)]
    _, items = score(big, win=S(8), tsumo=False)
    assert items["大三元"] == 8 and "三元牌" not in items
    small = [RED] * 3 + [GREEN] * 3 + [WHITE] * 2 + [M(1), M(2), M(3), P(4), P(5), P(6), S(1), S(2), S(3)]
    _, items = score(small, win=S(3), tsumo=False)
    assert items["小三元"] == 4 and "三元牌" not in items


def test_suits():
    one = [M(1), M(2), M(3), M(2), M(3), M(4), M(4), M(5), M(6), M(7), M(8), M(9), M(9), M(9), M(9), M(5), M(5)]
    _, items = score(one, win=M(5), tsumo=False)
    assert items["清一色"] == 8
    mixed = [M(1), M(2), M(3), M(4), M(5), M(6), M(7), M(8), M(9), E, E, E, N, N, N, RED, RED]
    _, items = score(mixed, win=RED, tsumo=False)
    assert items["混一色"] == 4
    honors = [E] * 3 + [SO] * 3 + [W] * 3 + [RED] * 3 + [GREEN] * 3 + [WHITE] * 2
    _, items = score(honors, win=WHITE, tsumo=False)
    assert items["字一色"] == 16 and items["碰碰胡"] == 4


def test_winds():
    hand = [E] * 3 + [SO] * 3 + [W] * 3 + [N] * 2 + [M(1), M(2), M(3), P(1), P(2), P(3)]
    _, items = score(hand, win=P(3), tsumo=False)
    assert items["小四喜"] == 8 and "門風" not in items and "圈風" not in items


def test_flowers():
    hand = [M(1), M(2), M(3), M(4), M(5), M(6), P(2), P(3), P(4), P(5), P(6), P(7),
            S(4), S(5), S(6), M(8), M(8)]
    # 南家（seat 1, dealer 0）的正花是 夏(35) 和 蘭(39)
    _, items = score(hand, win=S(6), tsumo=False, flowers=[35, 39, 36])
    assert items["正花"] == 2 and "平胡" not in items  # 有花就不算平胡
    _, items = score(hand, win=S(6), tsumo=False, flowers=[34, 35, 36, 37])
    assert items["花槓（春夏秋冬）"] == 2


def test_open_hand_and_quanqiuren():
    melds = [
        {"type": "chi", "tiles": [M(1), M(2), M(3)], "from": 0},
        {"type": "pon", "tiles": [P(5)] * 3, "from": 2},
        {"type": "chi", "tiles": [S(4), S(5), S(6)], "from": 0},
        {"type": "pon", "tiles": [N] * 3, "from": 3},
        {"type": "kong_open", "tiles": [W] * 4, "from": 2},
    ]
    _, items = score([RED, RED], win=RED, tsumo=False, melds=melds)
    assert items["全求人"] == 2 and "門清" not in items
    _, items = score([RED, RED], win=RED, tsumo=True, melds=melds)
    assert "全求人" not in items and items["自摸"] == 1


def test_best_decomposition_is_used():
    # 一一一二二二三三三萬：拆成三個刻子比三個順子台數高（三暗刻）
    hand = [M(1)] * 3 + [M(2)] * 3 + [M(3)] * 3 + [P(4), P(5), P(6), S(7), S(8), S(9), E, E]
    _, items = score(hand, win=E, tsumo=True)
    assert items["三暗刻"] == 2


def test_special_flower_wins():
    ctx = WinContext(seat=0, dealer=0, round_wind=E, hand=[0] * 34, melds=[], flowers=list(range(34, 42)),
                     winning_tile=None, tsumo=True, special="eight_flowers")
    assert score_hand(ctx) == {"tai": 8, "items": [["八仙過海", 8]]}
