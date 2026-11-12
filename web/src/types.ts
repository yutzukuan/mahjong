// 與 server/main.py 的 WebSocket 協定對應

export interface Meld {
  type: "chi" | "pon" | "kong_open" | "kong_add" | "kong_closed" | string;
  tiles: number[] | null; // 別家的暗槓看不到牌，會是 null
  from: number;
  called?: number; // 吃的時候被吃的那張
}

export interface GameResult {
  winner: number | null;
  reason: "tsumo" | "ron" | "exhaustive" | string;
  winning_tile: number | null;
  turn: number;
  loser?: number | null;
}

export interface GameState {
  seat: number;
  current: number | null;
  phase: "discard" | "response" | "end";
  pending: { tile: number; from: number } | null; // 有人打牌、等你決定吃碰槓胡時才有
  dealer: number;
  round_wind: number;
  turn: number;
  wall_remaining: number;
  live_remaining: number;
  hand: number[];
  hand_counts: number[];
  last_drawn: number | null;
  hand_sizes: number[];
  flowers: number[][];
  melds: Meld[][];
  discards: number[][];
  all_hands: number[][] | null;
  result: GameResult | null;
}

export interface GameEvent {
  type: string;
  seat?: number;
  tile?: number;
  tiles?: number[];
  from?: number;
  loser?: number | null;
  replacement?: boolean;
  winner?: number | null;
  reason?: string;
  winning_tile?: number | null;
}

export type ServerMsg =
  | { type: "state"; state: GameState; legal: number[]; your_turn: boolean; events: GameEvent[] }
  | { type: "game_over"; result: GameResult; state: GameState }
  | { type: "error"; message: string };
