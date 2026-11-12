// 牌 id 編碼與 core/tiles.py 相同

const NUMS = "一二三四五六七八九";
const HONORS = ["東", "南", "西", "北", "中", "發", "白"];
const FLOWERS = ["春", "夏", "秋", "冬", "梅", "蘭", "竹", "菊"];

export const SEAT_LABEL = ["你", "下家", "對家", "上家"];
export const WINDS = ["東", "南", "西", "北"];

export const A_WIN = 41;
export const ACTION_LABEL: Record<number, string> = {
  34: "吃", 35: "吃", 36: "吃", 37: "碰", 38: "槓", 39: "加槓", 40: "暗槓", 41: "胡", 42: "過",
};

export type TileKind = "man" | "pin" | "sou" | "honor" | "flower";

export interface TileInfo {
  kind: TileKind;
  name: string;
  num?: string;
  suit?: string;
  glyph?: string;
}

export function tileInfo(id: number): TileInfo {
  if (id < 27) {
    const suitIdx = Math.floor(id / 9);
    const kind = (["man", "pin", "sou"] as const)[suitIdx];
    const num = NUMS[id % 9];
    const suit = "萬筒條"[suitIdx];
    return { kind, name: num + suit, num, suit };
  }
  if (id < 34) {
    const g = HONORS[id - 27];
    return { kind: "honor", name: g, glyph: g };
  }
  const g = FLOWERS[id - 34];
  return { kind: "flower", name: g, glyph: g };
}

export const tileName = (id: number) => tileInfo(id).name;

/** 莊家是東，往下家依序南西北 */
export function seatWind(seat: number, dealer: number): string {
  return WINDS[(seat - dealer + 4) % 4];
}

/** env 的 turn 是摸牌次數，四家各摸一次算一巡 */
export const roundOf = (turn: number) => Math.max(1, Math.ceil(turn / 4));
