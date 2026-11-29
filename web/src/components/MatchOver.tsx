import { useEffect, useRef } from "react";
import type { HandRecord, MatchInfo } from "../types";
import { SEAT_LABEL, WINDS, tileName } from "../tiles";

interface Props {
  match: MatchInfo; // over 為 true，附 history
  onNewMatch: () => void;
}

const SEATS = [0, 1, 2, 3];

function signed(n: number) {
  return n > 0 ? `+${n}` : `${n}`;
}

function tone(n: number) {
  return n > 0 ? "is-up" : n < 0 ? "is-down" : "";
}

/** 一局的結果，一行字 */
function handText(h: HandRecord) {
  const tai = h.tai.length ? `，${h.tai.join("、")} 台` : "";
  const tile = h.winning_tile !== null ? ` ${tileName(h.winning_tile)}` : "";
  switch (h.reason) {
    case "exhaustive":
      return "流局";
    case "eight_flowers":
      return `${SEAT_LABEL[h.winners[0]]}八仙過海${tai}`;
    case "seven_rob_one":
      return `${SEAT_LABEL[h.winners[0]]}七搶一${tai}`;
    case "ron":
      return `${h.winners.map((w) => SEAT_LABEL[w]).join("、")}胡${SEAT_LABEL[h.loser!]}${tile}${tai}`;
    default:
      return `${SEAT_LABEL[h.winners[0]]}自摸${tile}${tai}`;
  }
}

interface SeatStats {
  seat: number;
  total: number;
  wins: number;
  tsumo: number;
  dealIn: number;
  maxTai: number;
  dealerHands: number;
}

function stats(match: MatchInfo): SeatStats[] {
  const hist = match.history ?? [];
  return SEATS.map((seat) => {
    const s: SeatStats = { seat, total: match.totals[seat], wins: 0, tsumo: 0, dealIn: 0, maxTai: 0, dealerHands: 0 };
    for (const h of hist) {
      const i = h.winners.indexOf(seat);
      if (i >= 0) {
        s.wins += 1;
        if (h.reason === "tsumo") s.tsumo += 1;
        s.maxTai = Math.max(s.maxTai, h.tai[i] ?? 0);
      }
      if (h.reason === "ron" && h.loser === seat) s.dealIn += 1;
      if (h.dealer === seat) s.dealerHands += 1;
    }
    return s;
  });
}

export function MatchOver({ match, onNewMatch }: Props) {
  const btn = useRef<HTMLButtonElement>(null);
  useEffect(() => btn.current?.focus(), []);
  const hist = match.history ?? [];
  const ranking = [...stats(match)].sort((a, b) => b.total - a.total);
  const draws = hist.filter((h) => h.reason === "exhaustive").length;
  const roundsText = match.rounds === 4 ? "東南西北四圈" : `${WINDS.slice(0, match.rounds).join("、")}風圈`;

  return (
    <div className="overlay" role="dialog" aria-modal="true" aria-labelledby="mo-title">
      <div className="result result--match">
        <h2 id="mo-title">一將結算</h2>
        <p className="result__sub">
          打完{roundsText}，共 {hist.length} 局（流局 {draws} 局）。每筆支付 = 底 3 點 + 台數 × 1 點。
        </p>

        <ol className="ranking">
          {ranking.map((s, i) => (
            <li key={s.seat} className={s.seat === 0 ? "is-me" : ""}>
              <span className="ranking__place">{i + 1}</span>
              <span className="ranking__who">{SEAT_LABEL[s.seat]}</span>
              <span className="ranking__stats">
                胡 {s.wins} 次（自摸 {s.tsumo}）・放槍 {s.dealIn} 次・當莊 {s.dealerHands} 局
                {s.maxTai > 0 ? `・最大 ${s.maxTai} 台` : ""}
              </span>
              <span className={`ranking__total ${tone(s.total)}`}>{signed(s.total)}</span>
            </li>
          ))}
        </ol>

        <div className="history">
          <table>
            <caption className="sr-only">每一局的結果與輸贏</caption>
            <thead>
              <tr>
                <th scope="col">局</th>
                <th scope="col">莊家</th>
                <th scope="col">結果</th>
                {SEATS.map((s) => (
                  <th scope="col" key={s} className="num">
                    {SEAT_LABEL[s]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {hist.map((h) => (
                <tr key={h.hand_no}>
                  <td>
                    {WINDS[h.round_wind - 27]}風 {h.hand_no + 1}
                  </td>
                  <td>
                    {SEAT_LABEL[h.dealer]}
                    {h.streak > 0 ? ` 連${h.streak}` : ""}
                  </td>
                  <td>{handText(h)}</td>
                  {SEATS.map((s) => (
                    <td key={s} className={`num ${tone(h.points[s])}`}>
                      {h.points[s] === 0 ? "" : signed(h.points[s])}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="result__actions">
          <button ref={btn} type="button" className="btn btn--primary" onClick={onNewMatch}>
            再打一將
          </button>
        </div>
      </div>
    </div>
  );
}
