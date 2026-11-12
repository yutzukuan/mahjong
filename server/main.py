"""FastAPI + WebSocket：玩家固定坐 0 號位，其餘三家是 bot。

啟動：uvicorn server.main:app --reload
前端連線：ws://localhost:8000/ws
"""
from __future__ import annotations

import asyncio
import os

import numpy as np
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from agents.random_agent import RandomAgent
from core.env import ACTION_NAMES, NUM_ACTIONS, MahjongEnv
from core.tiles import TILE_NAMES

HUMAN_SEAT = 0

app = FastAPI(title="Taiwan Mahjong")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 開發用，讓 Vite (localhost:5173) 能連
    allow_methods=["*"],
    allow_headers=["*"],
)


def bot_delay() -> float:
    return float(os.getenv("MAHJONG_BOT_DELAY", "0.6"))


@app.get("/api/tiles")
def tiles():
    """牌 id 對應的名稱，前端畫牌用。"""
    return {"names": TILE_NAMES, "actions": {str(k): v for k, v in ACTION_NAMES.items()}}


def public_event(ev: dict, viewer: int) -> dict:
    """把 log 事件轉成 viewer 能看的版本：別家摸到什麼牌要藏起來。"""
    if ev["type"] == "draw" and ev["seat"] != viewer:
        return {"type": "draw", "seat": ev["seat"]}
    if ev["type"] == "kong_closed" and ev["seat"] != viewer:
        return {"type": "kong_closed", "seat": ev["seat"]}
    return ev


async def send_state(ws: WebSocket, env: MahjongEnv, cursor: int) -> int:
    """送出目前狀態，以及 log[cursor:] 這段期間發生的所有事件。回傳新的 cursor。"""
    mask = env.legal_actions(HUMAN_SEAT)
    await ws.send_json({
        "type": "state",
        "state": env.observe(HUMAN_SEAT),
        "legal": np.flatnonzero(mask).tolist(),
        "your_turn": bool(mask.any()),
        "events": [public_event(ev, HUMAN_SEAT) for ev in env.log[cursor:]],
    })
    return len(env.log)


async def run_game(ws: WebSocket, env: MahjongEnv, bots: dict, seed: int | None) -> None:
    env.reset(seed=seed)
    cursor = await send_state(ws, env, 0)
    while not env.done:
        seat = env.current
        if seat == HUMAN_SEAT:
            msg = await ws.receive_json()
            if msg.get("type") != "action":
                await ws.send_json({"type": "error", "message": "現在要送 {type: 'action', action: n}"})
                continue
            action = msg.get("action")
            mask = env.legal_actions(HUMAN_SEAT)
            if not isinstance(action, int) or not (0 <= action < NUM_ACTIONS) or not mask[action]:
                await ws.send_json({"type": "error", "message": f"不合法的動作：{action}"})
                continue
            env.step(action)
        else:
            await asyncio.sleep(bot_delay())
            env.step(bots[seat].act(env.observe(seat), env.legal_actions(seat)))
        cursor = await send_state(ws, env, cursor)

    await ws.send_json({
        "type": "game_over",
        "result": env.result,
        "state": env.observe(HUMAN_SEAT, reveal_all=True),
    })


@app.websocket("/ws")
async def ws_game(ws: WebSocket):
    await ws.accept()
    env = MahjongEnv()
    bots = {s: RandomAgent() for s in range(1, 4)}
    try:
        seed = None
        while True:
            await run_game(ws, env, bots, seed)
            # 等前端說要開新局
            while True:
                msg = await ws.receive_json()
                if msg.get("type") == "new_game":
                    seed = msg.get("seed")
                    break
                await ws.send_json({"type": "error", "message": "牌局已結束，送 {type: 'new_game'} 開新局"})
    except WebSocketDisconnect:
        return
