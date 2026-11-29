"""FastAPI + WebSocket：玩家固定坐 0 號位，其餘三家是規則型 bot。
一條連線就是一將（core.match.Match）：莊家會輪流、連莊，分數累計。

啟動：uvicorn server.main:app --reload
前端連線：ws://localhost:8000/ws

環境變數
    MAHJONG_BOT_DELAY   bot 出牌前等幾秒（預設 0.6）
    MAHJONG_BOT_NOISE   三家 bot 的失誤率，逗號分隔（預設 0.1,0.2,0.3）
    MAHJONG_DICE_DELAY  每局開始等幾秒讓前端播擲骰動畫，bot 才開始動（預設 4.8）
"""
from __future__ import annotations

import asyncio
import os

import numpy as np
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from agents.rule_agent import RuleAgent
from analysis.advisor import advise
from core.env import ACTION_NAMES, NUM_ACTIONS, MahjongEnv
from core.match import Match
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


def dice_delay() -> float:
    return float(os.getenv("MAHJONG_DICE_DELAY", "4.8"))


def make_bots() -> dict[int, RuleAgent]:
    raw = os.getenv("MAHJONG_BOT_NOISE", "0.1,0.2,0.3").split(",")
    noise = [float(x) for x in raw] + [0.2] * 3
    return {s: RuleAgent(noise=noise[s - 1]) for s in range(1, 4)}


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


async def send_state(ws: WebSocket, env: MahjongEnv, match: Match, cursor: int) -> int:
    """送出目前狀態，以及 log[cursor:] 這段期間發生的所有事件。回傳新的 cursor。"""
    mask = env.legal_actions(HUMAN_SEAT)
    obs = env.observe(HUMAN_SEAT)
    await ws.send_json({
        "type": "state",
        "state": obs,
        "legal": np.flatnonzero(mask).tolist(),
        "your_turn": bool(mask.any()),
        # 只用玩家自己看得到的資訊算，和 bot 相同；前端依提示模式決定要不要顯示
        "advice": advise(obs, mask) if mask.any() else None,
        "events": [public_event(ev, HUMAN_SEAT) for ev in env.log[cursor:]],
        "match": match.info(),
    })
    return len(env.log)


async def run_game(ws: WebSocket, env: MahjongEnv, bots: dict, match: Match) -> None:
    match.start_hand(env)
    cursor = await send_state(ws, env, match, 0)
    await asyncio.sleep(dice_delay())  # 前端在播擲骰動畫；玩家是莊家的話這段時間送來的動作會排隊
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
        cursor = await send_state(ws, env, match, cursor)

    await ws.send_json({
        "type": "game_over",
        "result": env.result,
        "state": env.observe(HUMAN_SEAT, reveal_all=True),
        "match": {**match.finish_hand(env.result), "history": match.history},  # 已經算好下一局的莊家
    })


@app.websocket("/ws")
async def ws_game(ws: WebSocket, seed: int | None = None, rounds: int = 4):
    """seed：指定牌局種子，第 k 局用 seed + k，同一個數字發出同一串牌（demo、除錯用）。
    rounds：一將打幾圈，4 是東南西北完整一將，1 是只打東風圈（demo 用）。

    局與局之間：送 {type: "new_game"} 打下一局（一將結束的話自動開新的一將），
    送 {type: "new_match"} 直接重開一將。
    """
    await ws.accept()
    env = MahjongEnv()
    bots = make_bots()
    rounds = min(4, max(1, rounds))
    match = Match(seed=seed, rounds=rounds)
    try:
        while True:
            await run_game(ws, env, bots, match)
            while True:
                msg = await ws.receive_json()
                if msg.get("type") == "new_game":
                    if match.over:
                        match = Match(seed=seed, rounds=rounds)
                    break
                if msg.get("type") == "new_match":
                    match = Match(seed=seed, rounds=rounds)
                    break
                await ws.send_json({"type": "error", "message": "這局已結束，送 {type: 'new_game'} 打下一局"})
    except WebSocketDisconnect:
        return
