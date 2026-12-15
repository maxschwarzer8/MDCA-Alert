import datetime as dt
from email.message import EmailMessage
import os
import sys
from zoneinfo import ZoneInfo

from supabase import create_client
from calculator import (
    DASHBOARD_URL,
    PAGES_URL,
    calculate_df_order,
    connect_smtp,
    fetch_closes,
    log_alert_event,
    resolve_and_heal_ticker,
    resolve_ticker_symbol,
    send_email_with_retry,
)


def main():
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    gmail_user = os.getenv("GMAIL_USER")
    gmail_password = os.getenv("GMAIL_PASSWORD")
    if not all([supabase_url, supabase_key, gmail_user, gmail_password]):
        sys.exit("Missing required environment variables")

    supabase = create_client(supabase_url, supabase_key)
    today_str = dt.datetime.now(ZoneInfo("Australia/Brisbane")).date().isoformat()

    res = (
        supabase.table("subscribers")
        .select("*")
        .eq("active", True)
        .eq("tier", "pro")
        .execute()
    )
    pro_subs = res.data or []
    if not pro_subs:
        print("No active Pro subscribers.")
        sys.exit(0)

    tickers = set()
    for sub in pro_subs:
        primary = resolve_and_heal_ticker(supabase, sub)
        extras = [resolve_ticker_symbol(t) for t in (sub.get("extra_tickers") or [])[:4] if t]
        sub["_tickers"] = list(dict.fromkeys([primary] + extras))
        tickers.update(sub["_tickers"])

    cache = {}
    for t in tickers:
        try:
            hist = fetch_closes(t)
            if len(hist) >= 200:
                cache[t] = {
                    "history": hist,
                    "latest": hist[-1][1],
                    "sma_200": sum(r[1] for r in hist[-200:]) / 200.0,
                }
        except Exception as e:
            print(f"Fetch failed for {t}: {e}")

    server = connect_smtp(gmail_user, gmail_password)
    sent = 0
    try:
        for sub in pro_subs:
            if sub.get("last_dip_alert_date") == today_str:
                continue

            threshold = float(sub.get("dip_alert_threshold") or 2.5)
            base_aud = float(sub.get("base_aud") or 60.0)
            cap_aud = float(sub.get("cap_aud") or 300.0)
            custom_a = float(sub.get("sensitivity_a") or 40.0)
            lookback = max(5, min(60, int(sub.get("lookback_days") or 21)))
            use_sma = True if sub.get("use_sma_filter") is None else bool(sub.get("use_sma_filter"))

            triggered = []
            for t in sub["_tickers"]:
                c = cache.get(t)
                if not c:
                    continue
                hist = c["history"]
                idx = -(lookback + 1) if len(hist) > lookback else 0
                info = calculate_df_order(c["latest"], hist[idx][1], c["sma_200"], base_aud, cap_aud, custom_a, use_sma)
                if info["multiplier"] >= threshold:
                    triggered.append((t, info, c["latest"]))

            if not triggered:
                continue

            unsub_url = f"{PAGES_URL}?unsubscribe={sub.get('unsubscribe_token') or ''}"
            lines = []
            for t, info, close_px in triggered:
                lines.append(f"• {t}: {info['multiplier']:.2f}x signal (${info['buy_aud']:,.2f} suggested, {lookback}d: {info['period_return']*100:+.2f}%)")
                log_alert_event(supabase, sub, t, info["buy_aud"], info["multiplier"], close_px, "intraweek_dip")

            top_t, top_info, _ = max(triggered, key=lambda x: x[1]["multiplier"])
            msg = EmailMessage()
            msg["From"] = gmail_user
            msg["To"] = sub["email"]
            msg["Subject"] = f"⚡ MDCA Pro Dip Alert: {top_t} hit {top_info['multiplier']:.2f}x"
            msg.set_content(
                f"Intra-Week Big Dip Alert (Threshold >= {threshold:.1f}x)\n\n"
                + "\n".join(lines)
                + f"\n\nManage Alert Threshold: {DASHBOARD_URL}\nUnsubscribe: {unsub_url}"
            )
            server, ok = send_email_with_retry(server, msg, gmail_user, gmail_password)
            if ok:
                sent += 1
                supabase.table("subscribers").update({"last_dip_alert_date": today_str}).eq("id", sub["id"]).execute()
    finally:
        server.quit()
        print(f"Intra-week dip alerts sent: {sent}")


if __name__ == "__main__":
    main()
