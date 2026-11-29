# 前端（React + Vite + TypeScript）

```bash
npm install
npm run dev        # http://localhost:5173
npm run build      # 型別檢查加打包
```

後端要先在 8000 port 跑起來。要連別台機器的後端：

```bash
VITE_WS_URL=ws://192.168.1.10:8000/ws npm run dev
```

## 檔案

| 檔案 | 負責 |
|---|---|
| `src/useMahjong.ts` | WebSocket 連線與訊息狀態 |
| `src/types.ts` | 與後端協定對應的型別 |
| `src/tiles.ts` | 牌 id 轉名稱、座位與風位 |
| `src/App.tsx` | 牌桌版面、選牌與鍵盤操作 |
| `src/components/TileArt.tsx` | 筒子、條子的牌面圖案（SVG） |
| `src/components/Hand.tsx` | 自家手牌與牌尺 |
| `src/components/Seat.tsx` | 三家對手 |
| `src/components/Pond.tsx` | 牌河 |
| `src/components/SidePanel.tsx` | 側欄外框與對局紀錄 |
| `src/components/AdvicePanel.tsx` | 出牌建議：三檔提示、候選牌表格、上一手回饋 |
| `src/hint.ts` | 提示模式、動作文字、判斷玩家選得好不好 |
| `src/components/GameOver.tsx` | 結算畫面：台型、誰付多少、四家輸贏 |

## 指定牌局

網址加 `?seed=數字` 會發出同一副牌，例如 http://localhost:5173/?seed=2001 （莊家開局就能喊 MIGI）。

## 提示模式

右側「出牌建議」上方可以切換，選擇會記在瀏覽器裡：

- **關閉**：什麼都不顯示
- **提示**：手牌下方用綠點標出推薦的牌，右側列出每張牌打完的向聽數與進張；沒照推薦打時，下一輪會提醒差在哪
- **先猜**：輪到你時不顯示答案，做完決定後才公布推薦與理由

W4 的覆盤會用到 `useMahjong` 回傳的 `decisions`：每個決定當時的建議和你實際的選擇。

## 牌面預覽

`npm run dev` 之後開 http://localhost:5173/tiles.html ，可以一次看到所有牌在三種大小下的樣子。
改 `TileArt.tsx` 時用這頁檢查。
