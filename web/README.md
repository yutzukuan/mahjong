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
| `src/components/Hand.tsx` | 自家手牌與牌尺 |
| `src/components/Seat.tsx` | 三家對手 |
| `src/components/Pond.tsx` | 牌河 |
| `src/components/SidePanel.tsx` | 出牌建議（W3 填內容）與對局紀錄 |
| `src/components/GameOver.tsx` | 結算畫面 |

## W3 要接的地方

`SidePanel` 的出牌建議區塊目前只顯示選了哪張牌。後端加上推薦之後，`state` 會多一個
`recommend` 欄位，在這裡把向聽數、進張和解釋畫出來；手牌下方的顏色點則加在 `Hand.tsx`。
