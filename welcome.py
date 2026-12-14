import datetime as dt
from email.message import EmailMessage
from email.utils import make_msgid
import json
import os
import smtplib
import sys
from zoneinfo import ZoneInfo

from supabase import create_client
from calculator import (
    PAGES_URL,
    calculate_df_order,
    create_email_chart,
    fetch_closes,
    resolve_and_heal_ticker,
)


def get_next_scheduled_date(frequency: str) -> str:
    tz = ZoneInfo("Australia/Brisbane")
    now = dt.datetime.now(tz)

    # Next Sunday (Monday=0 ... Sunday=6)
    days_until_sunday = (6 - now.weekday()) % 7
    if days_until_sunday == 0 and (now.hour, now.minute) >= (17, 30):
        days_until_sunday = 7

    candidate = now.date() + dt.timedelta(days=days_until_sunday)
    freq = (frequency or "weekly").strip().lower()

    while True:
        week_num = candidate.isocalendar().week
        if (
            freq == "weekly"
            or (freq == "fortnightly" and week_num % 2 == 0)
            or (freq == "monthly" and candidate.day <= 7)
        ):
            return candidate.strftime("%A, %d %B %Y") + " at 5:30 PM AEST"
        candidate += dt.timedelta(days=7)


def build_welcome_message(sub: dict, ticker: str, cached: dict, gmail_user: str) -> EmailMessage:
    price_history = cached["price_history"]
    latest_close = cached["latest_close"]
    past_close = price_history[-22][1]
    sma_200 = cached["sma_200"]
    percentage_return = cached["percentage_return"]
    price_graph = cached["price_graph"]

    base_aud = float(sub.get("base_aud") or 60.0)
    cap_aud = float(sub.get("cap_aud") or 300.0)
    frequency = (sub.get("frequency") or "weekly").strip().lower()
    currency_code = "AUD" if ticker.endswith(".AX") else "USD"

    order_info = calculate_df_order(
        latest_close, past_close, sma_200, base_aud, cap_aud
    )
    next_date = get_next_scheduled_date(frequency)
    unsub_url = f"{PAGES_URL}?unsubscribe={sub.get('unsubscribe_token') or ''}"

    email_msg = EmailMessage()
    email_msg["From"] = gmail_user
    email_msg["To"] = sub["email"]
    email_msg["Subject"] = f"Welcome to MDCA Alerts — {ticker} Setup Confirmed"
    email_msg.set_content(
        f"Thanks for signing up for {ticker} alerts ({frequency}, ${base_aud} base / ${cap_aud} cap).\n"
        f"Your next scheduled email is: {next_date}\n\n"
        f"Live Sample Preview:\n"
        f"Buy: ${order_info['buy_aud']} {currency_code} (Multiplier: X{round(order_info['multiplier'], 2)}, "
        f"21D Return: {round(percentage_return, 2)}%, 200-SMA: ${order_info['sma_200']})\n\n"
        f"Unsubscribe: {unsub_url}"
    )

    image_id = make_msgid()
    clean_cid = image_id.strip("<>")

    html_body = f"""
    <div style="font-family: Arial, sans-serif; max-width: 600px; color: #111; line-height: 1.5;">
        <h2 style="margin-bottom: 6px;">You're subscribed to {ticker} alerts</h2>
        <p style="color: #444; margin-top: 0;">
            Thanks for signing up — your alert setup is active (<strong>{frequency}</strong> cadence,
            <strong>${base_aud}</strong> base / <strong>${cap_aud}</strong> max cap).
        </p>

        <div style="background: #f4f4f5; border-left: 4px solid #10b981; padding: 12px 14px; margin: 16px 0; font-size: 14px;">
            <strong>Next scheduled email:</strong> {next_date}
        </div>

        <p style="font-size: 13px; color: #555; margin-bottom: 10px;">
            Here is what your alert looks like using today's market close:
        </p>

        <div style="border: 1px solid #e4e4e7; border-radius: 6px; padding: 18px;">
            <div style="font-size: 11px; text-transform: uppercase; letter-spacing: 0.06em; color: #71717a; margin-bottom: 4px;">
                Live Sample Preview &bull; {ticker}
            </div>
            <div style="font-size: 32px; font-weight: bold; margin-bottom: 6px;">
                Buy: ${order_info['buy_aud']} {currency_code}
            </div>
            <div style="font-size: 14px; color: #444; margin-bottom: 14px;">
                Multiplier: X{round(order_info['multiplier'], 2)} &bull;
                21D Return: {round(percentage_return, 2)}% &bull;
                A={order_info['sensitivity']} (200-SMA: ${order_info['sma_200']}) &bull;
                Latest Close: ${round(latest_close, 2)} ({price_history[-1][0]})
            </div>
            <img src="cid:{clean_cid}" alt="{ticker} 21-day price chart" style="max-width: 100%; height: auto; display: block;" />
        </div>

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
    return email_msg


def main():
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    gmail_user = os.getenv("GMAIL_USER")
    gmail_password = os.getenv("GMAIL_PASSWORD")
    if not all([supabase_url, supabase_key, gmail_user, gmail_password]):
        sys.exit("Missing required environment variables")

    supabase = create_client(supabase_url, supabase_key)

    send_all = os.getenv("SEND_ALL_EXISTING", "").strip().lower() == "true"
    target_email = os.getenv("TARGET_EMAIL", "").strip().lower()

    if send_all:
        res = supabase.table("subscribers").select("*").eq("active", True).execute()
        recipients = res.data or []
        print(f"Catch-up mode: {len(recipients)} active subscribers loaded.")
    elif target_email:
        res = (
            supabase.table("subscribers")
            .select("*")
            .eq("email", target_email)
            .eq("active", True)
            .limit(1)
            .execute()
        )
        recipients = res.data or []
    else:
        raw_payload = os.getenv("WEBHOOK_PAYLOAD", "{}")
        payload = json.loads(raw_payload)
        sub = payload.get("record") or payload
        recipients = [sub] if (sub and sub.get("email")) else []

    if not recipients:
        sys.exit("No recipients to send welcome email to.")

    market_cache = {}
    for sub in recipients:
        ticker = resolve_and_heal_ticker(supabase, sub)
        sub["resolved_ticker"] = ticker
        if ticker in market_cache:
            continue
        try:
            price_history = fetch_closes(ticker)
            if len(price_history) < 200:
                print(f"Not enough history for {ticker}")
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
        for sub in recipients:
            ticker = sub["resolved_ticker"]
            cached = market_cache.get(ticker)
            if not cached:
                continue
            msg = build_welcome_message(sub, ticker, cached, gmail_user)
            server.send_message(msg)
            print(f"Welcome email sent to {sub['email']} ({ticker})!")


if __name__ == "__main__":
    main()
