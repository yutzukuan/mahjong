import { useEffect, useRef } from "react";
import type { GameResult, GameState } from "../types";
import { SEAT_LABEL, roundOf, tileName } from "../tiles";
import { Tile } from "./Tile";

interface Props {
  result: GameResult;
  state: GameState;
  onNewGame: () => void;
}

export function GameOver({ result, state, onNewGame }: Props) {
  const btn = useRef<HTMLButtonElement>(null);
  useEffect(() => btn.current?.focus(), []);

  const headline =
    result.winner === null
      ? "流局"
      : result.reason === "ron"
        ? `${SEAT_LABEL[result.winner]}胡${SEAT_LABEL[result.loser!]}的 ${tileName(result.winning_tile!)}`
        : `${SEAT_LABEL[result.winner]}自摸 ${tileName(result.winning_tile!)}`;

  return (
    <div className="overlay" role="dialog" aria-modal="true" aria-labelledby="go-title">
      <div className="result">
        <h2 id="go-title">{headline}</h2>
        <p className="result__sub">打了 {roundOf(result.turn)} 巡，牌牆剩 {state.live_remaining} 張</p>
        <ul className="result__hands">
          {(state.all_hands ?? []).map((hand, seat) => (
            <li key={seat} className={seat === result.winner ? "is-winner" : ""}>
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
            </li>
          ))}
        </ul>
        <button ref={btn} type="button" className="btn btn--primary" onClick={onNewGame}>
          再來一局
        </button>
      </div>
    </div>
  );
}
