import { tileInfo } from "../tiles";
import { TileArt } from "./TileArt";

export type TileSize = "lg" | "md" | "sm";

interface Props {
  id?: number;
  size?: TileSize;
  back?: boolean;
  selected?: boolean;
  playable?: boolean;
  recent?: boolean;
  drawn?: boolean;
  hint?: "good" | "worse";
  onClick?: () => void;
}

export function Tile({ id, size = "md", back, selected, playable, recent, drawn, hint, onClick }: Props) {
  if (back || id === undefined) {
    return <span className={`tile tile--${size} tile--back`} aria-hidden="true" />;
  }
  const info = tileInfo(id);
  const cls = [
    "tile",
    `tile--${size}`,
    `tile--${info.kind}`,
    info.glyph ? `glyph-${info.glyph}` : "",
    info.group ? `tile--g-${info.group}` : "",
    selected ? "is-selected" : "",
    playable ? "is-playable" : "",
    recent ? "is-recent" : "",
    drawn ? "is-drawn" : "",
  ]
    .filter(Boolean)
    .join(" ");

  const face =
    info.kind === "pin" || info.kind === "sou" ? (
      <TileArt id={id} />
    ) : info.num !== undefined ? (
      <>
        <span className="tile__num">{info.num}</span>
        <span className="tile__suit">{info.suit}</span>
      </>
    ) : info.glyph === "白" ? (
      <span className="tile__frame" />
    ) : info.corner ? (
      <>
        <span className="tile__corner">{info.corner}</span>
        <span className="tile__glyph">{info.glyph}</span>
      </>
    ) : (
      <span className="tile__glyph">{info.glyph}</span>
    );

  const dot = hint && <span className={`tile__hint tile__hint--${hint}`} aria-hidden="true" />;
  const label = info.name + (info.corner ? ` ${info.corner}` : "") + (hint === "good" ? "，推薦" : hint === "worse" ? "，打了會退向聽" : "");

  if (onClick) {
    return (
      <button type="button" className={cls} onClick={onClick} aria-label={label} aria-pressed={selected}>
        {face}
        {dot}
      </button>
    );
  }
  return (
    <span className={cls} role="img" aria-label={label}>
      {face}
      {dot}
    </span>
  );
}
