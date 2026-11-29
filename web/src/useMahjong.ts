import { useCallback, useEffect, useRef, useState } from "react";
import type { Advice, Decision, GameEvent, GameResult, GameState, MatchInfo, ServerMsg } from "./types";

export type ConnStatus = "connecting" | "open" | "closed";

const DEFAULT_URL = `ws://${window.location.hostname}:8000/ws`;
// 網址加 ?seed=數字 可以重現同一副牌，例如 http://localhost:5173/?seed=2001
const SEED = new URLSearchParams(window.location.search).get("seed");
export const WS_URL: string =
  (import.meta.env.VITE_WS_URL ?? DEFAULT_URL) + (SEED && /^\d+$/.test(SEED) ? `?seed=${SEED}` : "");

const MAX_EVENTS = 60;

export function useMahjong(url: string = WS_URL) {
  const [status, setStatus] = useState<ConnStatus>("connecting");
  const [state, setState] = useState<GameState | null>(null);
  const [legal, setLegal] = useState<number[]>([]);
  const [yourTurn, setYourTurn] = useState(false);
  const [events, setEvents] = useState<GameEvent[]>([]);
  const [result, setResult] = useState<{ result: GameResult; state: GameState; next: MatchInfo } | null>(null);
  const [match, setMatch] = useState<MatchInfo | null>(null);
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
    status, state, legal, yourTurn, events, result, error, advice, decisions, match,
    sendAction, newGame, newMatch, reconnect: connect,
  };
}
