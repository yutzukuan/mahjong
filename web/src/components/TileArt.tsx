// 筒子與條子的牌面圖案（自己畫的 SVG，排列照一般麻將牌）。
// 座標系統是 30 × 42，跟牌面的長寬比差不多。

const BLUE = "#1d4f99";
const GREEN = "#1d7a3d";
const RED = "#b2271f";
const IVORY = "#f7f2e4";

type P = [number, number, string];

// ---------------------------------------------------------------- 筒
function Dot({ x, y, r, c }: { x: number; y: number; r: number; c: string }) {
  return (
    <g>
      <circle cx={x} cy={y} r={r} fill={c} />
      <circle cx={x} cy={y} r={r * 0.68} fill={IVORY} />
      <circle cx={x} cy={y} r={r * 0.5} fill="none" stroke={c} strokeWidth={r * 0.12} />
      <circle cx={x} cy={y} r={r * 0.24} fill={c} />
    </g>
  );
}

const PIN: Record<number, { r: number; dots: P[] }> = {
  2: { r: 6.6, dots: [[15, 11, GREEN], [15, 31, BLUE]] },
  3: { r: 5.6, dots: [[7, 9, BLUE], [15, 21, RED], [23, 33, GREEN]] },
  4: { r: 5.6, dots: [[9, 12, BLUE], [21, 12, GREEN], [9, 30, GREEN], [21, 30, BLUE]] },
  5: { r: 5, dots: [[8, 9, BLUE], [22, 9, GREEN], [15, 21, RED], [8, 33, GREEN], [22, 33, BLUE]] },
  6: {
    r: 5,
    dots: [[9, 8, GREEN], [21, 8, GREEN], [9, 21, RED], [21, 21, RED], [9, 34, RED], [21, 34, RED]],
  },
  8: {
    r: 4.6,
    dots: [6, 16, 26, 36].flatMap((y) => [[9, y, BLUE] as P, [21, y, BLUE] as P]),
  },
  9: {
    r: 4.4,
    dots: ([[8, BLUE], [21, RED], [34, GREEN]] as [number, string][]).flatMap(([y, c]) =>
      [6, 15, 24].map((x) => [x, y, c] as P),
    ),
  },
};

function PinFace({ n }: { n: number }) {
  if (n === 1) {
    // 一筒：一個大的花紋圓
    return (
      <g>
        <circle cx={15} cy={21} r={12.5} fill={GREEN} />
        <circle cx={15} cy={21} r={10.6} fill={IVORY} />
        {Array.from({ length: 12 }, (_, i) => {
          const a = (i * Math.PI) / 6;
          return <circle key={i} cx={15 + Math.cos(a) * 8.6} cy={21 + Math.sin(a) * 8.6} r={1.25} fill={BLUE} />;
        })}
        <circle cx={15} cy={21} r={6.4} fill={RED} />
        <circle cx={15} cy={21} r={4.4} fill={IVORY} />
        <circle cx={15} cy={21} r={2.4} fill={RED} />
      </g>
    );
  }
  if (n === 7) {
    // 七筒：上面三個斜排，下面四個
    const top: P[] = [[6, 6, GREEN], [15, 11, GREEN], [24, 16, GREEN]];
    const bottom: P[] = [[9, 26, RED], [21, 26, RED], [9, 36, RED], [21, 36, RED]];
    return (
      <g>
        {top.map(([x, y, c], i) => <Dot key={i} x={x} y={y} r={4.2} c={c} />)}
        {bottom.map(([x, y, c], i) => <Dot key={`b${i}`} x={x} y={y} r={4.6} c={c} />)}
      </g>
    );
  }
  const { r, dots } = PIN[n];
  return (
    <g>
      {dots.map(([x, y, c], i) => (
        <Dot key={i} x={x} y={y} r={r} c={c} />
      ))}
    </g>
  );
}

// ---------------------------------------------------------------- 條
function Stick({ x, y, h, c, angle = 0 }: { x: number; y: number; h: number; c: string; angle?: number }) {
  const w = 4.8;
  const top = y - h / 2;
  return (
    <g transform={angle ? `rotate(${angle} ${x} ${y})` : undefined}>
      <rect x={x - w / 2} y={top} width={w} height={h} rx={1.5} fill={c} />
      <rect x={x - w / 2 + 1} y={top + 1.2} width={1.1} height={h - 2.4} rx={0.55} fill={IVORY} opacity={0.35} />
      <line x1={x - w / 2} x2={x + w / 2} y1={y} y2={y} stroke={IVORY} strokeWidth={0.9} />
      <line x1={x - w / 2 + 0.4} x2={x + w / 2 - 0.4} y1={top + 0.9} y2={top + 0.9} stroke={IVORY} strokeWidth={0.6} />
      <line x1={x - w / 2 + 0.4} x2={x + w / 2 - 0.4} y1={top + h - 0.9} y2={top + h - 0.9} stroke={IVORY} strokeWidth={0.6} />
    </g>
  );
}

type S = [number, number, string, number?];

const SOU: Record<number, { h: number; sticks: S[] }> = {
  2: { h: 16, sticks: [[15, 11, GREEN], [15, 31, BLUE]] },
  3: { h: 16, sticks: [[15, 11, GREEN], [9, 31, BLUE], [21, 31, BLUE]] },
  4: { h: 16, sticks: [[9, 11, GREEN], [21, 11, BLUE], [9, 31, BLUE], [21, 31, GREEN]] },
  5: {
    h: 15,
    sticks: [[7, 10, GREEN], [23, 10, BLUE], [15, 21, RED], [7, 32, BLUE], [23, 32, GREEN]],
  },
  6: {
    h: 16,
    sticks: [[7, 11, GREEN], [15, 11, GREEN], [23, 11, GREEN], [7, 31, BLUE], [15, 31, BLUE], [23, 31, BLUE]],
  },
  7: {
    h: 11,
    sticks: [
      [15, 7, RED],
      [7, 21, GREEN], [15, 21, GREEN], [23, 21, GREEN],
      [7, 35, BLUE], [15, 35, BLUE], [23, 35, BLUE],
    ],
  },
  // 八條：四個角直立，中間四根上排「\/」、下排「/\」，合起來像 M 疊在 W 上
  8: {
    h: 16,
    sticks: [
      [4.5, 11, GREEN], [10.6, 11, GREEN, -24], [19.4, 11, GREEN, 24], [25.5, 11, GREEN],
      [4.5, 31, BLUE], [10.6, 31, BLUE, 24], [19.4, 31, BLUE, -24], [25.5, 31, BLUE],
    ],
  },
  9: {
    h: 11,
    sticks: ([7, 21, 35] as number[]).flatMap((y) => [
      [7, y, GREEN] as S, [15, y, RED] as S, [23, y, BLUE] as S,
    ]),
  },
};

function Bird() {
  // 一條：站在竹枝上的鳥，尾羽往右上展開
  const DARK = "#145c2e";
  const GOLD = "#d39a1c";
  return (
    <g>
      {/* 尾羽 */}
      <path d="M17 25 C21 19 23 12 27.5 4 C26.5 13 24 20 19 26 Z" fill={GREEN} />
      <path d="M17.5 26 C22 22 26 18 29 13 C28 20 25 24 19.5 27.5 Z" fill={BLUE} />
      <path d="M16.5 24 C18 17 18.5 11 21.5 3.5 C22.5 11 21 19 18 25 Z" fill={BLUE} />
      {[
        [26.4, 7.8],
        [27.2, 15.6],
        [21.2, 7.4],
      ].map(([x, y], i) => (
        <g key={i}>
          <circle cx={x} cy={y} r={1.45} fill={IVORY} />
          <circle cx={x} cy={y} r={0.8} fill={RED} />
        </g>
      ))}
      {/* 竹枝 */}
      <rect x={3} y={36} width={24} height={3.4} rx={1.7} fill={GREEN} />
      <line x1={15} x2={15} y1={36} y2={39.4} stroke={IVORY} strokeWidth={0.8} />
      {/* 腳 */}
      <path d="M11.5 31.5 L11 36.2 M14.8 31.5 L15.4 36.2" stroke="#6b4f2a" strokeWidth={1.2} strokeLinecap="round" />
      {/* 身體、胸口、翅膀 */}
      <path d="M8 19 C8 14 13 13 16.5 16 C20.5 19.5 20.5 27 17 30.5 C14.5 33 9.5 32.5 8.4 28 C7.6 25 7.8 22 8 19 Z" fill={GREEN} />
      <path d="M8.2 19.5 C9.8 21 10.8 24.5 10.4 28.4 C10.2 29.8 9.4 30.4 8.7 29.6 C7.9 27 7.8 22.5 8.2 19.5 Z" fill={RED} />
      <path d="M12.5 20.5 C16 19.5 19.5 22.5 18.6 27.8 C15.8 28.6 13 26 12.5 20.5 Z" fill={DARK} />
      {/* 頭 */}
      <circle cx={10.2} cy={14.2} r={4.3} fill={BLUE} />
      <path d="M10.5 10 C10 7.5 11.5 5.8 13.8 6 C12.5 7.2 12.3 8.6 12.6 10.3 Z" fill={RED} />
      <path d="M6.2 13.6 L2.8 15 L6.4 15.8 Z" fill={GOLD} />
      <circle cx={9.3} cy={13.4} r={1.35} fill={IVORY} />
      <circle cx={9.1} cy={13.5} r={0.7} fill="#1d1d1b" />
    </g>
  );
}

function SouFace({ n }: { n: number }) {
  if (n === 1) return <Bird />;
  const { h, sticks } = SOU[n];
  return (
    <g>
      {sticks.map(([x, y, c, a], i) => (
        <Stick key={i} x={x} y={y} h={h} c={c} angle={a} />
      ))}
    </g>
  );
}

/** 筒子（id 9–17）或條子（id 18–26）的牌面 */
export function TileArt({ id }: { id: number }) {
  const n = (id % 9) + 1;
  return (
    <svg className="tile__art" viewBox="0 0 30 42" aria-hidden="true" focusable="false">
      {id < 18 ? <PinFace n={n} /> : <SouFace n={n} />}
    </svg>
  );
}
