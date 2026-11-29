import type { Advice, Decision } from "./types";
import { A_KONG_ADD, A_KONG_CLOSED, A_MIGI, A_PASS, A_WIN, chiTiles, isChi, tileName } from "./tiles";

export type HintMode = "off" | "hint" | "quiz";

export const HINT_MODES: { id: HintMode; label: string; desc: string }[] = [
  { id: "off", label: "關閉", desc: "不顯示任何建議" },
  { id: "hint", label: "提示", desc: "輪到你時直接標出推薦" },
  { id: "quiz", label: "先猜", desc: "先自己打，打完再對答案" },
];

const KEY = "mahjong.hintMode";

export function loadHintMode(): HintMode {
  try {
    const v = window.localStorage.getItem(KEY);
    if (v === "off" || v === "hint" || v === "quiz") return v;
  } catch {
    /* 私密視窗等情況讀不到，用預設值 */
  }
  return "hint";
}

export function saveHintMode(m: HintMode) {
  try {
    window.localStorage.setItem(KEY, m);
  } catch {
    /* 存不了就算了，下次用預設值 */
  }
}

const CN = "零一二三四五六七八九十";
export const shantenLabel = (s: number) => (s < 0 ? "胡牌" : s === 0 ? "聽牌" : `${CN[s]}向聽`);

/** 動作的中文說法，例如「打東」「碰」「吃 三四五萬」 */
export function actionText(action: number, advice: Advice): string {
  if (action === A_WIN) return advice.kind === "discard" ? "自摸" : "胡";
  if (action === A_PASS) return "過";
  if (action === A_KONG_CLOSED) return "暗槓";
  if (action === A_KONG_ADD) return "加槓";
  if (action === A_MIGI) return "喊 MIGI";
  if (action === 37) return "碰";
  if (action === 38) return "槓";
  if (isChi(action) && advice.kind === "response")
    return `吃 ${chiTiles(action, advice.tile).map(tileName).join("")}`;
  return `打${tileName(action)}`;
}

/** 玩家的選擇算不算跟推薦一樣好 */
export function isGoodChoice(d: Decision): boolean {
  const a = d.advice;
  if (d.action === a.action) return true;
  if (a.action === A_WIN) return false; // 能胡卻沒胡
  if (a.kind === "discard") return a.best_tiles.includes(d.action);
  return false;
}

/** 玩家沒選推薦時，說明他選的那個差在哪 */
export function choiceNote(d: Decision): string | null {
  const a = d.advice;
  if (a.kind === "discard") {
    const o = a.options.find((x) => x.tile === d.action);
    return o ? o.note : null;
  }
  if (d.action === A_PASS) return `不吃不碰維持${shantenLabel(a.pass.shanten)}`;
  const c = a.claims.find((x) => x.action === d.action);
  if (!c) return null;
  return `${c.label}了之後是${shantenLabel(c.shanten)}，現在是${shantenLabel(a.pass.shanten)}`;
}
