import type { Advice, Decision } from "../types";
import { HINT_MODES, type HintMode, actionText, choiceNote, isGoodChoice, shantenLabel } from "../hint";
import { tileName } from "../tiles";
import { Tile } from "./Tile";

interface Props {
  mode: HintMode;
  onMode: (m: HintMode) => void;
  advice: Advice | null;
  lastDecision: Decision | null;
  selectedTile: number | null;
}

const MAX_ROWS = 5;

function ukeireText(list: [number, number][]) {
  return list.map(([t]) => tileName(t)).join("、");
}

function DiscardAdvice({ advice, selectedTile }: { advice: Extract<Advice, { kind: "discard" }>; selectedTile: number | null }) {
  const rows = advice.options.slice(0, MAX_ROWS);
  const sel = selectedTile !== null ? advice.options.find((o) => o.tile === selectedTile) : undefined;
  if (sel && !rows.includes(sel)) rows.push(sel);
  const main = advice.action < 34 ? advice.action : null;

  return (
    <>
      <div className="advice__main">
        {main !== null ? <Tile id={main} size="md" /> : <span className="advice__badge">{actionText(advice.action, advice)}</span>}
        <p>{advice.explain}</p>
      </div>
      <p className="advice__now">現在 {shantenLabel(advice.shanten)}，打完之後：</p>
      <table className="advice__table">
        <thead>
          <tr>
            <th scope="col">打</th>
            <th scope="col">打完</th>
            <th scope="col">進張</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((o) => (
            <tr
              key={o.tile}
              className={[o.best ? "is-best" : "", o.tile === selectedTile ? "is-selected" : ""].join(" ")}
            >
              <td>
                <Tile id={o.tile} size="sm" />
              </td>
              <td>{shantenLabel(o.shanten)}</td>
              <td title={ukeireText(o.ukeire)}>{o.ukeire_count} 張</td>
            </tr>
          ))}
        </tbody>
      </table>
      {sel ? (
        <p className="advice__sel">
          打{tileName(sel.tile)}：{sel.note}。{sel.ukeire.length > 0 && <>{sel.shanten === 0 ? "聽" : "進張"}{ukeireText(sel.ukeire)}。</>}
        </p>
      ) : (
        <p className="panel__muted">綠點是推薦的牌。點一張手牌，看打它差在哪裡。</p>
      )}
    </>
  );
}

function ResponseAdvice({ advice }: { advice: Extract<Advice, { kind: "response" }> }) {
  return (
    <>
      <div className="advice__main">
        <span className="advice__badge">{actionText(advice.action, advice)}</span>
        <p>{advice.explain}</p>
      </div>
      <ul className="advice__claims">
        <li>
          過：維持{shantenLabel(advice.pass.shanten)}，進張 {advice.pass.ukeire_count} 張
        </li>
        {advice.claims.map((c) => (
          <li key={c.action}>
            {actionText(c.action, advice)}
            {c.discard !== null && `再打${tileName(c.discard)}`}：{shantenLabel(c.shanten)}，進張 {c.ukeire_count} 張
          </li>
        ))}
      </ul>
    </>
  );
}

function recommendText(a: Advice): string {
  if (a.kind === "discard" && a.action < 34 && a.best_tiles.length > 1)
    return `打${a.best_tiles.map(tileName).join("、")}（一樣好）`;
  return actionText(a.action, a);
}

function Feedback({ d }: { d: Decision }) {
  const good = isGoodChoice(d);
  const note = good ? null : choiceNote(d);
  return (
    <div className={`feedback ${good ? "feedback--good" : "feedback--miss"}`} aria-live="polite">
      <p className="feedback__head">
        上一手你選了{actionText(d.action, d.advice)}
        <span className="feedback__tag">{good ? "跟推薦一樣" : "不是推薦"}</span>
      </p>
      {!good && (
        <p>
          推薦{recommendText(d.advice)}。{note && `你的選擇${note}。`}
        </p>
      )}
      <p className="feedback__why">{d.advice.explain}</p>
    </div>
  );
}

export function AdvicePanel({ mode, onMode, advice, lastDecision, selectedTile }: Props) {
  // 上一手的回饋：先猜模式一定顯示（那就是答案），提示模式只在沒照推薦時提醒
  const showFeedback =
    lastDecision !== null && (mode === "quiz" || (mode === "hint" && !isGoodChoice(lastDecision)));

  let body;
  if (mode === "off") {
    body = <p className="panel__muted">提示已關閉。</p>;
  } else if (advice && mode === "quiz") {
    body = <p className="panel__muted">輪到你了，先自己決定。做完之後這裡會告訴你推薦什麼、差在哪裡。</p>;
  } else if (advice && advice.kind === "discard") {
    body = <DiscardAdvice advice={advice} selectedTile={selectedTile} />;
  } else if (advice && advice.kind === "response") {
    body = <ResponseAdvice advice={advice} />;
  } else if (!showFeedback) {
    body = <p className="panel__muted">輪到你的時候，這裡會比較每張牌打出去之後的向聽數和進張數。</p>;
  }

  return (
    <section className="panel__hint" aria-label="出牌建議">
      <div className="panel__hint-head">
        <h2>出牌建議</h2>
        <div className="seg" role="group" aria-label="提示模式">
          {HINT_MODES.map((m) => (
            <button
              key={m.id}
              type="button"
              className="seg__btn"
              aria-pressed={mode === m.id}
              title={m.desc}
              onClick={() => onMode(m.id)}
            >
              {m.label}
            </button>
          ))}
        </div>
      </div>
      {showFeedback && <Feedback d={lastDecision!} />}
      {body}
    </section>
  );
}
