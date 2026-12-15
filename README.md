# MDCA-Alert — Modified Dollar-Cost Averaging Calculator & ETF Dip Alerts

**Live Interactive Calculator & Free Email Alerts:** [https://maxschwarzer8.github.io/MDCA-Alert/](https://maxschwarzer8.github.io/MDCA-Alert/)

MDCA-Alert is an automated **Modified Dollar-Cost Averaging ("Dip & Fill")** sizing engine and email alert service for ASX and global ETFs (`GHHF.AX`, `DHHF.AX`, `BGBL.AX`, `VAS.AX`, `VGS.AX`, `IVV.AX`, `NDQ.AX`, `SPY`).

Instead of buying a fixed parcel every cycle regardless of pullbacks—or using Value Averaging (which can signal sales on green weeks and trigger Capital Gains Tax)—MDCA keeps a **buy-only floor at `1.0x`** and scales order size up during trailing pullbacks, moderated by a **200-day Simple Moving Average (SMA) regime filter**.

---

## Sizing Formula

```text
multiplier = clamp(1.0 - A * r_21d, 1.0, 6.0)
order_aud  = min(cap_aud, round(base_aud * multiplier, 2))
```

* **Above 200-day SMA (`Close >= 200-SMA`):** `A = 40.0` (captures sharp pullbacks in uptrends)
* **Below 200-day SMA (`Close < 200-SMA`):** `A = 15.0` (paces cash deployment in prolonged downtrends)
* **Buy-only (`1.0x` floor):** Never recommends selling units during rallies

---

## Equal-Capital Rolling 5-Year Backtest Summary (`backtest.py`)

Evaluated across rolling 5-year windows on an **equal-capital basis** against flat DCA so order-sizing differences are compared fairly over the same total capital deployed:

| Metric (Rolling 5-Year Windows) | `SMA200_Filtered_DF` (`A=40` / `A=15`) |
|---|---|
| **Win rate vs. equal-capital flat DCA** | **86.6%** |
| **Median 5-year excess return** | **+1.15%** |
| **Worst-case 5-year excess return** | **-0.91%** |
| **Windows with lower average cost basis** | **90.7%** |
| **Average weekly order ($50 base / $300 cap)** | **$68.87** |
| **Peak 12-week cash burn** | **$1,710** |

---

## How It Works

* **Frontend (`index.html`, `dashboard.html`):** Hosted on GitHub Pages with an interactive sizing simulator, live multi-ETF signals (`market_status.json`), and a subscriber dashboard backed by Supabase Auth + Row-Level Security (RLS).
* **Scheduled Sizing Engine (`calculator.py`):** Pulls daily closes from Yahoo Finance, calculates 21-day returns and 200-day SMAs, generates embedded `matplotlib` price charts, updates `market_status.json`, and sends HTML/plain-text alerts via SMTP.
* **Pro Workflows (`intraweek_dip.py`, `monthly_digest.py`):** Supports intra-week big-dip checks (`>= 2.5x`), multi-ETF target-weight splits, war-chest reserve tracking, and monthly cost-basis digests with Sharesight CSV export.

---

## Pages

* **Live Calculator & Alerts:** https://maxschwarzer8.github.io/MDCA-Alert/
* **Research & Guide:** https://maxschwarzer8.github.io/MDCA-Alert/what-is-modified-dca.html
* **GHHF.AX Strategy:** https://maxschwarzer8.github.io/MDCA-Alert/ghhf-dca-strategy.html
* **DHHF.AX Calculator:** https://maxschwarzer8.github.io/MDCA-Alert/dhhf-dca-calculator.html

*Disclaimer: Automated quantitative sizing output for informational and educational purposes only—not personal financial advice.*
