import { useEffect, useRef } from "react";
import type { GameResult, GameState, MatchInfo, Payment } from "../types";
import { SEAT_LABEL, WINDS, roundOf, tileName } from "../tiles";
import { endText } from "./SidePanel";
import { Tile } from "./Tile";

interface Props {
  result: GameResult;
  state: GameState;
  next: MatchInfo; // 已經算好的下一局
  onNewGame: () => void;
  onNewMatch: () => void;
  onShowMatch: () => void; // 一將打完時看一將結算
}

const BASE_POINTS = 3; // 與 core/scoring.py 的 BASE_POINTS 相同

function signed(n: number) {
  return n > 0 ? `+${n}` : `${n}`;
}

function payText(p: Payment) {
  const dealer = p.dealer_items.length ? `（含${p.dealer_items.map(([n, t]) => `${n} ${t}`).join("、")}）` : "";
  return `${SEAT_LABEL[p.from]}付 ${p.tai} 台${dealer} = ${p.points} 點`;
}

function nextText(result: GameResult, next: MatchInfo, roundBefore: number) {
  if (next.over) return "這一將打完了";
  const who = SEAT_LABEL[next.dealer];
  const round = `${WINDS[next.round_wind - 27]}風圈`;
  if (result.dealer_continues) {
    const why = result.winners.length ? "莊家胡牌" : "流局";
    const n = next.streak;
    return `${why}，${who}連莊，下一局莊家台 = 莊家 1 + 連${n}拉${n} ${2 * n} = ${1 + 2 * n} 台`;
  }
  const roundChanged = next.round_wind !== roundBefore;
  return `下莊，下一局${who}當莊${roundChanged ? `，進入${round}` : ""}`;
}

export function GameOver({ result, state, next, onNewGame, onNewMatch, onShowMatch }: Props) {
  const btn = useRef<HTMLButtonElement>(null);
  useEffect(() => btn.current?.focus(), []);
  const winners = new Set(result.winners);
  const winTile = result.winning_tile;
  /** 胡牌的人：把胡的那張從手牌拿出來，另外放在最後標示（一炮三響時只有第一家的手牌裡有實體牌） */
  const winHand = (hand: number[], seat: number) => {
    if (!winners.has(seat) || winTile === null) return hand;
    const i = hand.indexOf(winTile);
    return i < 0 ? hand : [...hand.slice(0, i), ...hand.slice(i + 1)];
  };

  return (
    <div className="overlay" role="dialog" aria-modal="true" aria-labelledby="go-title">
      <div className="result">
        <h2 id="go-title">{endText(result)}</h2>
        <p className="result__sub">
          {WINDS[state.round_wind - 27]}風圈第 {next.hand_no} 局，{SEAT_LABEL[result.dealer]}當莊
          {result.streak > 0 ? ` 連 ${result.streak}` : ""}，打了 {roundOf(result.turn)} 巡，牌牆剩{" "}
          {state.live_remaining} 張
        </p>

        {result.scores.map((sc) => (
          <section key={sc.seat} className="score" aria-label={`${SEAT_LABEL[sc.seat]}的台數`}>
            <p className="score__head">
              {SEAT_LABEL[sc.seat]}胡 <b>{sc.total_tai} 台</b>
            </p>
            {sc.items.length + sc.dealer_items.length === 0 && <p className="score__none">沒有台型，只收底</p>}
            <ul className="score__items">
              {[...sc.items, ...sc.dealer_items].map(([name, tai]) => (
                <li key={name}>
                  {name} <b>{tai}</b>
                </li>
              ))}
            </ul>
            <p className="score__pay">{sc.payments.map(payText).join("；")}</p>
          </section>
        ))}

        <ul className="result__hands">
          <li className="result__head" aria-hidden="true">
            <span className="result__who" />
            <span className="result__tiles" />
            <span className="result__pts">這局</span>
            <span className="result__pts result__total">累計</span>
          </li>
          {(state.all_hands ?? []).map((hand, seat) => (
            <li key={seat} className={winners.has(seat) ? "is-winner" : ""}>
              <span className="result__who">
                {SEAT_LABEL[seat]}
                {seat === result.dealer && (
                  <span className="seat__dealer">莊{result.streak > 0 ? ` 連${result.streak}` : ""}</span>
                )}
              </span>
              <span className="result__tiles">
                {winHand(hand, seat).map((t, i) => (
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
                {winners.has(seat) && winTile !== null && (
                  <span className="result__win" aria-label={`胡的牌：${tileName(winTile)}`}>
                    <Tile id={winTile} size="sm" recent />
                    <span className="result__win-tag">{result.reason === "ron" ? "胡" : "自摸"}</span>
                  </span>
                )}
              </span>
              <span className={`result__pts ${tone(result.points[seat])}`}>{signed(result.points[seat])}</span>
              <span className={`result__pts result__total ${tone(next.totals[seat])}`}>{signed(next.totals[seat])}</span>
            </li>
          ))}
        </ul>
        <p className="result__note">
          每筆支付 = 底 {BASE_POINTS} 點 + 台數 × 1 點。{nextText(result, next, state.round_wind)}。
        </p>

        <div className="result__actions">
          <button ref={btn} type="button" className="btn btn--primary" onClick={next.over ? onShowMatch : onNewGame}>
            {next.over ? "看一將結算" : "下一局"}
          </button>
          {!next.over && (
            <button type="button" className="btn btn--plain" onClick={onNewMatch}>
              重開一將
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

function tone(n: number) {
  return n > 0 ? "is-up" : n < 0 ? "is-down" : "";
}
