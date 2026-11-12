"""終端機版的測試前端：還沒有 React 畫面時，用它確認 WebSocket 通了。

先開 server：uvicorn server.main:app
再跑：python -m scripts.ws_client
"""
from __future__ import annotations

import asyncio
import json
import sys

import websockets

from core.env import A_WIN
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
    return None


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
                hand = render(msg["state"])
                legal = set(msg["legal"])
                while True:
                    hint = "，輸入 h 自摸" if A_WIN in legal else ""
                    s = await ask(f"打哪張？輸入編號{hint}：")
                    if s == "h" and A_WIN in legal:
                        action = A_WIN
                        break
                    if s.isdigit() and int(s) < len(hand) and hand[int(s)] in legal:
                        action = hand[int(s)]
                        break
                    print("輸入不正確，再試一次")
                await ws.send(json.dumps({"type": "action", "action": action}))
            elif msg["type"] == "game_over":
                r = msg["result"]
                print("\n" + "#" * 60)
                if r["winner"] is None:
                    print("流局")
                else:
                    print(f"{SEAT_LABEL[r['winner']]} 自摸 {tile_name(r['winning_tile'])}")
                for s, h in enumerate(msg["state"]["all_hands"]):
                    print(f"{SEAT_LABEL[s]}：{fmt(h)}")
                if (await ask("再一局？(y/n) ")).lower() != "y":
                    return
                await ws.send(json.dumps({"type": "new_game"}))
            elif msg["type"] == "error":
                print(f"[錯誤] {msg['message']}")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "ws://localhost:8000/ws"))
