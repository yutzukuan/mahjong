import { useEffect, useRef } from "react";
import type { GameResult, GameState } from "../types";
import { SEAT_LABEL, roundOf } from "../tiles";
import { endText } from "./SidePanel";
import { Tile } from "./Tile";

interface Props {
  result: GameResult;
  state: GameState;
  onNewGame: () => void;
}

function signed(n: number) {
  return n > 0 ? `+${n}` : `${n}`;
}

export function GameOver({ result, state, onNewGame }: Props) {
  const btn = useRef<HTMLButtonElement>(null);
  useEffect(() => btn.current?.focus(), []);
  const winners = new Set(result.winners);

  return (
    <div className="overlay" role="dialog" aria-modal="true" aria-labelledby="go-title">
      <div className="result">
        <h2 id="go-title">{endText(result)}</h2>
        <p className="result__sub">打了 {roundOf(result.turn)} 巡，牌牆剩 {state.live_remaining} 張</p>

        {result.scores.map((sc) => (
          <section key={sc.seat} className="score" aria-label={`${SEAT_LABEL[sc.seat]}的台數`}>
            <p className="score__head">
              {SEAT_LABEL[sc.seat]}胡 <b>{sc.tai} 台</b>
            </p>
            <ul className="score__items">
              {sc.items.map(([name, tai]) => (
                <li key={name}>
                  {name} <b>{tai}</b>
                </li>
              ))}
            </ul>
            <p className="score__pay">
              {sc.payments
                .map((p) => `${SEAT_LABEL[p.from]}付 ${p.tai} 台${p.dealer ? "（含莊家 1）" : ""}`)
                .join("，")}
            </p>
          </section>
        ))}

        <ul className="result__hands">
          {(state.all_hands ?? []).map((hand, seat) => (
            <li key={seat} className={winners.has(seat) ? "is-winner" : ""}>
              <span className="result__who">{SEAT_LABEL[seat]}</span>
              <span className="result__tiles">
                {hand.map((t, i) => (
                  <Tile key={i} id={t} size="sm" />
                ))}
                {state.melds[seat].map((m, i) => (
                  <span className="meld" key={`m${i}`}>
                    {(m.tiles ?? []).map((t, j) => (
                      <Tile key={j} id={t} size="sm" />
                    ))}
                  </span>
                ))}
                {state.flowers[seat].map((f) => (
                  <Tile key={`f${f}`} id={f} size="sm" />
                ))}
              </span>
              {result.winners.length > 0 && (
                <span className={`result__pts ${result.points[seat] > 0 ? "is-up" : result.points[seat] < 0 ? "is-down" : ""}`}>
                  {signed(result.points[seat])}
                </span>
              )}
            </li>
          ))}
        </ul>
        {result.winners.length > 0 && <p className="result__note">輸贏的計法：每筆支付是底 1 加上台數。</p>}

        <button ref={btn} type="button" className="btn btn--primary" onClick={onNewGame}>
          再來一局
        </button>
      </div>
    </div>
  );
}
