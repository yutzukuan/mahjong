import { useEffect, useState } from "react";

// 3×3 格子裡哪幾格有點；台灣、中國的骰子 1 和 4 是紅點
const PIPS: Record<number, number[]> = {
  1: [4],
  2: [0, 8],
  3: [0, 4, 8],
  4: [0, 2, 6, 8],
  5: [0, 2, 4, 6, 8],
  6: [0, 2, 3, 5, 6, 8],
};

export function Die({ value, rolling = false }: { value: number; rolling?: boolean }) {
  const red = value === 1 || value === 4;
  return (
    <span className={`die${rolling ? " is-rolling" : ""}${value === 1 ? " die--one" : ""}`} role="img" aria-label={`${value} 點`}>
      {Array.from({ length: 9 }, (_, i) => (
        <span key={i} className={PIPS[value].includes(i) ? `die__pip${red ? " is-red" : ""}` : undefined} />
      ))}
    </span>
  );
}

/** 擲骰中：每 90ms 換一次點數，看起來在滾 */
export function RollingDice({ count = 3 }: { count?: number }) {
  const [faces, setFaces] = useState(() => Array.from({ length: count }, () => 1 + Math.floor(Math.random() * 6)));
  useEffect(() => {
    const id = window.setInterval(
      () => setFaces(Array.from({ length: count }, () => 1 + Math.floor(Math.random() * 6))),
      90,
    );
    return () => window.clearInterval(id);
  }, [count]);
  return (
    <span className="dice">
      {faces.map((v, i) => (
        <Die key={i} value={v} rolling />
      ))}
    </span>
  );
}
