import { useEffect, useMemo, useState } from "react";
import { AdvicePanel } from "./components/AdvicePanel";
import { ClaimBar } from "./components/ClaimBar";
import { GameOver } from "./components/GameOver";
import { MatchOver } from "./components/MatchOver";
import { Hand, arrangeHand } from "./components/Hand";
import { Pond } from "./components/Pond";
import { Seat } from "./components/Seat";
import { SidePanel } from "./components/SidePanel";
import { Tile } from "./components/Tile";
import { type DicePhase, WallRing } from "./components/WallRing";
import {
  A_KONG_ADD,
  A_KONG_CLOSED,
  A_MIGI,
  A_PASS,
  A_WIN,
  SEAT_LABEL,
  WINDS,
  roundOf,
  seatWind,
  tileName,
} from "./tiles";
import { type HintMode, loadHintMode, saveHintMode } from "./hint";
import { WS_URL, useMahjong } from "./useMahjong";

const ME = 0;
const ROLL_MS = 1200; // 骰子滾
const OPEN_MS = 1600; // 顯示點數、開門處
const DEAL_STEPS = 5; // 4 輪各 4 張，最後一輪莊家補第 17 張
const DEAL_STEP_MS = 320;
const RIGHT = 1;
const TOP = 2;
const LEFT = 3;

export default function App() {
  const {
    status, state, legal, yourTurn: serverTurn, events: allEvents, result, error, advice: serverAdvice,
    decisions, match, dealSerial, sendAction, newGame, newMatch, reconnect,
  } = useMahjong();

  // 每局開始：擲骰 1.2 秒 → 顯示點數、標出開門處 1.6 秒 → 從牌墩發牌（每人 4 張 × 4 輪，莊家再補 1 張）→ 開打
  // server 每局開始會等 MAHJONG_DICE_DELAY 秒，bot 才動
  const [dicePhase, setDicePhase] = useState<DicePhase>("idle");
  const [dealStep, setDealStep] = useState(DEAL_STEPS); // 發牌發到第幾輪，DEAL_STEPS 是發完
  useEffect(() => {
    if (!dealSerial) return;
    setDicePhase("rolling");
    setDealStep(0);
    const timers = [
      window.setTimeout(() => setDicePhase("open"), ROLL_MS),
      window.setTimeout(() => setDicePhase("dealing"), ROLL_MS + OPEN_MS),
      ...Array.from({ length: DEAL_STEPS }, (_, k) =>
        window.setTimeout(() => setDealStep(k + 1), ROLL_MS + OPEN_MS + (k + 1) * DEAL_STEP_MS),
      ),
      window.setTimeout(() => setDicePhase("idle"), ROLL_MS + OPEN_MS + DEAL_STEPS * DEAL_STEP_MS + 150),
    ];
    return () => timers.forEach((t) => window.clearTimeout(t));
  }, [dealSerial]);
  const starting = dicePhase !== "idle";
  // 開局動畫播完之前不能動作、不顯示建議和紀錄（紀錄裡有補花，會先洩漏手牌）
  const yourTurn = serverTurn && !starting;
  const advice = starting ? null : serverAdvice;
  const events = starting ? [] : allEvents;
  /** 發牌動畫中每人手上有幾張：每輪 4 張，最後一輪補齊（莊家第 17 張） */
  const dealt = (full: number) => (dicePhase === "idle" ? full : dealStep >= DEAL_STEPS ? full : Math.min(full, dealStep * 4));
  const [selected, setSelected] = useState<number | null>(null);
  const [showMatch, setShowMatch] = useState(false); // 一將結算畫面
  const [mode, setMode] = useState<HintMode>(loadHintMode);
  const changeMode = (m: HintMode) => {
    setMode(m);
    saveHintMode(m);
  };
  const showHint = mode === "hint" && advice !== null;

  // 手牌下方的提示點：只標推薦的牌，其他牌的差別看右側表格
  const hints = useMemo(() => {
    const m = new Map<number, "good" | "worse">();
    if (!showHint || advice.kind !== "discard" || advice.action >= 34) return m;
    for (const o of advice.options) if (o.best) m.set(o.tile, "good");
    return m;
  }, [showHint, advice]);

  const allSlots = useMemo(() => (state ? arrangeHand(state.hand, state.last_drawn) : []), [state]);
  const slots = starting ? allSlots.slice(0, dealt(allSlots.length)) : allSlots;
  const legalSet = useMemo(() => new Set(legal), [legal]);
  const playable = useMemo(
    () => slots.map((s, i) => (yourTurn && legalSet.has(s.tile) ? i : -1)).filter((i) => i >= 0),
    [slots, yourTurn, legalSet],
  );
  const responding = !!(state && state.phase === "response" && yourTurn && state.pending);
  // 自己摸牌時可以宣告的動作（打牌以外）
  const turnActions =
    state?.phase === "discard" ? legal.filter((a) => [A_WIN, A_MIGI, A_KONG_CLOSED, A_KONG_ADD].includes(a)) : [];

  // 換人或手牌變動就取消選取
  useEffect(() => setSelected(null), [state]);

  // 最新一張打出的牌；如果它已經被吃碰槓胡拿走，就不標示
  const lastDiscardSeat = useMemo(() => {
    for (let i = events.length - 1; i >= 0; i--) {
      const t = events[i].type;
      if (["chi", "pon", "kong_open", "ron"].includes(t)) return null;
      if (t === "discard") return events[i].seat ?? null;
    }
    return null;
  }, [events]);

  const clickTile = (i: number) => {
    if (selected === i) {
      sendAction(slots[i].tile);
      setSelected(null);
    } else {
      setSelected(i);
    }
  };

  // 鍵盤：左右鍵選牌，Enter 或空白鍵打出
  useEffect(() => {
    if (!responding) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        sendAction(A_PASS);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [responding, sendAction]);

  useEffect(() => {
    if (!yourTurn || playable.length === 0) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
        e.preventDefault();
        const pos = selected === null ? -1 : playable.indexOf(selected);
        const next =
          e.key === "ArrowRight"
            ? playable[(pos + 1) % playable.length]
            : playable[(pos - 1 + playable.length) % playable.length];
        setSelected(next);
      } else if ((e.key === "Enter" || e.key === " ") && selected !== null) {
        e.preventDefault();
        sendAction(slots[selected].tile);
        setSelected(null);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [yourTurn, playable, selected, slots, sendAction]);

  let statusLine = "";
  if (state) {
    if (dicePhase === "rolling") statusLine = `${SEAT_LABEL[state.dealer]}當莊，擲骰子`;
    else if (dicePhase === "open") statusLine = `在${SEAT_LABEL[state.wall_info.open_seat]}面前開門`;
    else if (dicePhase === "dealing") statusLine = "發牌中…";
    else if (state.phase === "end") statusLine = "本局結束";
    else if (responding && state.migi[ME]) statusLine = "已喊 MIGI，這張胡得了，一定要胡";
    else if (responding) statusLine = "要吃碰槓胡嗎？不要的話按「過」或 Esc";
    else if (yourTurn && state.migi_pending) statusLine = "選一張打出，打完就算喊 MIGI（只有打了會聽牌的牌能打）";
    else if (yourTurn && state.migi[ME] && legal.includes(A_WIN)) statusLine = "已喊 MIGI，摸到胡的牌了，一定要胡";
    else if (yourTurn && state.migi[ME]) statusLine = "已喊 MIGI，只能打摸到的牌";
    else if (yourTurn)
      statusLine =
        selected === null ? "輪到你出牌，點一張牌選取" : `再點一次打出${tileName(slots[selected].tile)}，或按 Enter`;
    else if (state.phase === "response") statusLine = "等其他家決定要不要吃碰";
    else if (state.current !== null && state.current !== ME) statusLine = `${SEAT_LABEL[state.current]}出牌中`;
  }

  const seatProps = (seat: number) =>
    state && {
      label: SEAT_LABEL[seat],
      wind: seatWind(seat, state.wall_info.open_seat),
      isDealer: state.dealer === seat,
      streak: state.streak,
      isTurn: state.current === seat,
      migi: state.migi[seat],
      handSize: dealt(state.hand_sizes[seat]),
      flowers: starting ? [] : state.flowers[seat],
      melds: state.melds[seat],
      revealed: state.all_hands ? state.all_hands[seat] : null,
    };

  return (
    <div className="app">
      <main className="table">
        {state ? (
          <>
            <Seat position="top" {...seatProps(TOP)!} />
            <Seat position="left" {...seatProps(LEFT)!} />
            <Seat position="right" {...seatProps(RIGHT)!} />

            <div className="center">
              <WallRing
                wall={state.wall_info}
                dealer={state.dealer}
                phase={dicePhase}
                dealtTiles={
                  dicePhase === "idle" || (dicePhase === "dealing" && dealStep >= DEAL_STEPS)
                    ? null
                    : dicePhase === "dealing"
                      ? dealStep * 16
                      : 0
                }
                ponds={{
                  top: <Pond position="top" tiles={state.discards[TOP]} highlightLast={lastDiscardSeat === TOP} />,
                  left: <Pond position="left" tiles={state.discards[LEFT]} highlightLast={lastDiscardSeat === LEFT} />,
                  right: (
                    <Pond position="right" tiles={state.discards[RIGHT]} highlightLast={lastDiscardSeat === RIGHT} />
                  ),
                  bottom: <Pond position="bottom" tiles={state.discards[ME]} highlightLast={lastDiscardSeat === ME} />,
                }}
                info={
                  <>
                    <span className="center__round">
                      {WINDS[state.round_wind - 27]}風圈{match && <small>第 {match.hand_no + 1} 局</small>}
                    </span>
                    <span className="center__dealer">
                      {SEAT_LABEL[state.dealer]}莊{state.streak > 0 ? `・連 ${state.streak}` : ""}
                    </span>
                    <span>
                      剩 {state.live_remaining} 張・{roundOf(state.turn)} 巡
                    </span>
                    <span className="center__dice">
                      骰 {state.wall_info.dice.reduce((x, y) => x + y, 0)}・{SEAT_LABEL[state.wall_info.open_seat]}開門
                    </span>
                  </>
                }
              />
            </div>

            <section className={`self${state.current === ME ? " is-turn" : ""}`} aria-label="你">
              <div className="self__bar">
                <span className="self__name">
                  你 <span className="seat__wind">{seatWind(ME, state.wall_info.open_seat)}</span>
                  {state.dealer === ME && (
                    <span className="seat__dealer">莊{state.streak > 0 ? ` 連${state.streak}` : ""}</span>
                  )}
                  {state.migi[ME] && <span className="seat__migi">MIGI</span>}
                </span>
                <span className="self__status" aria-live="polite">
                  {statusLine}
                </span>
                <span className="self__extras">
                  {(starting ? [] : state.flowers[ME]).map((f) => (
                    <Tile key={f} id={f} size="sm" />
                  ))}
                </span>
              </div>
              {responding && state.pending && (
                <ClaimBar
                  tile={state.pending.tile}
                  from={state.pending.from}
                  legal={legal}
                  advised={showHint ? advice.action : null}
                  onAction={sendAction}
                />
              )}
              <div className="self__row">
                <Hand
                  slots={slots}
                  legal={legalSet}
                  active={yourTurn && !responding}
                  selected={selected}
                  hints={hints}
                  onTileClick={clickTile}
                />
                {state.melds[ME].length > 0 && (
                  <div className="self__melds" aria-label="你的副露">
                    {state.melds[ME].map((m, i) => (
                      <span className="meld" key={i}>
                        {(m.tiles ?? []).map((t, j) =>
                          m.type === "kong_closed" && (j === 0 || j === 3) ? (
                            <Tile key={j} back size="md" />
                          ) : (
                            <Tile key={j} id={t} size="md" recent={m.called === t && j === m.tiles!.indexOf(t)} />
                          ),
                        )}
                      </span>
                    ))}
                  </div>
                )}
                <div className="self__actions">
                  {turnActions.map((a) => (
                    <button
                      key={a}
                      type="button"
                      className={`btn ${a === A_WIN ? "btn--primary" : "btn--claim"}${
                        showHint && advice.action === a ? " is-advised" : ""
                      }`}
                      onClick={() => sendAction(a)}
                    >
                      {showHint && advice.action === a && <span className="advised-tag">建議</span>}
                      {a === A_WIN ? "自摸" : a === A_MIGI ? "喊 MIGI" : a === A_KONG_CLOSED ? "暗槓" : "加槓"}
                    </button>
                  ))}
                </div>
              </div>
              {error && <p className="self__error">{error}</p>}
            </section>
          </>
        ) : (
          <p className="table__empty">{status === "connecting" ? "連線中…" : ""}</p>
        )}
      </main>

      <SidePanel events={events}>
        <AdvicePanel
          mode={mode}
          onMode={changeMode}
          advice={advice}
          lastDecision={decisions.length ? decisions[decisions.length - 1] : null}
          selectedTile={selected !== null && slots[selected] ? slots[selected].tile : null}
        />
      </SidePanel>

      {result && !showMatch && (
        <GameOver
          result={result.result}
          state={result.state}
          next={result.next}
          onNewGame={newGame}
          onNewMatch={newMatch}
          onShowMatch={() => setShowMatch(true)}
        />
      )}
      {result && showMatch && (
        <MatchOver
          match={result.next}
          onNewMatch={() => {
            setShowMatch(false);
            newGame(); // 一將已經結束，server 會開新的一將
          }}
        />
      )}

      {status === "closed" && (
        <div className="banner" role="alert">
          <p>
            連不到 {WS_URL}。先在另一個終端機執行 <code>uvicorn server.main:app --reload</code>，再按重新連線。
          </p>
          <button type="button" className="btn btn--primary" onClick={reconnect}>
            重新連線
          </button>
        </div>
      )}
    </div>
  );
}
