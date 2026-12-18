# RSI Bottom Scanner

Every weekday at 4:15 PM IST this tool scans NSE stocks priced **₹20–₹2,000**, finds fresh **RSI double and triple bottoms** on the **daily, weekly and monthly** charts, and sends them to your **Telegram** with a chart. A web dashboard keeps the history.

Everything runs free on GitHub. Your computer doesn't need to be on.

---

## One-time setup (about 20 minutes, no coding)

### 1. Create a Telegram bot
1. In Telegram, open **@BotFather** and send `/newbot`.
2. Pick a name (e.g. *My RSI Scanner*) and a username ending in `bot`.
3. BotFather replies with a **token** like `7012345678:AAE...`. Keep it private.
4. Open your new bot and press **Start** (or send it "hi").
5. Open **@userinfobot** in Telegram. It replies with your **Id** (a number). That's your **chat ID**.

### 2. Put the code on GitHub
1. Create a free account at github.com.
2. Click **+ → New repository**, name it `rsi-bottom-scanner`, choose **Private**, and click **Create**.
3. On the new repo page, click **uploading an existing file**. Drag in **everything inside** this folder, including the hidden `.github` folder. On Mac, press `Cmd + Shift + .` in Finder to show hidden folders. Then click **Commit changes**.
4. Check that `.github/workflows/scan.yml` appears in the repo. If it doesn't, click **Add file → Create new file**, type `.github/workflows/scan.yml` as the name, paste in that file's contents, and commit. Do the same for `backtest.yml`.

### 3. Add your Telegram secrets
Go to repo **Settings → Secrets and variables → Actions → New repository secret** and add two secrets:

| Name | Value |
|---|---|
| `TELEGRAM_BOT_TOKEN` | the token from BotFather |
| `TELEGRAM_CHAT_ID` | your number from @userinfobot |

### 4. Allow the workflow to save files
**Settings → Actions → General → Workflow permissions → Read and write permissions → Save**.

### 5. Turn on the dashboard
**Settings → Pages → Source: Deploy from a branch → Branch: `main`, folder: `/docs` → Save**.
After a minute your dashboard is live at `https://<your-username>.github.io/rsi-bottom-scanner/`.
(Private repos need a paid GitHub plan for Pages. You can make the repo public, since it holds no secrets, or skip the dashboard and just use Telegram.)

### 6. Test it
Go to **Actions → Daily RSI scan → Run workflow**. A run takes about 10–20 minutes for all NSE stocks, and the Telegram message arrives at the end.
From then on it runs by itself every weekday.

---

## Daily use
- **🟡 Forming** means the second (or third) bottom is in and RSI is turning up. This is the early warning.
- **🟢 Confirmed** means RSI broke above the neckline. It comes later but is more reliable.
- **🔥** means the same stock is signalling on more than one timeframe.
- **Score:** higher is stronger. Points are added for a triple bottom, confirmation, bullish divergence, rising volume, a deeper bottom and multi-timeframe agreement.
- Each signal is sent once. Repeats are blocked for 30 days.

## Changing settings
Edit `config.yaml` on GitHub by clicking the file and then the ✏️ pencil icon. Every setting has a comment. Common changes:
- `universe.source: nifty500` scans only Nifty 500.
- `universe.source: watchlist` scans only the stocks in `watchlist.txt`.
- `filters.min_price` sets the penny-stock cut-off.
- `patterns.daily.bottom_zone` sets how low RSI must go.
- `alerts.min_score: 80` sends only the strongest signals.

## Back-testing (is the rule any good?)
**Actions → Back-test → Run workflow**, then choose which stocks to test. The report is saved in the `reports/` folder. It shows, for every kind of signal, how often the price was higher 5/10/20 days later (4/8/13 weeks, 3/6/12 months), the average return, and the typical dip before that. Use it to tune `config.yaml`.

## Running it on your own computer (optional)
```bash
pip install -r requirements.txt
python -m scanner.run --demo --dry-run        # sample data, no internet needed
python -m scanner.run --symbols SAIL,NHPC --dry-run
python backtest.py --symbols TATASTEEL,SAIL
python -m pytest                               # self-tests
```

## Files
| Path | What it is |
|---|---|
| `config.yaml` | All settings |
| `watchlist.txt` | Your own stock list |
| `scanner/` | The code (universe, data, RSI, patterns, charts, Telegram, dashboard) |
| `backtest.py` | Back-tester |
| `.github/workflows/` | The daily schedule and the back-test button |
| `data/` | Memory of alerts already sent (saved automatically) |
| `docs/` | The dashboard website (updated automatically) |
| `reports/` | Back-test results |

## Good to know
- Data comes from Yahoo Finance: free, end-of-day, and occasionally missing a stock for a day.
- Weekly and monthly scans include the current, unfinished candle, so a weekly "Forming" signal can disappear by Friday.
- GitHub's schedule can start a few minutes late.
- This is an alert tool, not investment advice.
