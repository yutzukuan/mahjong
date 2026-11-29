import type { ReactNode } from "react";
import type { GameEvent } from "../types";
import { SEAT_LABEL, tileName } from "../tiles";

/** 結束事件的一句話，結算畫面也用 */
export function endText(ev: { winners?: number[]; reason?: string; loser?: number | null; winning_tile?: number | null }): string {
  const ws = ev.winners ?? [];
  const tile = ev.winning_tile !== null && ev.winning_tile !== undefined ? tileName(ev.winning_tile) : "";
  switch (ev.reason) {
    case "exhaustive":
      return "流局";
    case "eight_flowers":
      return `${SEAT_LABEL[ws[0]]}八仙過海`;
    case "seven_rob_one":
      return `${SEAT_LABEL[ws[0]]}七搶一（${SEAT_LABEL[ev.loser!]}摸到第八張花）`;
    case "ron":
      if (ws.length === 3) return `一炮三響：三家都胡${SEAT_LABEL[ev.loser!]}的 ${tile}`;
      return `${SEAT_LABEL[ws[0]]}胡${SEAT_LABEL[ev.loser!]}的 ${tile}`;
    default:
      return `${SEAT_LABEL[ws[0]]}自摸 ${tile}`;
  }
}

function describe(ev: GameEvent): string | null {
  const who = ev.seat !== undefined ? SEAT_LABEL[ev.seat] : "";
  switch (ev.type) {
    case "deal_done":
      return "開局";
    case "discard":
      return `${who}打出 ${tileName(ev.tile!)}`;
    case "flower":
      return `${who}補花 ${tileName(ev.tile!)}`;
    case "draw":
      if (ev.tile === undefined) return ev.replacement ? `${who}補一張牌` : null;
      return `你${ev.replacement ? "補摸到" : "摸到"} ${tileName(ev.tile)}`;
    case "chi":
    case "pon":
    case "kong_open": {
      const verb = { chi: "吃", pon: "碰", kong_open: "槓" }[ev.type];
      return `${who}${verb}${SEAT_LABEL[ev.from!]}的 ${tileName(ev.tile!)}`;
    }
    case "kong_add":
      return `${who}加槓 ${tileName(ev.tile!)}`;
    case "kong_closed":
      return ev.tile !== undefined ? `${who}暗槓 ${tileName(ev.tile)}` : `${who}暗槓`;
    case "migi":
      return `${who}喊 MIGI`;
    case "ron":
      return null; // 由 end 事件描述
    case "end":
      return endText(ev);
    default:
      return null;
  }
}

interface Props {
  events: GameEvent[];
  children: ReactNode; // 出牌建議區塊
}

export function SidePanel({ events, children }: Props) {
  const lines = events
    .map(describe)
    .filter((s): s is string => s !== null)
    .reverse();

  return (
    <aside className="panel">
      {children}
      <section className="panel__log" aria-label="對局紀錄">
        <h2>對局紀錄</h2>
        <ol>
          {lines.map((line, i) => (
            <li key={lines.length - i}>{line}</li>
          ))}
        </ol>
      </section>
    </aside>
  );
}
