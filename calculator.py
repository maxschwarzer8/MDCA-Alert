from collections import defaultdict
import datetime as dt
from email.message import EmailMessage
from email.utils import make_msgid
from io import BytesIO
import json
import os
import smtplib
import sys
import time
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot
import matplotlib.ticker
import requests
from supabase import create_client

load_dotenv()

PAGES_URL = "https://modifieddca.com/"
DASHBOARD_URL = f"{PAGES_URL}dashboard.html"

BENCHMARK_TICKERS = [
    ("GHHF.AX", "Betashares Geared All Growth"),
    ("DHHF.AX", "Betashares Diversified All Growth"),
    ("BGBL.AX", "Betashares Global Shares"),
    ("VAS.AX", "Vanguard Australian Shares"),
    ("VGS.AX", "Vanguard MSCI Index International"),
    ("IVV.AX", "iShares S&P 500 ETF"),
    ("NDQ.AX", "Betashares Nasdaq 100"),
    ("SPY", "SPDR S&P 500 ETF Trust"),
]

TICKER_ALIASES = {
    "JEPQ.AX": "JPEQ.AX",
    "SCHD.AX": "SCHD",
}


def resolve_ticker_symbol(raw_ticker: str) -> str:
    raw = (raw_ticker or "GHHF.AX").strip().upper()
    if not raw:
        return "GHHF.AX"
    if raw in TICKER_ALIASES:
        return TICKER_ALIASES[raw]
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

    return TICKER_ALIASES.get(resolved, resolved)


def resolve_and_heal_ticker(supabase, sub: dict) -> str:
    raw = (sub.get("ticker") or "GHHF.AX").strip().upper() or "GHHF.AX"
    resolved = resolve_ticker_symbol(raw)

    if resolved != raw and sub.get("id"):
        try:
            supabase.table("subscribers").update({"ticker": resolved}).eq("id", sub["id"]).execute()
        except Exception:
            pass

    return resolved


def fetch_closes(ticker: str):
    clean_ticker = TICKER_ALIASES.get(ticker.strip().upper(), ticker.strip().upper())
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{clean_ticker}?range=1y&interval=1d"
    resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
    resp.raise_for_status()
    data = resp.json()
    result = data["chart"]["result"][0]
    meta = result.get("meta", {})
    timestamps = result["timestamp"]
    closes = result["indicators"]["quote"][0]["close"]
    clean_data = []
    tz = ZoneInfo("Australia/Brisbane")
    for ts, close in zip(timestamps, closes):
        if close is None:
            continue
        date_string = dt.datetime.fromtimestamp(ts, tz=tz).strftime("%Y-%m-%d")
        clean_data.append((date_string, float(close)))

    live_price = meta.get("regularMarketPrice")
    if clean_data and live_price is not None:
        today_str = dt.datetime.now(tz).strftime("%Y-%m-%d")
        if clean_data[-1][0] == today_str:
            clean_data[-1] = (today_str, float(live_price))

    return clean_data


def calculate_df_order(
    latest_close: float,
    past_close: float,
    sma_200: float,
    base_aud: float = 60.0,
    cap_aud: float = 300.0,
    custom_sensitivity: float = 40.0,
    use_sma_filter: bool = True,
):
    period_return = (latest_close - past_close) / past_close
    if use_sma_filter:
        sensitivity = float(custom_sensitivity) if latest_close >= sma_200 else 15.0
    else:
        sensitivity = float(custom_sensitivity)

    raw_multi = 1.0 - (sensitivity * period_return)
    multi = min(6.0, max(1.0, raw_multi))
    buy_aud = min(cap_aud, round(base_aud * multi, 2))

    return {
        "period_return": round(period_return, 4),
        "multiplier": multi,
        "buy_aud": buy_aud,
        "sensitivity": sensitivity,
        "sma_200": round(sma_200, 2),
    }


def export_market_status(market_cache: dict, output_path: str = "market_status.json"):
    tz = ZoneInfo("Australia/Brisbane")
    now_str = dt.datetime.now(tz).strftime("%Y-%m-%d %H:%M AEST")
    items = []

    for ticker, name in BENCHMARK_TICKERS:
        cached = market_cache.get(ticker)
        if not cached:
            try:
                hist = fetch_closes(ticker)
                if len(hist) < 200:
                    continue
                cached = {
                    "price_history": hist,
                    "latest_close": hist[-1][1],
                    "sma_200": sum(r[1] for r in hist[-200:]) / 200.0,
                }
            except Exception as e:
                print(f"Benchmark fetch failed for {ticker}: {e}")
                continue

        hist = cached["price_history"]
        latest_close = cached["latest_close"]
        past_close = hist[-22][1] if len(hist) > 21 else hist[0][1]
        sma_200 = cached["sma_200"]
        info = calculate_df_order(latest_close, past_close, sma_200)

        items.append({
            "ticker": ticker,
            "name": name,
            "as_of": hist[-1][0],
            "close": round(latest_close, 2),
            "sma_200": round(sma_200, 2),
            "above_sma": latest_close >= sma_200,
            "return_21d_pct": round(info["period_return"] * 100, 2),
            "multiplier": round(info["multiplier"], 2),
            "sensitivity": int(info["sensitivity"]),
            "currency": "AUD" if ticker.endswith(".AX") else "USD",
        })

    payload = {"updated_at": now_str, "tickers": items}
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    print(f"Exported {len(items)} benchmark signals to {output_path}")


def log_alert_event(
    supabase,
    sub: dict,
    ticker: str,
    suggested_aud: float,
    multiplier: float,
    close_price: float,
    alert_type: str = "scheduled",
):
    try:
        currency = "AUD" if ticker.endswith(".AX") else "USD"
        supabase.table("alert_logs").insert({
            "subscriber_id": sub.get("id"),
            "email": sub["email"],
            "ticker": ticker,
            "alert_type": alert_type,
            "suggested_aud": round(float(suggested_aud), 2),
            "multiplier": round(float(multiplier), 3),
            "close_price": round(float(close_price), 4),
            "currency": currency,
        }).execute()
    except Exception as e:
        print(f"Log insert skipped for {sub.get('email')} ({ticker}): {e}")


def deduct_cash_reserve(supabase, sub: dict, spent_aud: float):
    reserve = sub.get("cash_reserve_aud")
    if reserve is None:
        return None
    new_reserve = max(0.0, round(float(reserve) - float(spent_aud), 2))
    try:
        supabase.table("subscribers").update({"cash_reserve_aud": new_reserve}).eq("id", sub["id"]).execute()
    except Exception:
        pass
    return new_reserve


def create_email_chart(price_history, ticker="GHHF.AX", lookback_days=21):
    window = max(5, min(60, int(lookback_days)))
    recent_prices = price_history[-window:]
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
        f"{ticker} — {window}-Day Close ({currency_code})",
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


def connect_smtp(gmail_user: str, gmail_password: str):
    server = smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20)
    server.login(gmail_user, gmail_password)
    return server


def send_email_with_retry(server, email_msg: EmailMessage, gmail_user: str, gmail_password: str):
    try:
        server.send_message(email_msg)
        return server, True
    except (smtplib.SMTPServerDisconnected, smtplib.SMTPException, OSError) as err:
        print(f"SMTP hiccup for {email_msg['To']} ({err}), reconnecting...")
        try:
            server.quit()
        except Exception:
            pass
        try:
            server = connect_smtp(gmail_user, gmail_password)
            server.send_message(email_msg)
            return server, True
        except Exception as retry_err:
            print(f"FAILED to send to {email_msg['To']} after retry: {retry_err}")
            return server, False


def build_free_digest_email(
    email: str,
    frequency_label: str,
    legs: list[dict],
    market_cache: dict,
    gmail_user: str,
    sender_domain: str,
    unsub_url: str,
) -> EmailMessage:
    rows_html = ""
    plain_lines = []
    total_buy = 0.0

    for leg in legs:
        currency_code = leg["currency_code"]
        buy_aud = leg["buy_aud"]
        total_buy += buy_aud
        sma_tag = "Above 200-SMA" if leg["above_sma"] else "Below 200-SMA"
        plain_lines.append(
            f"- {leg['ticker']}: ${buy_aud:,.2f} {currency_code} "
            f"({leg['multiplier']:.2f}x, 21d: {leg['period_return']:+.2f}%, {sma_tag})"
        )
        rows_html += f"""
        <tr>
            <td style="padding: 10px 0; border-bottom: 1px solid #f1f5f9;">
                <div style="font-weight: 700; color: #0f172a;">{leg['ticker']}</div>
                <div style="font-size: 12px; color: #64748b;">
                    21d: {leg['period_return']:+.2f}% &bull; {sma_tag} (A={leg['sensitivity']:.0f})
                    &bull; Base ${leg['base_aud']:,.0f} / Cap ${leg['cap_aud']:,.0f}
                </div>
            </td>
            <td style="padding: 10px 0; text-align: center; font-weight: 600; color: #334155; border-bottom: 1px solid #f1f5f9;">
                {leg['multiplier']:.2f}x
            </td>
            <td style="padding: 10px 0; text-align: right; font-weight: 700; color: #0f172a; border-bottom: 1px solid #f1f5f9;">
                ${buy_aud:,.2f} {currency_code}
            </td>
        </tr>
        """

    primary_ticker = legs[0]["ticker"]
    chart_bytes = market_cache[primary_ticker]["price_graph"]
    image_id = make_msgid(domain=sender_domain)
    clean_cid = image_id.strip("<>")

    email_msg = EmailMessage()
    email_msg["From"] = gmail_user
    email_msg["To"] = email
    email_msg["Subject"] = f"MDCA {frequency_label} Digest: {len(legs)} ETFs (${total_buy:,.2f} total)"
    email_msg["List-Unsubscribe"] = f"<{unsub_url}>"
    email_msg.set_content(
        f"MDCA {frequency_label} Digest — {', '.join(l['ticker'] for l in legs)}\n"
        f"Scheduled midday run (12:00 PM AEST)\n\n"
        + "\n".join(plain_lines)
        + f"\n\nManage Preferences: {DASHBOARD_URL}\n"
        + f"Unsubscribe: {unsub_url}"
    )

    html_body = f"""
    <div style="background-color: #f3f4f6; padding: 24px 12px; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif; color: #111827;">
        <div style="max-width: 600px; margin: 0 auto; background-color: #ffffff; border: 1px solid #e5e7eb; border-radius: 12px; overflow: hidden;">
            <div style="background-color: #0f172a; padding: 18px 24px; color: #ffffff;">
                <div style="font-size: 12px; letter-spacing: 0.06em; text-transform: uppercase; color: #93c5fd; font-weight: 600;">
                    MDCA {frequency_label} Digest &bull; Midday (12:00 PM AEST)
                </div>
                <div style="font-size: 20px; font-weight: 700; margin-top: 4px;">
                    {", ".join(l["ticker"] for l in legs)}
                </div>
            </div>

            <div style="padding: 24px;">
                <table style="width: 100%; border-collapse: collapse; margin-bottom: 20px; font-size: 14px;">
                    <thead>
                        <tr style="border-bottom: 2px solid #e2e8f0; color: #64748b; font-size: 12px; text-transform: uppercase;">
                            <th style="padding-bottom: 8px; text-align: left; width: 54%;">ETF</th>
                            <th style="padding-bottom: 8px; text-align: center; width: 18%;">Signal</th>
                            <th style="padding-bottom: 8px; text-align: right; width: 28%;">Suggested Buy</th>
                        </tr>
                    </thead>
                    <tbody>
                        {rows_html}
                    </tbody>
                </table>

                <div style="margin-bottom: 20px; border: 1px solid #e5e7eb; border-radius: 10px; padding: 10px; background-color: #ffffff;">
                    <img src="cid:{clean_cid}" alt="{primary_ticker} 21-day price chart" style="max-width: 100%; width: 100%; height: auto; display: block; border-radius: 6px;" />
                </div>

                <div style="font-size: 12px; color: #6b7280; line-height: 1.5; border-top: 1px solid #e5e7eb; padding-top: 14px;">
                    Informational sizing model only, not financial advice.
                    <a href="{DASHBOARD_URL}" style="color: #2563eb; text-decoration: underline;">Manage Preferences</a>
                    &bull;
                    <a href="{unsub_url}" style="color: #2563eb; text-decoration: underline;">Unsubscribe</a>
                </div>
            </div>
        </div>
    </div>
    """

    email_msg.add_alternative(html_body, subtype="html")
    email_msg.get_payload()[-1].add_related(
        chart_bytes,
        maintype="image",
        subtype="png",
        cid=image_id,
        disposition="inline",
    )
    return email_msg


def build_pro_multi_ticker_email(
    supabase,
    sub: dict,
    tickers: list[str],
    market_cache: dict,
    gmail_user: str,
    sender_domain: str,
    frequency_label: str,
    unsub_url: str,
) -> EmailMessage:
    base_aud = float(sub.get("base_aud") or 60.0)
    cap_aud = float(sub.get("cap_aud") or 300.0)
    custom_a = float(sub.get("sensitivity_a") or 40.0)
    lookback = max(5, min(60, int(sub.get("lookback_days") or 21)))
    use_sma = True if sub.get("use_sma_filter") is None else bool(sub.get("use_sma_filter"))
    raw_weights = sub.get("target_weights") or {}

    legs = []
    for t in tickers:
        cached = market_cache.get(t)
        if not cached:
            continue
        history = cached["price_history"]
        idx = -(lookback + 1) if len(history) > lookback else 0
        past_close = history[idx][1]
        latest_close = cached["latest_close"]
        sma_200 = cached["sma_200"]
        info = calculate_df_order(
            latest_close=latest_close,
            past_close=past_close,
            sma_200=sma_200,
            base_aud=base_aud,
            cap_aud=cap_aud,
            custom_sensitivity=custom_a,
            use_sma_filter=use_sma,
        )
        target_pct = float(raw_weights.get(t) or 0.0)
        legs.append({
            "ticker": t,
            "latest_close": latest_close,
            "date": history[-1][0],
            "sma_200": sma_200,
            "period_return": info["period_return"] * 100,
            "multiplier": info["multiplier"],
            "sensitivity": info["sensitivity"],
            "above_sma": latest_close >= sma_200,
            "target_pct": target_pct,
        })

    total_target_pct = sum(leg["target_pct"] for leg in legs)
    use_target_weights = total_target_pct > 0

    if use_target_weights:
        norm_weights = [leg["target_pct"] / total_target_pct for leg in legs]
        avg_multiplier = sum(w * leg["multiplier"] for w, leg in zip(norm_weights, legs))
        scores = [w * leg["multiplier"] for w, leg in zip(norm_weights, legs)]
    else:
        avg_multiplier = sum(leg["multiplier"] for leg in legs) / len(legs)
        scores = [leg["multiplier"] for leg in legs]

    total_buy = min(cap_aud, round(base_aud * avg_multiplier, 2))
    score_sum = sum(scores) or 1.0

    remaining_reserve = deduct_cash_reserve(supabase, sub, total_buy)
    reserve_banner_html = ""
    reserve_plain = ""
    if remaining_reserve is not None:
        max_dip_weeks = remaining_reserve / cap_aud if cap_aud > 0 else 0
        warn_style = (
            "background-color:#fef2f2;border-color:#fecaca;color:#991b1b;"
            if max_dip_weeks < 3
            else "background-color:#f0fdf4;border-color:#bbf7d0;color:#14532d;"
        )
        warn_prefix = "Low Reserve Warning: " if max_dip_weeks < 3 else "War-Chest Reserve: "
        reserve_plain = f"{warn_prefix}${remaining_reserve:,.2f} AUD remaining (~{max_dip_weeks:.1f} max-cap orders left)\n"
        reserve_banner_html = f"""
        <div style="{warn_style} border: 1px solid; border-radius: 8px; padding: 10px 14px; margin-bottom: 18px; font-size: 13px;">
            <strong>{warn_prefix}</strong>${remaining_reserve:,.2f} AUD left (~{max_dip_weeks:.1f} max-cap orders remaining)
        </div>
        """

    rows_html = ""
    plain_lines = []
    for leg, score in zip(legs, scores):
        share = score / score_sum
        alloc_aud = round(total_buy * share, 2)
        sma_tag = "Above 200-SMA" if leg["above_sma"] else "Below 200-SMA"
        wt_tag = f" &bull; Target {leg['target_pct']:.0f}%" if use_target_weights else ""
        plain_lines.append(
            f"- {leg['ticker']}: ${alloc_aud:,.2f} ({leg['multiplier']:.2f}x, {lookback}d: {leg['period_return']:+.2f}%, {sma_tag})"
        )
        log_alert_event(supabase, sub, leg["ticker"], alloc_aud, leg["multiplier"], leg["latest_close"], "scheduled")
        rows_html += f"""
        <tr>
            <td style="padding: 10px 0; border-bottom: 1px solid #f1f5f9;">
                <div style="font-weight: 700; color: #0f172a;">{leg['ticker']}</div>
                <div style="font-size: 12px; color: #64748b;">{lookback}d: {leg['period_return']:+.2f}% &bull; {sma_tag} (A={leg['sensitivity']:.0f}){wt_tag}</div>
            </td>
            <td style="padding: 10px 0; text-align: center; font-weight: 600; color: #334155; border-bottom: 1px solid #f1f5f9;">
                {leg['multiplier']:.2f}x
            </td>
            <td style="padding: 10px 0; text-align: right; font-weight: 700; color: #0f172a; border-bottom: 1px solid #f1f5f9;">
                ${alloc_aud:,.2f}
            </td>
        </tr>
        """

    primary_ticker = legs[0]["ticker"]
    chart_bytes = create_email_chart(market_cache[primary_ticker]["price_history"], primary_ticker, lookback)
    image_id = make_msgid(domain=sender_domain)
    clean_cid = image_id.strip("<>")

    email_msg = EmailMessage()
    email_msg["From"] = gmail_user
    email_msg["To"] = sub["email"]
    email_msg["Subject"] = f"MDCA Pro {frequency_label} Split: ${total_buy:,.2f} across {len(legs)} ETFs"
    email_msg["List-Unsubscribe"] = f"<{unsub_url}>"
    email_msg.set_content(
        f"MDCA Pro {frequency_label} Portfolio Alert\n"
        f"Total Suggested Order: ${total_buy:,.2f} (Avg {avg_multiplier:.2f}x | Base ${base_aud:,.2f}, Cap ${cap_aud:,.2f})\n"
        f"{reserve_plain}"
        f"Custom Settings: {lookback}-day window | Sensitivity A={custom_a:.0f} | 200-SMA Filter={'ON' if use_sma else 'OFF'}\n\n"
        + "\n".join(plain_lines)
        + f"\n\nManage Preferences: {DASHBOARD_URL}\n"
        + f"Unsubscribe: {unsub_url}"
    )

    html_body = f"""
    <div style="background-color: #f3f4f6; padding: 24px 12px; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif; color: #111827;">
        <div style="max-width: 600px; margin: 0 auto; background-color: #ffffff; border: 1px solid #e5e7eb; border-radius: 12px; overflow: hidden;">
            <div style="background-color: #0f172a; padding: 18px 24px; color: #ffffff;">
                <div style="font-size: 12px; letter-spacing: 0.06em; text-transform: uppercase; color: #38bdf8; font-weight: 700;">
                    MDCA Pro &bull; {frequency_label} Portfolio Split
                </div>
                <div style="font-size: 20px; font-weight: 700; margin-top: 4px;">
                    {", ".join(leg["ticker"] for leg in legs)}
                </div>
            </div>

            <div style="padding: 24px;">
                <div style="background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 10px; padding: 16px 20px; margin-bottom: 16px;">
                    <div style="font-size: 12px; color: #64748b; text-transform: uppercase; letter-spacing: 0.04em; font-weight: 600;">
                        Total Portfolio Order
                    </div>
                    <div style="font-size: 34px; font-weight: 800; color: #0f172a; margin-top: 4px; line-height: 1.15;">
                        ${total_buy:,.2f}
                    </div>
                    <div style="font-size: 13px; color: #475569; margin-top: 6px;">
                        Weighted Multiplier <strong>{avg_multiplier:.2f}x</strong> &bull; {lookback}d window &bull; Base A={custom_a:.0f}
                    </div>
                </div>

                {reserve_banner_html}

                <table style="width: 100%; border-collapse: collapse; margin-bottom: 20px; font-size: 14px; table-layout: fixed;">
                    <thead>
                        <tr style="border-bottom: 2px solid #e2e8f0; color: #64748b; font-size: 12px; text-transform: uppercase;">
                            <th style="padding-bottom: 8px; text-align: left; width: 55%;">ETF</th>
                            <th style="padding-bottom: 8px; text-align: center; width: 20%;">Signal</th>
                            <th style="padding-bottom: 8px; text-align: right; width: 25%;">Allocation</th>
                        </tr>
                    </thead>
                    <tbody>
                        {rows_html}
                    </tbody>
                </table>

                <div style="margin-bottom: 20px; border: 1px solid #e5e7eb; border-radius: 10px; padding: 10px; background-color: #ffffff;">
                    <img src="cid:{clean_cid}" alt="{primary_ticker} chart" style="max-width: 100%; width: 100%; height: auto; display: block; border-radius: 6px;" />
                </div>

                <div style="font-size: 12px; color: #6b7280; line-height: 1.5; border-top: 1px solid #e5e7eb; padding-top: 14px;">
                    Informational sizing model only, not financial advice.
                    <a href="{DASHBOARD_URL}" style="color: #2563eb; text-decoration: underline;">Manage Preferences</a>
                    &bull;
                    <a href="{unsub_url}" style="color: #2563eb; text-decoration: underline;">Unsubscribe</a>
                </div>
            </div>
        </div>
    </div>
    """

    email_msg.add_alternative(html_body, subtype="html")
    email_msg.get_payload()[-1].add_related(
        chart_bytes,
        maintype="image",
        subtype="png",
        cid=image_id,
        disposition="inline",
    )
    return email_msg


def main():
    if "--status-only" in sys.argv:
        export_market_status({})
        return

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

    sender_domain = gmail_user.split("@")[-1] if "@" in gmail_user else "gmail.com"

    all_needed_tickers = set()
    for sub in due_subscribers:
        primary = resolve_and_heal_ticker(supabase, sub)
        sub["resolved_ticker"] = primary
        all_needed_tickers.add(primary)

        if (sub.get("tier") or "free").strip().lower() == "pro":
            extras = [
                resolve_ticker_symbol(t)
                for t in (sub.get("extra_tickers") or [])[:4]
                if t and str(t).strip()
            ]
            sub["resolved_extras"] = extras
            all_needed_tickers.update(extras)

    market_cache = {}
    for ticker in all_needed_tickers:
        try:
            price_history = fetch_closes(ticker)
            if len(price_history) < 200:
                print(f"Not enough data collected for {ticker}")
                continue
            latest_close = price_history[-1][1]
            past_close = price_history[-22][1]
            sma_200 = sum(row[1] for row in price_history[-200:]) / 200.0
            percentage_return = ((latest_close - past_close) / past_close) * 100
            price_graph = create_email_chart(price_history, ticker, lookback_days=21)
            market_cache[ticker] = {
                "price_history": price_history,
                "latest_close": latest_close,
                "sma_200": sma_200,
                "percentage_return": percentage_return,
                "price_graph": price_graph,
            }
        except Exception as e:
            print(f"Error fetching {ticker}: {e}")

    export_market_status(market_cache)

    # Separate Pro portfolio-split subs from free/single-ticker subs so same-email digests group cleanly.
    pro_split_subs = []
    free_buckets = defaultdict(list)
    for sub in due_subscribers:
        tier = (sub.get("tier") or "free").strip().lower()
        primary_ticker = sub.get("resolved_ticker") or (sub.get("ticker") or "GHHF.AX").strip().upper()
        frequency_key = (sub.get("frequency") or "weekly").strip().lower()
        email_key = (sub.get("email") or "").strip().lower()

        if tier == "pro" and sub.get("resolved_extras"):
            portfolio_tickers = []
            for t in [primary_ticker] + sub["resolved_extras"]:
                if t in market_cache and t not in portfolio_tickers:
                    portfolio_tickers.append(t)
            if len(portfolio_tickers) >= 2:
                sub["portfolio_tickers"] = portfolio_tickers
                pro_split_subs.append(sub)
                continue

        free_buckets[(email_key, frequency_key)].append(sub)

    total_messages = len(pro_split_subs) + len(free_buckets)
    server = connect_smtp(gmail_user, gmail_password)
    sent_count = 0

    try:
        for sub in pro_split_subs:
            frequency_label = (sub.get("frequency") or "weekly").strip().capitalize()
            token = sub.get("unsubscribe_token") or ""
            unsub_url = f"{PAGES_URL}?unsubscribe={token}"
            email_msg = build_pro_multi_ticker_email(
                supabase=supabase,
                sub=sub,
                tickers=sub["portfolio_tickers"],
                market_cache=market_cache,
                gmail_user=gmail_user,
                sender_domain=sender_domain,
                frequency_label=frequency_label,
                unsub_url=unsub_url,
            )
            server, ok = send_email_with_retry(server, email_msg, gmail_user, gmail_password)
            if ok:
                sent_count += 1
                print(f"Pro portfolio email sent to {sub['email']}!")
            else:
                print(f"FAILED Pro portfolio email to {sub['email']}")
            time.sleep(0.4)

        for (email_key, frequency_key), bucket in free_buckets.items():
            frequency_label = frequency_key.capitalize()
            token = next((s.get("unsubscribe_token") for s in bucket if s.get("unsubscribe_token")), "")
            unsub_url = f"{PAGES_URL}?unsubscribe={token}"

            legs = []
            for sub in bucket:
                primary_ticker = sub.get("resolved_ticker") or (sub.get("ticker") or "GHHF.AX").strip().upper()
                cached = market_cache.get(primary_ticker)
                if not cached:
                    print(f"Skipping {email_key} ({primary_ticker}): missing market data")
                    continue

                price_history = cached["price_history"]
                latest_close = cached["latest_close"]
                sma_200 = cached["sma_200"]
                base_aud = float(sub.get("base_aud") or 60.0)
                cap_aud = float(sub.get("cap_aud") or 300.0)

                tier = (sub.get("tier") or "free").strip().lower()
                if tier == "pro":
                    custom_a = float(sub.get("sensitivity_a") or 40.0)
                    lookback = max(5, min(60, int(sub.get("lookback_days") or 21)))
                    use_sma = True if sub.get("use_sma_filter") is None else bool(sub.get("use_sma_filter"))
                    idx = -(lookback + 1) if len(price_history) > lookback else 0
                    past_close = price_history[idx][1]
                else:
                    custom_a = 40.0
                    lookback = 21
                    use_sma = True
                    past_close = price_history[-22][1]

                percentage_return = ((latest_close - past_close) / past_close) * 100
                order_info = calculate_df_order(
                    latest_close=latest_close,
                    past_close=past_close,
                    sma_200=sma_200,
                    base_aud=base_aud,
                    cap_aud=cap_aud,
                    custom_sensitivity=custom_a,
                    use_sma_filter=use_sma,
                )

                currency_code = "AUD" if primary_ticker.endswith(".AX") else "USD"
                print(
                    "Buy", order_info["buy_aud"], currency_code,
                    "Multiplier:", round(order_info["multiplier"], 2),
                    "Sensitivity:", order_info["sensitivity"],
                    "SMA200:", order_info["sma_200"],
                    f"Previous {lookback} Days Return:", round(percentage_return, 2),
                    f"-> {email_key} ({primary_ticker})",
                )
                legs.append({
                    "sub": sub,
                    "ticker": primary_ticker,
                    "currency_code": currency_code,
                    "base_aud": base_aud,
                    "cap_aud": cap_aud,
                    "buy_aud": order_info["buy_aud"],
                    "multiplier": order_info["multiplier"],
                    "sensitivity": order_info["sensitivity"],
                    "period_return": percentage_return,
                    "above_sma": latest_close >= sma_200,
                    "latest_close": latest_close,
                })

            if not legs:
                continue

            if len(legs) == 1:
                leg = legs[0]
                sub = leg["sub"]
                primary_ticker = leg["ticker"]
                cached = market_cache[primary_ticker]
                price_history = cached["price_history"]
                sma_200 = cached["sma_200"]
                currency_code = leg["currency_code"]
                buy_formatted = f"{leg['buy_aud']:,.2f}"
                multi_formatted = f"{round(leg['multiplier'], 2)}x"
                ret_formatted = f"{round(leg['period_return'], 2):+.2f}%"
                sma_200_formatted = f"${sma_200:,.2f}"
                latest_close_formatted = f"${round(leg['latest_close'], 2):,.2f}"
                trend_label = (
                    f"Above 200-SMA (A={leg['sensitivity']:.0f})"
                    if leg["above_sma"]
                    else "Below 200-SMA (A=15)"
                )

                email_msg = EmailMessage()
                email_msg["From"] = gmail_user
                email_msg["To"] = email_key
                email_msg["Subject"] = f"{primary_ticker} {frequency_label} Alert: ${buy_formatted} {currency_code}"
                email_msg["List-Unsubscribe"] = f"<{unsub_url}>"
                email_msg.set_content(
                    f"MDCA {frequency_label} Alert — {primary_ticker}\n"
                    f"Scheduled midday run (12:00 PM AEST)\n\n"
                    f"Suggested Buy: ${buy_formatted} {currency_code}\n"
                    f"Multiplier: {multi_formatted} (Base ${leg['base_aud']:,.2f}, Cap ${leg['cap_aud']:,.2f})\n"
                    f"21-Day Return: {ret_formatted}\n"
                    f"Regime: {trend_label}\n"
                    f"Latest Close: {latest_close_formatted} ({currency_code}) as of {price_history[-1][0]}\n"
                    f"200-Day SMA: {sma_200_formatted} ({currency_code})\n\n"
                    f"Manage Preferences: {DASHBOARD_URL}\n"
                    f"Unsubscribe: {unsub_url}"
                )

                image_id = make_msgid(domain=sender_domain)
                clean_cid = image_id.strip("<>")
                html_body = f"""
                <div style="background-color: #f3f4f6; padding: 24px 12px; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif; color: #111827;">
                    <div style="max-width: 600px; margin: 0 auto; background-color: #ffffff; border: 1px solid #e5e7eb; border-radius: 12px; overflow: hidden;">
                        <div style="background-color: #0f172a; padding: 18px 24px; color: #ffffff;">
                            <div style="font-size: 12px; letter-spacing: 0.06em; text-transform: uppercase; color: #93c5fd; font-weight: 600;">
                                MDCA {frequency_label} Alert &bull; Midday (12:00 PM AEST)
                            </div>
                            <div style="font-size: 20px; font-weight: 700; margin-top: 4px;">
                                {primary_ticker}
                            </div>
                        </div>

                        <div style="padding: 24px;">
                            <div style="background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 10px; padding: 16px 20px; margin-bottom: 20px;">
                                <div style="font-size: 12px; color: #64748b; text-transform: uppercase; letter-spacing: 0.04em; font-weight: 600;">
                                    Suggested Buy Order
                                </div>
                                <div style="font-size: 34px; font-weight: 800; color: #0f172a; margin-top: 4px; line-height: 1.15;">
                                    ${buy_formatted} <span style="font-size: 16px; font-weight: 600; color: #475569;">{currency_code}</span>
                                </div>
                                <div style="font-size: 13px; color: #475569; margin-top: 6px;">
                                    Multiplier <strong>{multi_formatted}</strong> &bull; {trend_label}
                                </div>
                            </div>

                            <table style="width: 100%; border-collapse: collapse; margin-bottom: 20px; font-size: 14px;">
                                <tr>
                                    <td style="padding: 8px 0; color: #64748b; border-bottom: 1px solid #f1f5f9;">21-Day Return</td>
                                    <td style="padding: 8px 0; color: #0f172a; font-weight: 600; text-align: right; border-bottom: 1px solid #f1f5f9;">{ret_formatted}</td>
                                </tr>
                                <tr>
                                    <td style="padding: 8px 0; color: #64748b; border-bottom: 1px solid #f1f5f9;">Latest Close ({price_history[-1][0]})</td>
                                    <td style="padding: 8px 0; color: #0f172a; font-weight: 600; text-align: right; border-bottom: 1px solid #f1f5f9;">{latest_close_formatted} {currency_code}</td>
                                </tr>
                                <tr>
                                    <td style="padding: 8px 0; color: #64748b; border-bottom: 1px solid #f1f5f9;">200-Day SMA</td>
                                    <td style="padding: 8px 0; color: #0f172a; font-weight: 600; text-align: right; border-bottom: 1px solid #f1f5f9;">{sma_200_formatted} {currency_code}</td>
                                </tr>
                                <tr>
                                    <td style="padding: 8px 0; color: #64748b;">Base / Cap</td>
                                    <td style="padding: 8px 0; color: #0f172a; font-weight: 600; text-align: right;">${leg['base_aud']:,.2f} / ${leg['cap_aud']:,.2f} AUD</td>
                                </tr>
                            </table>

                            <div style="margin-bottom: 20px; border: 1px solid #e5e7eb; border-radius: 10px; padding: 10px; background-color: #ffffff;">
                                <img src="cid:{clean_cid}" alt="{primary_ticker} 21-day price chart" style="max-width: 100%; width: 100%; height: auto; display: block; border-radius: 6px;" />
                            </div>

                            <div style="font-size: 12px; color: #6b7280; line-height: 1.5; border-top: 1px solid #e5e7eb; padding-top: 14px;">
                                Informational sizing model only, not financial advice.
                                <a href="{DASHBOARD_URL}" style="color: #2563eb; text-decoration: underline;">Manage Preferences</a>
                                &bull;
                                <a href="{unsub_url}" style="color: #2563eb; text-decoration: underline;">Unsubscribe</a>
                            </div>
                        </div>
                    </div>
                </div>
                """
                email_msg.add_alternative(html_body, subtype="html")
                email_msg.get_payload()[-1].add_related(
                    cached["price_graph"],
                    maintype="image",
                    subtype="png",
                    cid=image_id,
                    disposition="inline",
                )
            else:
                email_msg = build_free_digest_email(
                    email=email_key,
                    frequency_label=frequency_label,
                    legs=legs,
                    market_cache=market_cache,
                    gmail_user=gmail_user,
                    sender_domain=sender_domain,
                    unsub_url=unsub_url,
                )

            server, ok = send_email_with_retry(server, email_msg, gmail_user, gmail_password)
            if ok:
                sent_count += 1
                for leg in legs:
                    log_alert_event(
                        supabase,
                        leg["sub"],
                        leg["ticker"],
                        leg["buy_aud"],
                        leg["multiplier"],
                        leg["latest_close"],
                        "scheduled",
                    )
                    if (leg["sub"].get("tier") or "free").strip().lower() == "pro":
                        deduct_cash_reserve(supabase, leg["sub"], leg["buy_aud"])
                print(f"Email has been sent to {email_key} ({len(legs)} leg(s))!")
            else:
                print(f"FAILED to send digest to {email_key} ({[l['ticker'] for l in legs]})")
            time.sleep(0.4)
    finally:
        try:
            server.quit()
        except Exception:
            pass
        print(f"Done. Total emails sent: {sent_count}/{total_messages}")


if __name__ == "__main__":
    main()
