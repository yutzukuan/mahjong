# 台灣麻將出牌推薦系統（W2：吃碰槓胡）

## 安裝

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## 確認環境正常

```bash
pytest                                   # 24 個測試全過
python -m sim.run_random --games 1000    # 批次跑一千局
python -m sim.run_random --games 1 --verbose   # 印出一局牌譜
```

## 跑整個系統（三個終端機）

```bash
# 終端機 1：後端
source .venv/bin/activate
uvicorn server.main:app --reload

# 終端機 2：前端（第一次要先 npm install）
cd web
npm install
npm run dev
```

瀏覽器開 http://localhost:5173 。點一張牌選取，再點一次或按 Enter 打出；左右鍵也能選牌。

## 只跑 server 並用終端機玩

```bash
uvicorn server.main:app --reload         # 終端機 1
python -m scripts.ws_client              # 終端機 2
```

`MAHJONG_BOT_DELAY=0` 可以關掉 bot 的出牌延遲。

## 給前端的協定

連線 `ws://localhost:8000/ws`，玩家固定是 0 號位。
座位：`+1` 下家（右）、`+2` 對家、`+3` 上家（左）。

**server → client**

```json
{"type": "state",
 "state": {
   "hand": [0,0,3,...],          "last_drawn": 12,
   "hand_sizes": [17,16,16,16],  "discards": [[...],[...],[...],[...]],
   "flowers": [[...],...],       "melds": [[],[],[],[]],
   "live_remaining": 42,         "turn": 7,  "dealer": 0,  "current": 0 },
 "legal": [0, 2, 12, 41],
 "your_turn": true,
 "events": [{"type": "discard", "seat": 3, "tile": 5},
            {"type": "draw", "seat": 0, "tile": 12}]}

{"type": "game_over", "result": {"winner": 0, "reason": "tsumo", ...},
 "state": {..., "all_hands": [[...],[...],[...],[...]]}}

{"type": "error", "message": "..."}
```

`hand` 是排序好的牌 id。`last_drawn` 不是 null 時，從 `hand` 拿掉一張放到最右邊。
`events` 是上一則訊息之後發生的所有事件；別家摸牌只給 seat，不給牌。
`turn` 是摸牌次數，四家各摸一次算一巡。

`phase` 有三種：
- `discard`：輪到 `current` 打牌。剛摸牌時 `legal` 可能含自摸（41）、暗槓（40）、加槓（39）。
- `response`：有人打牌，`pending` 是 `{tile, from}`，輪到你時 `legal` 是吃碰槓胡過其中幾個。
- `end`：本局結束。

## W2 採用的規則

- 優先權：胡 > 碰、槓 > 吃；兩家同時胡同一張，離放槍者最近的下家優先（截胡）
- 吃只能吃上家；碰或吃之後直接打牌，槓之後從牌尾補一張
- 暗槓、加槓只能在剛摸牌時宣告；同時有多個可槓時，剛摸的那張優先，否則選編號最小的
- 尚未實作：搶槓胡、八仙過海、七搶一、台數

**client → server**

```json
{"type": "action", "action": 12}
{"type": "new_game"}
```

牌 id 對應名稱：`GET http://localhost:8000/api/tiles`

| id | 牌 |
|---|---|
| 0–8 | 一萬～九萬 |
| 9–17 | 一筒～九筒 |
| 18–26 | 一條～九條 |
| 27–33 | 東南西北中發白 |
| 34–41 | 春夏秋冬梅蘭竹菊 |

| action | 意義 |
|---|---|
| 0–33 | 打出該牌 |
| 34–36 | 吃（被吃的牌在順子的低、中、高位） |
| 37 | 碰 |
| 38–40 | 明槓、加槓、暗槓 |
| 41 | 胡（自摸或放槍） |
| 42 | 過 |
