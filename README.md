# Japanese Bot

A kana practice bot. It logs in to a kana-learning web site with Playwright and
answers the practice drills for you, at a speed level and accuracy you choose.

用 Playwright 登入假名練習網站，以你設定的等級與正確率自動完成練習題。

## 專案結構

```
main.py                     程式進入點（預設開視窗，--web 用瀏覽器控制台，--cli 用終端機）
kana_bot/
  app.py                    參數解析，決定開視窗、網頁控制台或 CLI
  cli.py                    終端機流程（依模式的選項逐一詢問）
  browser.py                網站操作（登入、開始練習、確認視窗）
  config.py                 網址、等級延遲等常數
  kana_map.py               假名對照表
  core/
    options.py              選項 / 統計欄位的宣告（slider、choice、toggle）
    events.py               事件（log、狀態、統計）傳給 GUI 或終端機
    session.py              Playwright 瀏覽器與登入
    controller.py           在背景執行緒跑 session，接 GUI 的指令
  modes/
    __init__.py             模式註冊表（新模式在這裡 import）
    base.py                 Mode 基底類別與 RunContext
    auto_practice.py        自動練習模式
  ui/
    tk_app.py               桌面視窗（tkinter，預設）
    tk_widgets.py           視窗用的自繪元件（卡片、按鈕、滑桿、進度環）
    server.py               網頁控制台（--web，http://127.0.0.1:8765，只聽本機）
    web/                    控制台介面 index.html / app.css / app.js
build_kana_bot.sh           mac 編譯成 app（輸出到 dist/Kana Bot.app）
build_kana_bot.bat          windows 編譯成執行檔（輸出到 dist\kana_bot.exe）
assets/                     app 圖示（icns / ico / png）
requirements.txt
```

## 安裝

先裝 python (https://www.python.org/downloads/) \
打開 terminal (or cmd) 輸入 python --version (mac 用 python3 --version)，如有顯示代表下載成功了\
在 terminal (or cmd) 輸入 pip --version (mac 用 pip3 --version)，如有顯示代表 pip 安裝成功了\
在 terminal (or cmd) 輸入 pip install -r requirements.txt (mac 用 pip3 install -r requirements.txt)，如果怕髒自己開venv\
在 terminal (or cmd) 輸入 playwright install

## 使用

在專案資料夾輸入 python main.py (mac 用 python3 main.py)，會打開 Kana Bot 視窗\
在視窗選模式、拉速度與正確率，按 Start\
在跳出的 Chromium 視窗登入 Google，選擇各項設定按開始練習他就自動開始了\
視窗會即時顯示答題數、正確率、剩餘時間與紀錄；隨時可以按 Stop，練完可以直接再按 Start 再練一次\
按右上角 Quit（或在 terminal 按 Ctrl+C）結束

註：視窗需要 tkinter。python.org 的 Python 有內建；Homebrew 的 Python 要另外 `brew install python-tk`。\
沒有 tkinter 時會自動改開瀏覽器控制台。

其他參數：
- `python main.py --web` 用瀏覽器控制台
- `python main.py --cli` 用舊的終端機問答方式
- `python main.py --web --port 9000` 換控制台的 port
- `python main.py --web --no-open` 不要自動開控制台

## 新增模式 (Adding a mode)

視窗、網頁控制台和 CLI 都是根據模式宣告的選項自動產生表單，新模式不用改介面：

1. 在 `kana_bot/modes/` 新增檔案，例如 `my_mode.py`：

```python
from kana_bot.core.options import SliderOption, ToggleOption, Stat
from kana_bot.modes import register_mode
from kana_bot.modes.base import Mode, RunContext


@register_mode
class MyMode(Mode):
    id = "my_mode"
    name = "My Mode"
    glyph = "ね"                       # 側欄上顯示的字
    tagline = "One-line summary"
    description = "Longer explanation shown on the main card."
    options = [
        SliderOption("rounds", "Rounds", default=3, min=1, max=10),
        ToggleOption("verbose", "Verbose log", default=False),
    ]
    stats = [Stat("done", "Done", accent=True)]
    steps = ["Work"]                   # 顯示在「Sign in」之後的步驟

    def run(self, ctx: RunContext):
        ctx.status("running", "Working…")
        rounds, done = ctx.options["rounds"], 0
        while done < rounds and ctx.sleep(1000):  # 按 Stop 或關掉瀏覽器會回傳 False
            done += 1
            ctx.stats({"done": done}, progress=done / rounds)
            ctx.log(f"Round {done} done")
        return {"done": done}          # 結束時顯示的摘要
```

2. 在 `kana_bot/modes/__init__.py` 最下面加上 `from kana_bot.modes import my_mode`

`ctx.page` 是已登入的 Playwright page，`kana_bot/browser.py` 有現成的網站操作可以用。\
要新的選項種類，在 `core/options.py` 加一個 Option 類別，並在 `ui/tk_app.py` 的 `_build_option` 和 `ui/web/app.js` 的 `OPTION_RENDERERS` 加對應的畫法。

## 編譯 (mac)

build_kana_bot.sh可以留給mac的朋友們自己編譯\
輸入這個\
chmod +x build_kana_bot.sh\
./build_kana_bot.sh\
腳本會自動找有 tkinter 的 Python（也可以用 PYTHON=/path/to/python3 ./build_kana_bot.sh 指定）\
會產生 dist/Kana Bot.app，雙擊就會開視窗（不會跳出 terminal），可以拖到「應用程式」資料夾

## 編譯 (windows)

build_kana_bot.bat 給 windows 的朋友們自己編譯（需要先裝好 python，安裝時記得勾 Add python to PATH）\
直接雙擊 build_kana_bot.bat，或在 cmd 進到專案資料夾輸入\
build_kana_bot.bat\
執行檔會在 dist\kana_bot.exe（不會跳出黑色命令視窗）

註：執行檔不包含瀏覽器，第一次編譯時會自動下載 Chromium 到 %LOCALAPPDATA%\ms-playwright，\
如果要把 exe 給沒編譯過的電腦用，那台電腦要先執行 pip install playwright 和 playwright install chromium
