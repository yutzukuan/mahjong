import { tileInfo } from "../tiles";

export type TileSize = "lg" | "md" | "sm";

interface Props {
  id?: number;
  size?: TileSize;
  back?: boolean;
  selected?: boolean;
  playable?: boolean;
  recent?: boolean;
  drawn?: boolean;
  onClick?: () => void;
}

export function Tile({ id, size = "md", back, selected, playable, recent, drawn, onClick }: Props) {
  if (back || id === undefined) {
    return <span className={`tile tile--${size} tile--back`} aria-hidden="true" />;
  }
  const info = tileInfo(id);
  const cls = [
    "tile",
    `tile--${size}`,
    `tile--${info.kind}`,
    info.glyph ? `glyph-${info.glyph}` : "",
    selected ? "is-selected" : "",
    playable ? "is-playable" : "",
    recent ? "is-recent" : "",
    drawn ? "is-drawn" : "",
  ]
    .filter(Boolean)
    .join(" ");

  const face =
    info.num !== undefined ? (
      <>
        <span className="tile__num">{info.num}</span>
        <span className="tile__suit">{info.suit}</span>
      </>
    ) : info.glyph === "白" ? (
      <span className="tile__frame" />
    ) : (
      <span className="tile__glyph">{info.glyph}</span>
    );

  if (onClick) {
    return (
      <button type="button" className={cls} onClick={onClick} aria-label={info.name} aria-pressed={selected}>
        {face}
      </button>
    );
  }
  return (
    <span className={cls} role="img" aria-label={info.name}>
      {face}
    </span>
  );
}
