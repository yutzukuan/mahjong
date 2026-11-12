import { Tile } from "./Tile";

interface Props {
  tiles: number[];
  position: "top" | "left" | "right" | "bottom";
  highlightLast: boolean;
}

export function Pond({ tiles, position, highlightLast }: Props) {
  return (
    <div className={`pond pond--${position}`}>
      {tiles.map((t, i) => (
        <Tile key={i} id={t} size="sm" recent={highlightLast && i === tiles.length - 1} />
      ))}
    </div>
  );
}
