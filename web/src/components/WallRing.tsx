import type { ReactNode } from "react";
import type { WallInfo } from "../types";
import { SEAT_LABEL } from "../tiles";
import { Die, RollingDice } from "./Dice";

/**
 * 桌子中央：四道牌墩（各 18 墩，每墩上下兩張，共 144 張），牌河和牌局資訊在牌墩裡面。
 *
 * 從上往下看，順時針的順序是 你(0) → 上家(3) → 對家(2) → 下家(1)。
 * 每道牌墩的 p = 0 是牌墩主人右手邊那一端，順時針往主人左手邊走。
 * 開門：在 open_seat 面前數過 open_stack 墩，下一墩是牌頭（第 0 墩），順時針往下摸；
 * 開門處另一邊是牌尾（第 71 墩），補花、槓從那裡往回補。
 */
const CLOCKWISE = [0, 3, 2, 1];
const STACKS = 18;
const RING = STACKS * 4;
const TILES = RING * 2;

export interface Stack {
  n: 0 | 1 | 2; // 還剩幾張
  reserved: boolean; // 留牌，不會摸到
  head: boolean; // 下一張從這墩摸
  open: boolean; // 開門的第一墩
}

/** 回傳每家面前 18 墩，index 是 p（從牌墩主人的右手邊數） */
export function buildWall(w: WallInfo): Stack[][] {
  const sides: Stack[][] = [0, 1, 2, 3].map(() =>
    Array.from({ length: STACKS }, () => ({ n: 0 as const, reserved: false, head: false, open: false })),
  );
  const start = CLOCKWISE.indexOf(w.open_seat) * STACKS + w.open_stack;
  const end = TILES - w.back_taken; // 牌尾往回拿到這裡為止
  const reservedFrom = end - w.reserved;
  let headFound = false;
  for (let d = 0; d < RING; d++) {
    const ring = (start + d) % RING;
    const st = sides[CLOCKWISE[Math.floor(ring / STACKS)]][ring % STACKS];
    const left = [2 * d, 2 * d + 1].filter((k) => k >= w.front_taken && k < end);
    st.n = left.length as 0 | 1 | 2;
    st.reserved = left.length > 0 && left.every((k) => k >= reservedFrom);
    st.open = d === 0;
    if (!headFound && left.some((k) => k < reservedFrom)) {
      st.head = true;
      headFound = true;
    }
  }
  return sides;
}

type Side = "bottom" | "left" | "top" | "right";
// 畫面上的排列方向：下方牌墩 p=0 在右邊，所以要反過來；左邊 p=0 在下面，也要反過來
const LAYOUT: { seat: number; side: Side; reverse: boolean }[] = [
  { seat: 2, side: "top", reverse: false },
  { seat: 3, side: "left", reverse: true },
  { seat: 1, side: "right", reverse: false },
  { seat: 0, side: "bottom", reverse: true },
];

/** 開局動畫的階段：rolling 骰子在滾、open 顯示點數並標出開門處、dealing 發牌、idle 平常 */
export type DicePhase = "idle" | "rolling" | "open" | "dealing";

interface Props {
  wall: WallInfo;
  dealer: number;
  phase: DicePhase;
  dealtTiles: number | null; // 發牌動畫中已從牌頭拿走幾張；null 表示照實際狀態
  info: ReactNode; // 平常中間顯示的牌局資訊
  ponds: Record<Side, ReactNode>;
}

export function WallRing({ wall, dealer, phase, dealtTiles, info, ponds }: Props) {
  // 擲骰時牌還沒發，牌墩是滿的；發牌時照進度從牌頭拿走（補花的牌尾最後才拿）
  const shown =
    phase === "idle"
      ? wall
      : dealtTiles === null
        ? wall
        : { ...wall, front_taken: Math.min(wall.front_taken, dealtTiles), back_taken: 0 };
  const sides = buildWall(shown);
  const total = wall.dice.reduce((a, b) => a + b, 0);
  const left = TILES - wall.front_taken - wall.back_taken;

  return (
    <div
      className={`wallring wallring--${phase}`}
      role="group"
      aria-label={`牌墩，還有 ${left} 張；骰子 ${wall.dice.join("、")} 共 ${total} 點，在${SEAT_LABEL[wall.open_seat]}面前開門`}
    >
      {LAYOUT.map(({ seat, side, reverse }) => {
        const stacks = reverse ? [...sides[seat]].reverse() : sides[seat];
        return (
          <div
            key={side}
            className={`wall wall--${side}${phase === "open" && seat === wall.open_seat ? " is-opening" : ""}`}
            aria-hidden="true"
          >
            {stacks.map((st, i) => (
              <span
                key={i}
                className={[
                  "stack",
                  `stack--${st.n}`,
                  st.reserved && phase !== "rolling" ? "is-reserved" : "",
                  st.head && (phase === "idle" || phase === "dealing") ? "is-head" : "",
                  st.open ? "is-open" : "",
                ]
                  .filter(Boolean)
                  .join(" ")}
              >
                {st.open && phase !== "rolling" && <span className="stack__door">門</span>}
              </span>
            ))}
          </div>
        );
      })}

      <div className="wallring__inner">
        <div className="wallring__pond wallring__pond--top">{ponds.top}</div>
        <div className="wallring__pond wallring__pond--left">{ponds.left}</div>
        <div className="wallring__pond wallring__pond--right">{ponds.right}</div>
        <div className="wallring__pond wallring__pond--bottom">{ponds.bottom}</div>
        <div className="wallring__info" aria-live="polite">
          {phase === "rolling" && (
            <>
              <RollingDice />
              <span>{SEAT_LABEL[dealer]}當莊</span>
              <span>擲骰中…</span>
            </>
          )}
          {phase === "open" && (
            <>
              <span className="dice">
                {wall.dice.map((v, i) => (
                  <Die key={i} value={v} />
                ))}
              </span>
              <b className="wallring__total">{total} 點</b>
              <span>從莊家{SEAT_LABEL[dealer]}數 {total}</span>
              <span>
                → <b>{SEAT_LABEL[wall.open_seat]}</b>面前開門
              </span>
              <span>{SEAT_LABEL[wall.open_seat]}是東風（門風）</span>
            </>
          )}
          {phase === "dealing" && (
            <>
              <span className="center__dealer">發牌中</span>
              <span>從「門」開始拿牌</span>
            </>
          )}
          {phase === "idle" && info}
        </div>
      </div>
    </div>
  );
}
