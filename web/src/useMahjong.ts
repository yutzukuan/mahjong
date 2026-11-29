import { useCallback, useEffect, useRef, useState } from "react";
import type { Advice, Decision, GameEvent, GameResult, GameState, MatchInfo, ServerMsg } from "./types";

export type ConnStatus = "connecting" | "open" | "closed";

const DEFAULT_URL = `ws://${window.location.hostname}:8000/ws`;
// 網址參數直接轉給 server：
//   ?seed=2001   重現同一串牌
//   ?rounds=1    一將只打東風圈（demo 用，預設 4 圈）
const PAGE = new URLSearchParams(window.location.search);
const WS_PARAMS = new URLSearchParams();
for (const key of ["seed", "rounds"]) {
  const v = PAGE.get(key);
  if (v && /^\d+$/.test(v)) WS_PARAMS.set(key, v);
}
export const WS_URL: string =
  (import.meta.env.VITE_WS_URL ?? DEFAULT_URL) + (WS_PARAMS.toString() ? `?${WS_PARAMS}` : "");

const MAX_EVENTS = 60;

export function useMahjong(url: string = WS_URL) {
  const [status, setStatus] = useState<ConnStatus>("connecting");
  const [state, setState] = useState<GameState | null>(null);
  const [legal, setLegal] = useState<number[]>([]);
  const [yourTurn, setYourTurn] = useState(false);
  const [events, setEvents] = useState<GameEvent[]>([]);
  const [result, setResult] = useState<{ result: GameResult; state: GameState; next: MatchInfo } | null>(null);
  const [match, setMatch] = useState<MatchInfo | null>(null);
  const [dealSerial, setDealSerial] = useState(0); // 每發一局牌 +1，前端用來播擲骰動畫
  const [error, setError] = useState<string | null>(null);
  const [advice, setAdvice] = useState<Advice | null>(null);
  const [decisions, setDecisions] = useState<Decision[]>([]);
  const wsRef = useRef<WebSocket | null>(null);
  const adviceRef = useRef<Advice | null>(null);

  const connect = useCallback(() => {
    wsRef.current?.close();
    setStatus("connecting");
    setResult(null);
    setEvents([]);
    setDecisions([]);
    const ws = new WebSocket(url);
    wsRef.current = ws;

    ws.onopen = () => setStatus("open");
    ws.onclose = () => {
      if (wsRef.current === ws) setStatus("closed");
    };
    ws.onmessage = (e: MessageEvent<string>) => {
      const msg = JSON.parse(e.data) as ServerMsg;
      if (msg.type === "state") {
        setState(msg.state);
        setLegal(msg.legal);
        setYourTurn(msg.your_turn);
        setAdvice(msg.advice);
        adviceRef.current = msg.advice;
        setError(null);
        setMatch(msg.match);
        if (msg.events.some((ev) => ev.type === "deal_done")) setDealSerial((n) => n + 1);
        if (msg.events.length) {
          setEvents((prev) => [...prev, ...msg.events].slice(-MAX_EVENTS));
        }
      } else if (msg.type === "game_over") {
        setState(msg.state);
        setLegal([]);
        setYourTurn(false);
        setAdvice(null);
        adviceRef.current = null;
        setResult({ result: msg.result, state: msg.state, next: msg.match });
      } else if (msg.type === "error") {
        setError(msg.message);
      }
    };
  }, [url]);

  useEffect(() => {
    connect();
    return () => {
      const ws = wsRef.current;
      wsRef.current = null;
      ws?.close();
    };
  }, [connect]);

  const send = useCallback((payload: object) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(payload));
  }, []);

  const sendAction = useCallback(
    (action: number) => {
      // 先鎖住，避免連點送出兩次
      const adv = adviceRef.current;
      if (adv) setDecisions((prev) => [...prev, { advice: adv, action }]);
      adviceRef.current = null;
      setYourTurn(false);
      setLegal([]);
      setAdvice(null);
      send({ type: "action", action });
    },
    [send],
  );

  // 打下一局（一將打完的話 server 會自動開新的一將）
  const newGame = useCallback(() => {
    setResult(null);
    setEvents([]);
    setDecisions([]);
    send({ type: "new_game" });
  }, [send]);

  const newMatch = useCallback(() => {
    setResult(null);
    setEvents([]);
    setDecisions([]);
    send({ type: "new_match" });
  }, [send]);

  return {
    status, state, legal, yourTurn, events, result, error, advice, decisions, match, dealSerial,
    sendAction, newGame, newMatch, reconnect: connect,
  };
}
