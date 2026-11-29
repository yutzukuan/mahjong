import type { Meld } from "../types";
import { Tile } from "./Tile";

interface Props {
  position: "top" | "left" | "right";
  label: string;
  wind: string;
  isDealer: boolean;
  streak: number; // 莊家連莊幾次
  isTurn: boolean;
  migi: boolean;
  handSize: number;
  flowers: number[];
  melds: Meld[];
  revealed: number[] | null;
}

export function Seat({ position, label, wind, isDealer, streak, isTurn, migi, handSize, flowers, melds, revealed }: Props) {
  return (
    <section className={`seat seat--${position}${isTurn ? " is-turn" : ""}`} aria-label={label}>
      <header className="seat__name">
        <span>{label}</span>
        <span className="seat__wind">{wind}</span>
        {isDealer && <span className="seat__dealer">莊{streak > 0 ? ` 連${streak}` : ""}</span>}
        {migi && <span className="seat__migi">MIGI</span>}
      </header>
      <div className="seat__hand">
        {revealed
          ? revealed.map((t, i) => <Tile key={i} id={t} size="sm" />)
          : Array.from({ length: handSize }, (_, i) =>
              position === "top" ? <Tile key={i} back size="sm" /> : <span key={i} className="tile-edge" />,
            )}
      </div>
      {(flowers.length > 0 || melds.length > 0) && (
        <div className="seat__extras">
          {melds.map((m, i) => (
            <span className="meld" key={`m${i}`}>
              {(m.tiles ?? [-1, -1, -1, -1]).map((t, j) =>
                t < 0 || (m.type === "kong_closed" && (j === 0 || j === 3)) ? (
                  <Tile key={j} back size="sm" />
                ) : (
                  <Tile key={j} id={t} size="sm" />
                ),
              )}
            </span>
          ))}
          {flowers.map((f) => (
            <Tile key={`f${f}`} id={f} size="sm" />
          ))}
        </div>
      )}
    </section>
  );
}
