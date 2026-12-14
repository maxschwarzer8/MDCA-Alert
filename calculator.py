import datetime as dt
from email.message import EmailMessage
from email.utils import make_msgid
from io import BytesIO
import os
import smtplib
import sys
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot
import matplotlib.ticker
import requests
from supabase import create_client

load_dotenv()

PAGES_URL = "https://maxschwarzer8.github.io/MDCA-Alert/"


def resolve_and_heal_ticker(supabase, sub: dict) -> str:
    raw = (sub.get("ticker") or "GHHF.AX").strip().upper()
    if not raw:
        raw = "GHHF.AX"

    if "." in raw:
        return raw

    resolved = f"{raw}.AX"
    for query in (f"{raw}.AX", f"{raw} ASX", raw):
        try:
            resp = requests.get(
                "https://query1.finance.yahoo.com/v1/finance/search",
                params={"q": query, "quotesCount": 5, "newsCount": 0},
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=8,
            )
            if not resp.ok:
                continue
            quotes = [
                q.get("symbol")
                for q in resp.json().get("quotes", [])
                if q.get("symbol") and q.get("quoteType") in {"ETF", "EQUITY"}
            ]
            if quotes:
                ax = next((s for s in quotes if s.endswith(".AX")), None)
                resolved = ax if (query == raw and ax) else quotes[0]
                break
        except Exception:
            continue

    if resolved != raw and sub.get("id"):
        try:
            supabase.table("subscribers").update({"ticker": resolved}).eq("id", sub["id"]).execute()
        except Exception:
            pass

    return resolved


def fetch_closes(ticker: str):
    clean_ticker = ticker.strip().upper()
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{clean_ticker}?range=1y&interval=1d"
    resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
    resp.raise_for_status()
    data = resp.json()
    result = data["chart"]["result"][0]
    timestamps = result["timestamp"]
    closes = result["indicators"]["quote"][0]["close"]
    clean_data = []
    tz = ZoneInfo("Australia/Brisbane")
    for ts, close in zip(timestamps, closes):
        if close is None:
            continue
        date_string = dt.datetime.fromtimestamp(ts, tz=tz).strftime("%Y-%m-%d")
        clean_data.append((date_string, float(close)))
    return clean_data


def calculate_df_order(latest_close, prev_21d_close, sma_200, base_aud=60.0, cap_aud=300.0):
    return_21d = (latest_close - prev_21d_close) / prev_21d_close
    sensitivity = 40.0 if latest_close >= sma_200 else 15.0

    raw_multi = 1.0 - (sensitivity * return_21d)
    multi = min(6.0, max(1.0, raw_multi))
    buy_aud = min(cap_aud, round(base_aud * multi, 2))

    return {
        "return_21d": round(return_21d, 4),
        "multiplier": multi,
        "buy_aud": buy_aud,
        "sensitivity": sensitivity,
        "sma_200": round(sma_200, 2),
    }


def create_email_chart(price_history, ticker="GHHF.AX"):
    recent_prices = price_history[-21:]
    dates = [row[0] for row in recent_prices]
    closes = [row[1] for row in recent_prices]
    currency_code = "AUD" if ticker.endswith(".AX") else "USD"

    fig, ax = matplotlib.pyplot.subplots(figsize=(6.4, 2.6), dpi=150)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    is_up = closes[-1] >= closes[0]
    line_color = "#16a34a" if is_up else "#dc2626"
    fill_color = "#bbf7d0" if is_up else "#fecaca"
    x_vals = list(range(len(closes)))

    ax.plot(x_vals, closes, color=line_color, linewidth=2.0, marker="o", markersize=3.5)
    ax.fill_between(x_vals, closes, min(closes) * 0.995, color=fill_color, alpha=0.25)

    low_pad = (max(closes) - min(closes)) * 0.15 or 0.1
    ax.set_ylim(min(closes) - low_pad, max(closes) + low_pad)

    mid_idx = len(closes) // 2
    ax.set_xticks([0, mid_idx, len(closes) - 1])
    ax.set_xticklabels([dates[0], dates[mid_idx], dates[-1]], fontsize=8.5, color="#555555")
    ax.tick_params(axis="y", labelsize=8.5, colors="#555555")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FormatStrFormatter("$%.2f"))

    ax.grid(axis="y", linestyle="--", linewidth=0.6, alpha=0.4, color="#9ca3af")
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#d1d5db")
    ax.spines["bottom"].set_color("#d1d5db")

    ax.set_title(
        f"{ticker} — 21-Day Close ({currency_code})",
        loc="left",
        fontsize=10.5,
        fontweight="bold",
        color="#111827",
        pad=10,
    )
    ax.set_ylabel(f"Price ({currency_code})", fontsize=8.5, color="#555555")

    buffer = BytesIO()
    fig.savefig(buffer, format="png", bbox_inches="tight")
    matplotlib.pyplot.close(fig)
    buffer.seek(0)
    return buffer.getvalue()


def main():
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    if not supabase_url or not supabase_key:
        sys.exit("Missing SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY")

    supabase = create_client(supabase_url, supabase_key)
    response = supabase.table("subscribers").select("*").eq("active", True).execute()
    subscribers = response.data or []
    print(f"Active subscribers fetched: {len(subscribers)}")

    today = dt.datetime.now(ZoneInfo("Australia/Brisbane")).date()
    week_num = today.isocalendar().week
    due_subscribers = []
    for sub in subscribers:
        frequency = (sub.get("frequency") or "weekly").strip().lower()
        if frequency == "weekly":
            due_subscribers.append(sub)
        elif frequency == "fortnightly" and week_num % 2 == 0:
            due_subscribers.append(sub)
        elif frequency == "monthly" and today.day <= 7:
            due_subscribers.append(sub)

    if not due_subscribers:
        print("No subscribers due today.")
        sys.exit(0)

    gmail_user = os.environ.get("GMAIL_USER")
    gmail_password = os.environ.get("GMAIL_PASSWORD")
    if not gmail_user or not gmail_password:
        sys.exit("Missing GMAIL_USER or GMAIL_PASSWORD")

    market_cache = {}
    for sub in due_subscribers:
        ticker = resolve_and_heal_ticker(supabase, sub)
        sub["resolved_ticker"] = ticker
        if ticker in market_cache:
            continue
        try:
            price_history = fetch_closes(ticker)
            if len(price_history) < 200:
                print(f"Not enough data collected for {ticker}")
                continue
            latest_close = price_history[-1][1]
            past_close = price_history[-22][1]
            sma_200 = sum(row[1] for row in price_history[-200:]) / 200.0
            percentage_return = ((latest_close - past_close) / past_close) * 100
            price_graph = create_email_chart(price_history, ticker)
            market_cache[ticker] = {
                "price_history": price_history,
                "latest_close": latest_close,
                "sma_200": sma_200,
                "percentage_return": percentage_return,
                "price_graph": price_graph,
            }
        except Exception as e:
            print(f"Error fetching {ticker}: {e}")

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(gmail_user, gmail_password)
        for sub in due_subscribers:
            ticker = sub.get("resolved_ticker") or (sub.get("ticker") or "GHHF.AX").strip().upper()
            cached = market_cache.get(ticker)
            if not cached:
                continue

            price_history = cached["price_history"]
            latest_close = cached["latest_close"]
            sma_200 = cached["sma_200"]
            percentage_return = cached["percentage_return"]
            price_graph = cached["price_graph"]

            base_aud = float(sub.get("base_aud") or 60.0)
            cap_aud = float(sub.get("cap_aud") or 300.0)
            order_info = calculate_df_order(
                latest_close,
                price_history[-22][1],
                sma_200,
                base_aud,
                cap_aud,
            )

            currency_code = "AUD" if ticker.endswith(".AX") else "USD"
            print(
                "Buy", order_info["buy_aud"], currency_code,
                "Multiplier:", round(order_info["multiplier"], 2),
                "Sensitivity:", order_info["sensitivity"],
                "SMA200:", order_info["sma_200"],
                "Previous 21 Days Return:", round(percentage_return, 2),
            )

            token = sub.get("unsubscribe_token") or ""
            unsub_url = f"{PAGES_URL}?unsubscribe={token}"

            email_msg = EmailMessage()
            email_msg["From"] = gmail_user
            email_msg["To"] = sub["email"]
            email_msg["Subject"] = f"{ticker}: ${order_info['buy_aud']} {currency_code}"
            email_msg.set_content(
                f"Buy: ${order_info['buy_aud']} {currency_code}\n"
                f"Multiplier: X{round(order_info['multiplier'], 2)}\n"
                f"21D Return: {round(percentage_return, 2)}%\n"
                f"Sensitivity: {order_info['sensitivity']} (200-SMA: ${order_info['sma_200']})\n"
                f"Latest Close: ${round(latest_close, 2)} as of {price_history[-1][0]}\n\n"
                f"Unsubscribe: {unsub_url}"
            )

            image_id = make_msgid()
            clean_cid = image_id.strip("<>")

            html_body = f"""
            <div style="font-family: Arial, sans-serif; max-width: 600px; color: #111;">
                <div style="font-size: 36px; font-weight: bold; margin-bottom: 8px;">
                    Buy: ${order_info['buy_aud']} {currency_code}
                </div>
                <div style="font-size: 15px; color: #444; margin-bottom: 16px;">
                    Multiplier: X{round(order_info['multiplier'], 2)} &bull;
                    21D Return: {round(percentage_return, 2)}% &bull;
                    A={order_info['sensitivity']} (200-SMA: ${order_info['sma_200']}) &bull;
                    Latest Close: ${round(latest_close, 2)} ({price_history[-1][0]})
                </div>
                <img src="cid:{clean_cid}" alt="{ticker} 21-day price chart" style="max-width: 100%; height: auto; display: block;" />
                <div style="margin-top: 16px; font-size: 12px; color: #666;">
                    <a href="{unsub_url}" style="color: #666;">Unsubscribe from alerts</a>
                </div>
            </div>
            """

            email_msg.add_alternative(html_body, subtype="html")
            email_msg.get_payload()[-1].add_related(
                price_graph,
                maintype="image",
                subtype="png",
                cid=image_id,
            )

            server.send_message(email_msg)
            print(f"Email has been sent to {sub['email']}!")

if __name__ == "__main__":
    main()
