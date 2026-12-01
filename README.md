# 台灣麻將出牌推薦系統（W3＋W2 補完：台數、MIGI、打一將、牌墩）

## 安裝

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## W2 補完：台數與規則

| 檔案 | 內容 |
|---|---|
| `core/scoring.py` | 台數計算 |
| `core/env.py` | MIGI、一炮三響、八仙過海、七搶一、結算 |
| `core/match.py` | 打一將：莊家輪替、連莊、圈風、累計輸贏 |

**同時胡**：兩家胡同一張是截胡，離放槍者最近的下家胡；三家都胡是一炮三響，三家都算胡，放槍者各賠。

**MIGI**：全場打出的牌還不到 8 張、而且全場沒人吃碰槓（含暗槓），打出某張牌之後能聽牌，就可以喊。
喊完牌就鎖住，只能摸什麼打什麼，也不能吃碰槓；遇到胡的牌一定要胡。胡了加 8 台。
MIGI 不另算門清或門清自摸，自摸照算 1 台。只等第五張（手上已有四張）的牌不算聽牌。

**台數表**（不算天胡、地胡；台麻沒有河底撈魚）

| 台 | 台型 |
|---|---|
| 1 | 莊家、門清、自摸、獨聽、槓上開花、海底撈月、三元牌（每組）、門風、圈風、正花（每張） |
| 2N | 連 N 拉 N（莊家連莊 N 次） |
| 2 | 平胡、全求人、三暗刻、花槓 |
| 3 | 門清自摸（取代門清＋自摸） |
| 4 | 碰碰胡、混一色、小三元 |
| 5 | 四暗刻 |
| 8 | 清一色、大三元、小四喜、五暗刻、八仙過海、七搶一、MIGI |
| 16 | 大四喜、字一色 |

**門風與正花**：看在誰面前開門，那家是東，往下家依序南、西、北，跟莊家坐哪裡無關。
東 = 1 號花（春、梅）、南 = 2 號、西 = 3 號、北 = 4 號；自己門風的刻子算門風 1 台，自己號碼的花算正花。
座位名字旁的「東南西北」就是這局的門風。

**莊家台**（莊家 1 + 連 N 拉 N 2N）只算在跟莊家有關的那幾筆：莊家胡，三家都付；
別人胡，只有莊家付的那筆加。例如莊家連 2 放槍給 3 台的牌，要付 3 + 1 + 4 = 8 台。

**輸贏**：每筆支付 = 底 3 點 + 台數 × 1 點，四家加起來是 0；`env.step()` 回傳的 reward 就是這個數字。
要改底或每台的點數，改 `core/scoring.py` 的 `BASE_POINTS`、`TAI_POINTS`。

**打一將**：一條連線就是一將，東、南、西、北四圈，每圈四家各當一次莊。
- 莊家胡（一炮三響裡有莊家也算）或流局 → 連莊
- 其他情況 → 下莊，莊家換下家；轉回起莊的人就換下一圈
- 北風圈打完一將結束，結算畫面按「看一將結算」：名次、每家胡／放槍／自摸次數、每一局的輸贏
- 誰當莊、連幾：座位名字旁的「莊 連2」，以及牌墩中間的「上家莊・連 2」

**牌墩**：桌子中央畫四道牌墩（各 18 墩），牌河在牌墩裡面；牌墩大小跟著螢幕高度變。
每局開始先播擲骰動畫：骰子滾 1 秒多 → 顯示點數、從莊家數到誰、開門那道牌墩發亮 → 從門開始發牌（每人 4 張一輪，共 4 輪，莊家再補 1 張），發完才看得到手牌、開始打。
server 每局開始會等 `MAHJONG_DICE_DELAY` 秒（預設 4.8）bot 才動，讓動畫播完。
每局擲三顆骰子，點數從莊家開始逆時針數
（莊家 1、下家 2、對家 3、上家 4、莊家 5…）決定在誰面前開門，再從那道牌墩右端數過點數那麼多墩開門，
金色「門」標在開門的第一墩。順時針往下摸，補花、槓從開門處另一邊的牌尾補；
金框是下一張要摸的那墩，顏色變淡的是最後 16 張留牌。骰子只影響牌墩怎麼畫，同一個 seed 發的牌不變。

尚未實作：搶槓胡。

動作多了一個 `43 = MIGI`，總共 44 個（0–42 和以前一樣）。

## W3 新增

| 檔案 | 內容 |
|---|---|
| `core/shanten.py` | 16 張制向聽數、有效牌（用暴力法交叉驗證） |
| `analysis/advisor.py` | 打牌、吃碰槓、自摸的建議與一句話解釋 |
| `agents/rule_agent.py` | 照建議打牌的 bot，`noise` 是失誤率 |
| `sim/run.py` | 批次模擬，統計各家胡牌率與放槍率 |
| `web/src/components/AdvicePanel.tsx` | 右側出牌建議：三檔提示、候選牌表格、上一手回饋 |

推薦的規則：先比打完之後的向聽數，再比進張張數（扣掉自己看得到的牌），
一樣好的牌全部標出來。吃碰槓只有在能讓向聽數變少時才建議。
解釋裡的每個數字都直接來自計算結果。

```bash
python -m sim.run --games 200                       # 四家都不失誤
python -m sim.run --games 200 --noise 0 0 0.3 0.3   # 比較不同失誤率
```

## W4 方向 A：DRL agent（`rl/`）

| 檔案 | 用途 |
|---|---|
| `rl/obs.py` | 把 `observe()` 編成 687 維向量：手牌、副露、牌河、剩餘張數、牌效（向聽／進張）、出牌建議、場況 |
| `rl/gym_env.py` | Gymnasium 環境：agent 坐 0 號，三家規則型 bot；能胡自動胡；reward = 點數 / 10 + 向聽 shaping |
| `rl/pretrain.py` | 第一階段：模仿規則型 bot（behavior cloning），對應 Suphx 先監督學習再 RL |
| `rl/train.py` | 第二階段：MaskablePPO，非法動作遮掉；輸出模型和 `progress.csv` |
| `rl/evaluate.py` | 同一副牌讓 DRL 和規則型 bot 各打一次，比胡牌率、放槍率、平均點數 |
| `rl/agent.py` | `DRLAgent`：跟 bot 一樣的 `act(obs, mask)`，另外有 `probs()` 給解釋用 |

觀察向量裡放了出牌建議，agent 一開始就會照建議打，PPO 要學的是什麼時候不照建議打比較好（例如防守）。
從零開始的 PPO 幾千局都胡不了牌，所以一定要先做第一階段。

```bash
pip install -r requirements-rl.txt
python -m rl.pretrain --games 5000                        # 約 5～10 分鐘，跟規則型 bot 打得一模一樣
python -m rl.train --init runs/bc.zip --steps 1000000 --envs 8   # --envs 設成 CPU 核心數
python -m rl.evaluate --model runs/ppo/latest.zip --games 500
```

訓練中途可以 Ctrl+C，`runs/ppo/latest.zip` 每 5 萬步存一次，用 `--resume runs/ppo/latest.zip` 接著練。

逼 agent 學防守的實驗：對手不失誤、放槍多扣分、提高 entropy，存到另一個資料夾比較：

```bash
python -m rl.train --init runs/bc.zip --steps 1000000 --envs 8 \
    --noise 0 0 0 --deal-in-penalty 0.5 --ent 0.01 --out runs/ppo_def
python -m rl.evaluate --model runs/ppo_def/latest.zip --games 500 --noise 0 0 0 --diff 5
```

`--diff 5` 會印出 5 個 DRL 沒照牌效建議打的例子（手牌、建議、DRL 選的牌與機率、場況），之後做解釋用。

### 危險度模型（學防守）

模擬器裡看得到三家真實手牌，所以每次出牌都能算出「34 種牌各自打出去會不會被胡」，拿來做監督學習：

| 檔案 | 用途 |
|---|---|
| `rl/danger.py` | 收集資料並訓練危險度模型，輸出每種牌的放槍機率 |
| `agents/defense_agent.py` | 牌效建議 + 危險度：建議的牌太危險時換一張 |
| `rl/defense_check.py` | 同一批局面比較「打出去當下會不會放槍」，以及完美防守的上限 |

```bash
python -m rl.danger --games 20000                                   # 資料越多越好
python -m rl.defense_check --danger runs/danger.pt --games 300 --upper-bound 500
python -m rl.evaluate --agent defense --danger runs/danger.pt --games 2000 --noise 0 0 0
# 危險度也可以當 DRL 的輸入（pretrain / train / evaluate 都要給同一個 --danger）
python -m rl.pretrain --games 5000 --danger runs/danger.pt --data runs/bc_data_danger.npz --out runs/bc_danger.zip
python -m rl.train --init runs/bc_danger.zip --danger runs/danger.pt --steps 1000000 --envs 8 --noise 0 0 0 --out runs/ppo_danger
```

## 確認環境正常

```bash
pytest                                   # 84 個測試全過（沒裝 DRL 套件時 82 個，2 個跳過）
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

網址加 `?seed=數字` 會發出同一串牌（第 k 局用 seed + k），demo 時很好用。
例如 http://localhost:5173/?seed=2001 第一局是莊家開局就能喊 MIGI 的牌（2624、3065 也是）。

網址加 `?rounds=1` 一將只打東風圈（大約 4～8 局），demo 一將結算用；兩個可以一起用：`?seed=2001&rounds=1`。

## 只跑 server 並用終端機玩

```bash
uvicorn server.main:app --reload         # 終端機 1
python -m scripts.ws_client              # 終端機 2
```

`MAHJONG_BOT_DELAY=0` 可以關掉 bot 的出牌延遲，`MAHJONG_DICE_DELAY=0` 關掉開局等擲骰動畫；`MAHJONG_BOT_NOISE=0,0,0` 讓三家 bot 都不失誤（預設 0.1,0.2,0.3）。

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
   "live_remaining": 42,         "turn": 7,  "dealer": 0,  "streak": 0,  "current": 0,
   "wall_info": {"dice": [3, 5, 6], "open_seat": 1, "open_stack": 14,
                 "front_taken": 80, "back_taken": 5, "reserved": 16} },
 "legal": [0, 2, 12, 41],
 "your_turn": true,
 "advice": {"kind": "discard", "action": 27, "explain": "打東和打八條都是一向聽，但…",
            "options": [{"tile": 27, "shanten": 1, "ukeire": [[2, 3], [5, 4]], "ukeire_count": 18,
                         "best": true, "note": "推薦"}, ...],
            "best_tiles": [27], "shanten": 1},
 "events": [{"type": "discard", "seat": 3, "tile": 5},
            {"type": "draw", "seat": 0, "tile": 12}],
 "match": {"hand_no": 0, "dealer": 0, "round_wind": 27, "streak": 0, "totals": [0,0,0,0], "over": false}}

{"type": "game_over",
 "result": {"winners": [0], "reason": "tsumo", "dealer": 0, "streak": 0, "dealer_continues": true,
            "scores": [{"seat": 0, "tai": 4, "items": [["門清自摸", 3], ["獨聽", 1]],
                        "dealer_items": [["莊家", 1]], "total_tai": 5,
                        "payments": [{"from": 1, "tai": 5, "points": 8, "dealer_items": [["莊家", 1]]}, ...]}],
            "points": [24, -8, -8, -8], ...},
 "state": {..., "all_hands": [[...],[...],[...],[...]]},
 "match": {"hand_no": 1, "dealer": 0, "streak": 1, "totals": [24,-8,-8,-8], ...}}

{"type": "error", "message": "..."}
```

`hand` 是排序好的牌 id。`last_drawn` 不是 null 時，從 `hand` 拿掉一張放到最右邊。
`events` 是上一則訊息之後發生的所有事件；別家摸牌只給 seat，不給牌。
`turn` 是摸牌次數，四家各摸一次算一巡。
`advice` 只在輪到你時才有；別家打牌、輪到你決定吃碰時，`kind` 是 `response`，
內容是 `pass`（不吃不碰）和 `claims`（每種吃碰槓的結果）。

`phase` 有三種：
- `discard`：輪到 `current` 打牌。剛摸牌時 `legal` 可能含自摸（41）、暗槓（40）、加槓（39）。
- `response`：有人打牌，`pending` 是 `{tile, from}`，輪到你時 `legal` 是吃碰槓胡過其中幾個。
- `end`：本局結束。

## W2 採用的規則

- 優先權：胡 > 碰、槓 > 吃；兩家同時胡同一張，離放槍者最近的下家優先（截胡）
- 詢問順序也照優先權：先問能胡的，再問能碰槓的，最後才問能吃的；有人碰了，能吃的人不會被問
- 吃只能吃上家；碰或吃之後直接打牌，槓之後從牌尾補一張
- 暗槓、加槓只能在剛摸牌時宣告；同時有多個可槓時，剛摸的那張優先，否則選編號最小的
- 尚未實作：搶槓胡

**client → server**

```json
{"type": "action", "action": 12}
{"type": "new_game"}     // 打下一局（一將結束會自動開新的一將）
{"type": "new_match"}    // 重開一將
```

`game_over` 裡的 `match` 已經是下一局的莊家、圈風、連莊數，以及包含這局的累計輸贏；
另外附 `history`（這一將每一局的莊家、結果、台數、輸贏），`over` 為 true 時就是一將結算的資料。
連線網址可以加 `?seed=` 和 `?rounds=`（1～4，預設 4）。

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
| 43 | 喊 MIGI（之後再打一張讓自己聽牌的牌） |
