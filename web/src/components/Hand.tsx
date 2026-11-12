import { Tile } from "./Tile";

export interface HandSlot {
  tile: number;
  drawn: boolean;
}

/** 排序好的手牌；剛摸的那張抽出來放最右邊 */
export function arrangeHand(hand: number[], lastDrawn: number | null): HandSlot[] {
  const tiles = [...hand];
  let drawn: number | null = null;
  if (lastDrawn !== null) {
    const i = tiles.indexOf(lastDrawn);
    if (i >= 0) {
      tiles.splice(i, 1);
      drawn = lastDrawn;
    }
  }
  const slots = tiles.map((tile) => ({ tile, drawn: false }));
  if (drawn !== null) slots.push({ tile: drawn, drawn: true });
  return slots;
}

interface Props {
  slots: HandSlot[];
  legal: Set<number>;
  active: boolean;
  selected: number | null;
  onTileClick: (index: number) => void;
}

export function Hand({ slots, legal, active, selected, onTileClick }: Props) {
  return (
    <div className="rack" role="group" aria-label="你的手牌">
      <div className="rack__tiles">
        {slots.map((s, i) => {
          const playable = active && legal.has(s.tile);
          return (
            <Tile
              key={`${i}-${s.tile}`}
              id={s.tile}
              size="lg"
              drawn={s.drawn}
              playable={playable}
              selected={selected === i}
              onClick={playable ? () => onTileClick(i) : undefined}
            />
          );
        })}
      </div>
      <div className="rack__bar" aria-hidden="true" />
    </div>
  );
}
