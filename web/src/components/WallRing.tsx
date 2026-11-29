import type { ReactNode } from "react";
import type { WallInfo } from "../types";
import { SEAT_LABEL } from "../tiles";

/**
 * 桌子中央的牌墩：四家面前各 18 墩，每墩上下兩張，共 144 張。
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

interface Props {
  wall: WallInfo;
  children: ReactNode; // 中間的牌局資訊
}

export function WallRing({ wall, children }: Props) {
  const sides = buildWall(wall);
  const total = wall.dice.reduce((a, b) => a + b, 0);
  const left = TILES - wall.front_taken - wall.back_taken;

  return (
    <div
      className="wallring"
      role="group"
      aria-label={`牌墩，還有 ${left} 張；骰子 ${wall.dice.join("、")} 共 ${total} 點，在${SEAT_LABEL[wall.open_seat]}面前開門`}
    >
      {LAYOUT.map(({ seat, side, reverse }) => {
        const stacks = reverse ? [...sides[seat]].reverse() : sides[seat];
        return (
          <div key={side} className={`wall wall--${side}`} aria-hidden="true">
            {stacks.map((st, i) => (
              <span
                key={i}
                className={[
                  "stack",
                  `stack--${st.n}`,
                  st.reserved ? "is-reserved" : "",
                  st.head ? "is-head" : "",
                  st.open ? "is-open" : "",
                ]
                  .filter(Boolean)
                  .join(" ")}
              >
                {st.open && <span className="stack__door">門</span>}
              </span>
            ))}
          </div>
        );
      })}
      <div className="wallring__inner">
        {children}
        <span className="wallring__dice" title="骰子點數從莊家開始逆時針數，決定在誰面前開門">
          骰 {wall.dice.join("・")} → {SEAT_LABEL[wall.open_seat]}開門
        </span>
      </div>
    </div>
  );
}
