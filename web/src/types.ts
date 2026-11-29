// 與 server/main.py 的 WebSocket 協定對應

export interface Meld {
  type: "chi" | "pon" | "kong_open" | "kong_add" | "kong_closed" | string;
  tiles: number[] | null; // 別家的暗槓看不到牌，會是 null
  from: number;
  called?: number; // 吃的時候被吃的那張
}

export interface Payment {
  from: number;
  tai: number; // 這筆的台數，含莊家台
  points: number; // 底 3 + 台數
  dealer_items: [string, number][]; // 這筆有算的莊家台（莊家、連N拉N），沒有就是空的
}

export interface Score {
  seat: number;
  tai: number; // 手牌的台，不含莊家台
  items: [string, number][];
  dealer_items: [string, number][]; // 胡的人是莊家才有
  total_tai: number; // tai + 胡的人自己的莊家台
  payments: Payment[];
}

/** 一將裡一局的紀錄 */
export interface HandRecord {
  hand_no: number;
  dealer: number;
  round_wind: number;
  streak: number;
  winners: number[];
  reason: GameResult["reason"];
  loser: number | null;
  winning_tile: number | null;
  tai: number[]; // 每個贏家的台（含自己的莊家台）
  points: number[];
}

/** 一將的進度：game_over 時已經是「下一局」的莊家、圈風、連莊數 */
export interface MatchInfo {
  hand_no: number;
  dealer: number;
  round_wind: number;
  streak: number;
  totals: number[];
  over: boolean;
  rounds: number; // 一將打幾圈，4 是完整一將
  history?: HandRecord[]; // 只有 game_over 會附
}

/** 牌墩：骰子決定在誰面前開門，牌頭、牌尾各被拿走幾張 */
export interface WallInfo {
  dice: number[];
  open_seat: number;
  open_stack: number; // 從那道牌墩右端（以主人看）數過幾墩開門
  front_taken: number;
  back_taken: number;
  reserved: number; // 最後幾張不摸（留牌）
}

export interface GameResult {
  winner: number | null;
  winners: number[];
  reason: "tsumo" | "ron" | "exhaustive" | "eight_flowers" | "seven_rob_one";
  winning_tile: number | null;
  turn: number;
  loser: number | null;
  scores: Score[];
  points: number[]; // 每家輸贏：每筆支付 = 底 3 + 台數
  dealer: number;
  streak: number;
  dealer_continues: boolean;
}

export interface GameState {
  seat: number;
  current: number | null;
  phase: "discard" | "response" | "end";
  pending: { tile: number; from: number } | null; // 有人打牌、等你決定吃碰槓胡時才有
  dealer: number;
  round_wind: number;
  streak: number; // 莊家連莊幾次
  turn: number;
  wall_remaining: number;
  live_remaining: number;
  discard_count: number;
  wall_info: WallInfo;
  migi: boolean[]; // 誰已經喊了 MIGI
  migi_pending: boolean; // 你按了 MIGI、還沒打牌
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
  winners?: number[];
  reason?: string;
  winning_tile?: number | null;
}

/** [牌 id, 剩幾張] */
export type Ukeire = [number, number];

export interface DiscardOption {
  tile: number;
  shanten: number; // 打完這張的向聽數，0 是聽牌
  ukeire: Ukeire[];
  ukeire_count: number;
  best: boolean;
  note: string; // 和推薦比的差別，例如「比推薦少 7 張進張」
}

export interface ClaimOption {
  action: number;
  label: string;
  meld: number[];
  discard: number | null;
  shanten: number;
  ukeire: Ukeire[];
  ukeire_count: number;
}

export interface Evaluation {
  shanten: number;
  ukeire: Ukeire[];
  ukeire_count: number;
}

export type Advice =
  | {
      kind: "discard";
      action: number;
      explain: string;
      shanten: number;
      options: DiscardOption[];
      best_tiles: number[];
    }
  | {
      kind: "response";
      action: number;
      explain: string;
      tile: number;
      pass: Evaluation;
      claims: ClaimOption[];
    };

/** 玩家做的一個決定，以及當時的建議；覆盤和「先猜」模式用 */
export interface Decision {
  advice: Advice;
  action: number;
}

export type ServerMsg =
  | {
      type: "state";
      state: GameState;
      legal: number[];
      your_turn: boolean;
      advice: Advice | null;
      events: GameEvent[];
      match: MatchInfo;
    }
  | { type: "game_over"; result: GameResult; state: GameState; match: MatchInfo }
  | { type: "error"; message: string };
