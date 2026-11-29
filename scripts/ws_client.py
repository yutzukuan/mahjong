"""終端機版的測試前端：還沒有 React 畫面時，用它確認 WebSocket 通了。

先開 server：uvicorn server.main:app
再跑：python -m scripts.ws_client
"""
from __future__ import annotations

import asyncio
import json
import sys

import websockets

from core.env import (
    A_CHI_HIGH, A_CHI_LOW, A_CHI_MID, A_KONG_ADD, A_KONG_CLOSED, A_KONG_OPEN,
    A_MIGI, A_PASS, A_PON, A_WIN, chi_tiles,
)
from core.tiles import tile_name

SEAT_LABEL = ["你", "下家", "對家", "上家"]


def fmt(tiles: list[int]) -> str:
    return " ".join(tile_name(t) for t in tiles) or "（無）"


def render(st: dict) -> None:
    print("\n" + "=" * 60)
    print(f"第 {st['turn']} 巡　牌牆剩 {st['live_remaining']} 張可摸")
    for s in (1, 2, 3):
        print(f"{SEAT_LABEL[s]}（{st['hand_sizes'][s]} 張）花：{fmt(st['flowers'][s])}")
        print(f"　棄牌：{fmt(st['discards'][s])}")
    print(f"你的棄牌：{fmt(st['discards'][0])}")
    print(f"你的花：{fmt(st['flowers'][0])}")
    hand = list(st["hand"])
    drawn = st["last_drawn"]
    if drawn is not None:
        hand.remove(drawn)
        hand.append(drawn)  # 剛摸的牌放最右邊
    print("你的手牌：")
    print("  ".join(f"[{i}]{tile_name(t)}" for i, t in enumerate(hand)))
    if drawn is not None:
        print(f"（剛摸：{tile_name(drawn)}，在最右邊）")
    return hand


def describe(ev: dict) -> str | None:
    who = SEAT_LABEL[ev["seat"]] if "seat" in ev else ""
    if ev["type"] == "discard":
        return f"{who} 打出 {tile_name(ev['tile'])}"
    if ev["type"] == "flower":
        return f"{who} 補花 {tile_name(ev['tile'])}"
    if ev["type"] in ("chi", "pon", "kong_open"):
        verb = {"chi": "吃", "pon": "碰", "kong_open": "槓"}[ev["type"]]
        return f"{who} {verb} {SEAT_LABEL[ev['from']]}的 {tile_name(ev['tile'])}"
    if ev["type"] in ("kong_closed", "kong_add"):
        return f"{who} {'暗槓' if ev['type'] == 'kong_closed' else '加槓'}"
    return None


async def respond(st: dict, legal: set[int]) -> int:
    """別家打牌、輪到你決定吃碰槓胡。"""
    t, frm = st["pending"]["tile"], st["pending"]["from"]
    opts = {"n": A_PASS}
    if A_WIN in legal:
        opts["h"] = A_WIN
    if A_PON in legal:
        opts["p"] = A_PON
    if A_KONG_OPEN in legal:
        opts["k"] = A_KONG_OPEN
    for i, a in enumerate((A_CHI_LOW, A_CHI_MID, A_CHI_HIGH), 1):
        if a in legal:
            opts[f"c{i}"] = a
    names = {A_PASS: "過", A_WIN: "胡", A_PON: "碰", A_KONG_OPEN: "槓"}
    desc = []
    for key, a in opts.items():
        label = names.get(a) or "吃 " + "".join(tile_name(x) for x in chi_tiles(a, t))
        desc.append(f"[{key}]{label}")
    print(f"\n{SEAT_LABEL[frm]} 打出 {tile_name(t)}　" + "  ".join(desc))
    while True:
        s = await ask("選擇：")
        if s in opts:
            return opts[s]
        print("輸入不正確，再試一次")


async def ask(prompt: str) -> str:
    return (await asyncio.to_thread(input, prompt)).strip()


async def main(url: str) -> None:
    async with websockets.connect(url) as ws:
        while True:
            msg = json.loads(await ws.recv())
            if msg["type"] == "state":
                for ev in msg.get("events", []):
                    line = describe(ev)
                    if line:
                        print(line)
                if not msg["your_turn"]:
                    continue
                legal = set(msg["legal"])
                if msg.get("advice"):
                    print(f"\n[建議] {msg['advice']['explain']}")
                if msg["state"]["phase"] == "response":
                    action = await respond(msg["state"], legal)
                    await ws.send(json.dumps({"type": "action", "action": action}))
                    continue
                hand = render(msg["state"])
                extra = {
                    "h": (A_WIN, "自摸"), "g": (A_KONG_CLOSED, "暗槓"),
                    "a": (A_KONG_ADD, "加槓"), "m": (A_MIGI, "喊 MIGI"),
                }
                extra = {k: v for k, v in extra.items() if v[0] in legal}
                while True:
                    hint = "".join(f"，{k} {v[1]}" for k, v in extra.items())
                    s = await ask(f"打哪張？輸入編號{hint}：")
                    if s in extra:
                        action = extra[s][0]
                        break
                    if s.isdigit() and int(s) < len(hand) and hand[int(s)] in legal:
                        action = hand[int(s)]
                        break
                    print("輸入不正確，再試一次")
                await ws.send(json.dumps({"type": "action", "action": action}))
            elif msg["type"] == "game_over":
                r = msg["result"]
                print("\n" + "#" * 60)
                if not r["winners"]:
                    print("流局")
                for sc in r["scores"]:
                    items = "、".join(f"{n} {t}" for n, t in sc["items"] + sc["dealer_items"])
                    print(f"{SEAT_LABEL[sc['seat']]} 胡：{sc['total_tai']} 台（{items}）")
                    for pay in sc["payments"]:
                        print(f"  {SEAT_LABEL[pay['from']]}付 {pay['tai']} 台 = {pay['points']} 點")
                for s, h in enumerate(msg["state"]["all_hands"]):
                    print(f"{SEAT_LABEL[s]}：{fmt(h)}　這局 {r['points'][s]:+g}　累計 {msg['match']['totals'][s]:+g}")
                m = msg["match"]
                if m["over"]:
                    print("一將打完了")
                if (await ask("下一局？(y/n) ")).lower() != "y":
                    return
                await ws.send(json.dumps({"type": "new_game"}))
            elif msg["type"] == "error":
                print(f"[錯誤] {msg['message']}")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "ws://localhost:8000/ws"))
