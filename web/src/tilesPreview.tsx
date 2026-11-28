// 開發用：http://localhost:5173/tiles.html 一次看所有牌在三種大小下的樣子
import { createRoot } from "react-dom/client";
import { Tile, type TileSize } from "./components/Tile";
import "./styles.css";

const rows = [
  Array.from({ length: 9 }, (_, i) => i),
  Array.from({ length: 9 }, (_, i) => 9 + i),
  Array.from({ length: 9 }, (_, i) => 18 + i),
  Array.from({ length: 15 }, (_, i) => 27 + i),
];
const sizes: TileSize[] = ["lg", "md", "sm"];

createRoot(document.getElementById("root")!).render(
  <div style={{ padding: 24, display: "flex", flexDirection: "column", gap: 28, background: "#1f5a46", minHeight: "100vh" }}>
    {sizes.map((size) => (
      <div key={size} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        {rows.map((r, i) => (
          <div key={i} style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
            {r.map((id) => (
              <Tile key={id} id={id} size={size} />
            ))}
          </div>
        ))}
      </div>
    ))}
  </div>,
);
