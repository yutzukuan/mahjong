import { useEffect, useRef } from "react";
import { A_PASS, A_WIN, ACTION_LABEL, SEAT_LABEL, chiTiles, isChi } from "../tiles";
import { Tile } from "./Tile";

interface Props {
  tile: number;
  from: number;
  legal: number[];
  advised: number | null; // 提示模式下建議的動作；不提示時是 null
  onAction: (a: number) => void;
}

/** 別家打牌、你可以吃碰槓胡時出現 */
export function ClaimBar({ tile, from, legal, advised, onAction }: Props) {
  const passRef = useRef<HTMLButtonElement>(null);
  useEffect(() => passRef.current?.focus(), [tile, from]);

  const order = [A_WIN, 38, 37, 34, 35, 36];
  const claims = order.filter((a) => legal.includes(a));

  return (
    <div className="claim" role="group" aria-label="吃碰槓胡">
      <span className="claim__what">
        {SEAT_LABEL[from]}打出 <Tile id={tile} size="md" recent />
      </span>
      <span className="claim__buttons">
        {claims.map((a) => (
          <button
            key={a}
            type="button"
            className={`btn ${a === A_WIN ? "btn--primary" : "btn--claim"}${advised === a ? " is-advised" : ""}`}
            onClick={() => onAction(a)}
          >
            {advised === a && <span className="advised-tag">建議</span>}
            {ACTION_LABEL[a]}
            {isChi(a) && (
              <span className="claim__chi">
                {chiTiles(a, tile).map((t) => (
                  <Tile key={t} id={t} size="sm" recent={t === tile} />
                ))}
              </span>
            )}
          </button>
        ))}
        <button
          ref={passRef}
          type="button"
          className={`btn${advised === A_PASS ? " is-advised" : ""}`}
          onClick={() => onAction(A_PASS)}
        >
          {advised === A_PASS && <span className="advised-tag">建議</span>}
          過
        </button>
      </span>
    </div>
  );
}
