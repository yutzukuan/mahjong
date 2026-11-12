import { useCallback, useEffect, useRef, useState } from "react";
import type { GameEvent, GameResult, GameState, ServerMsg } from "./types";

export type ConnStatus = "connecting" | "open" | "closed";

const DEFAULT_URL = `ws://${window.location.hostname}:8000/ws`;
export const WS_URL: string = import.meta.env.VITE_WS_URL ?? DEFAULT_URL;

const MAX_EVENTS = 60;

export function useMahjong(url: string = WS_URL) {
  const [status, setStatus] = useState<ConnStatus>("connecting");
  const [state, setState] = useState<GameState | null>(null);
  const [legal, setLegal] = useState<number[]>([]);
  const [yourTurn, setYourTurn] = useState(false);
  const [events, setEvents] = useState<GameEvent[]>([]);
  const [result, setResult] = useState<{ result: GameResult; state: GameState } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);

  const connect = useCallback(() => {
    wsRef.current?.close();
    setStatus("connecting");
    setResult(null);
    setEvents([]);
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
        setError(null);
        if (msg.events.length) {
          setEvents((prev) => [...prev, ...msg.events].slice(-MAX_EVENTS));
        }
      } else if (msg.type === "game_over") {
        setState(msg.state);
        setLegal([]);
        setYourTurn(false);
        setResult({ result: msg.result, state: msg.state });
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
      setYourTurn(false);
      setLegal([]);
      send({ type: "action", action });
    },
    [send],
  );

  const newGame = useCallback(() => {
    setResult(null);
    setEvents([]);
    send({ type: "new_game" });
  }, [send]);

  return { status, state, legal, yourTurn, events, result, error, sendAction, newGame, reconnect: connect };
}
