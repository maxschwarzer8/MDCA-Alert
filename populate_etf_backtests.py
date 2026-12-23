import json
from pathlib import Path
import numpy as np
import yfinance as yf

DATA_FILE = Path("etf_pages_data.json")
BASE_ORDER = 100.0
CAP_ORDER = 500.0
STEP_DAYS = 5          # Weekly purchase cadence (every 5 trading days)
LOOKBACK_DAYS = 21     # 21-trading-day trailing return
SMA_DAYS = 200         # 200-trading-day moving average regime filter
WINDOW_STEP = 21       # Slide rolling evaluation windows monthly (every 21 trading days)


def compute_signals(closes: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Precompute 21-day returns and 200-day SMAs across the full price array."""
    n = len(closes)
    r_21d = np.full(n, np.nan)
    sma_200 = np.full(n, np.nan)

    r_21d[LOOKBACK_DAYS:] = (closes[LOOKBACK_DAYS:] - closes[:-LOOKBACK_DAYS]) / closes[:-LOOKBACK_DAYS]

    csum = np.cumsum(np.insert(closes, 0, 0.0))
    sma_200[SMA_DAYS - 1 :] = (csum[SMA_DAYS:] - csum[:-SMA_DAYS]) / SMA_DAYS

    return r_21d, sma_200


def evaluate_rolling_windows(closes: np.ndarray, trading_days_per_year: int = 252) -> dict:
    """Compare SMA200-filtered Modified DCA vs equal-capital flat DCA across rolling windows."""
    r_21d, sma_200 = compute_signals(closes)
    valid_start = SMA_DAYS - 1
    available_days = len(closes) - valid_start

    chosen_years = None
    for yrs in (5, 3, 2, 1):
        if available_days >= yrs * trading_days_per_year + 20:
            chosen_years = yrs
            break

    if chosen_years is None:
        raise ValueError(f"Insufficient history ({len(closes)} trading days) for rolling backtest.")

    window_len = chosen_years * trading_days_per_year
    excess_returns = []

    for start in range(valid_start, len(closes) - window_len, WINDOW_STEP):
        end = start + window_len
        buy_indices = np.arange(start, end, STEP_DAYS)

        prices = closes[buy_indices]
        rets = r_21d[buy_indices]
        smas = sma_200[buy_indices]

        if np.isnan(prices).any() or np.isnan(rets).any() or np.isnan(smas).any():
            continue

        sens_a = np.where(prices >= smas, 40.0, 15.0)
        mults = np.clip(1.0 - sens_a * rets, 1.0, 6.0)
        mdca_orders = np.minimum(CAP_ORDER, np.round(BASE_ORDER * mults, 2))

        total_capital = float(np.sum(mdca_orders))
        if total_capital <= 0:
            continue

        flat_order = total_capital / len(buy_indices)
        final_price = float(closes[end - 1])

        mdca_units = float(np.sum(mdca_orders / prices))
        flat_units = float(np.sum(flat_order / prices))

        mdca_return_pct = ((mdca_units * final_price - total_capital) / total_capital) * 100.0
        flat_return_pct = ((flat_units * final_price - total_capital) / total_capital) * 100.0
        excess_returns.append(mdca_return_pct - flat_return_pct)

    if not excess_returns:
        raise ValueError("No valid rolling windows produced after filtering NaNs.")

    arr = np.array(excess_returns, dtype=float)
    win_rate = float(np.mean(arr > 0.0) * 100.0)
    median_excess = float(np.median(arr))
    worst_window = float(np.min(arr))

    return {
        "window": f"{chosen_years}-Year Rolling Windows ({len(arr)} windows)",
        "win_rate": f"{win_rate:.1f}%",
        "median_excess": f"{median_excess:+.2f}%",
        "worst_window": f"{worst_window:+.2f}%",
        "preset": "A = 40 (Above 200-SMA) / A = 15 (Below 200-SMA), 21d Lookback",
    }


def main() -> None:
    etfs = json.loads(DATA_FILE.read_text(encoding="utf-8"))

    for etf in etfs:
        ticker = etf["ticker"]
        print(f"Fetching {ticker} history...")
        hist = yf.Ticker(ticker).history(period="max", auto_adjust=True)
        if hist is None or hist.empty or "Close" not in hist:
            print(f"  SKIP {ticker}: no history returned.")
            continue

        hist = hist[~hist.index.duplicated(keep="last")].sort_index()
        closes = hist["Close"].ffill().dropna().to_numpy(dtype=float)

        if ticker == "GHHF.AX" and len(closes) < 252 * 3:
            print("  Keeping existing reconstructed 5-year benchmark for GHHF.AX.")
            continue

        try:
            stats = evaluate_rolling_windows(closes)
        except ValueError as exc:
            print(f"  SKIP {ticker}: {exc}")
            continue

        etf["backtest"] = stats
        print(
            f"  {ticker}: {stats['window']} | Win={stats['win_rate']} | "
            f"Median={stats['median_excess']} | Worst={stats['worst_window']}"
        )

    DATA_FILE.write_text(json.dumps(etfs, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nUpdated {DATA_FILE} with empirical backtest numbers (custom sections preserved).")


if __name__ == "__main__":
    main()
