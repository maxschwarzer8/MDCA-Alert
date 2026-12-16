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
    DASHBOARD_URL,
    PAGES_URL,
    calculate_df_order,
    create_email_chart,
    fetch_closes,
    resolve_and_heal_ticker,
)


def get_next_scheduled_date(frequency: str) -> str:
    tz = ZoneInfo("Australia/Brisbane")
    now = dt.datetime.now(tz)

    # Next Sunday midday (Monday=0 ... Sunday=6)
    days_until_sunday = (6 - now.weekday()) % 7
    if days_until_sunday == 0 and (now.hour, now.minute) >= (12, 0):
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
            return candidate.strftime("%A, %d %B %Y") + " at 12:00 PM AEST"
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
    frequency_label = frequency.capitalize()
    currency_code = "AUD" if ticker.endswith(".AX") else "USD"

    order_info = calculate_df_order(
        latest_close, past_close, sma_200, base_aud, cap_aud
    )
    next_date = get_next_scheduled_date(frequency)
    unsub_url = f"{PAGES_URL}?unsubscribe={sub.get('unsubscribe_token') or ''}"

    buy_formatted = f"{order_info['buy_aud']:,.2f}"
    multi_formatted = f"{round(order_info['multiplier'], 2)}x"
    ret_21d_formatted = f"{round(percentage_return, 2):+.2f}%"
    sma_200_formatted = f"${order_info['sma_200']:,.2f}"
    latest_close_formatted = f"${round(latest_close, 2):,.2f}"
    trend_label = "Above 200-SMA (A=40)" if latest_close >= sma_200 else "Below 200-SMA (A=15)"

    email_msg = EmailMessage()
    email_msg["From"] = gmail_user
    email_msg["To"] = sub["email"]
    email_msg["Subject"] = f"Welcome to MDCA Alerts — {ticker} Setup Confirmed"
    email_msg["List-Unsubscribe"] = f"<{unsub_url}>"
    email_msg.set_content(
        f"Thanks for signing up for {ticker} alerts ({frequency}, ${base_aud:,.2f} base / ${cap_aud:,.2f} cap).\n"
        f"Next scheduled midday email (12:00 PM AEST): {next_date}\n\n"
        f"Live Sample Preview:\n"
        f"Suggested Buy: ${buy_formatted} {currency_code}\n"
        f"Multiplier: {multi_formatted}\n"
        f"21-Day Return: {ret_21d_formatted}\n"
        f"Regime: {trend_label}\n"
        f"Latest Close: {latest_close_formatted} ({currency_code}) as of {price_history[-1][0]}\n"
        f"200-Day SMA: {sma_200_formatted} ({currency_code})\n\n"
        f"Manage Preferences: {DASHBOARD_URL}\n"
        f"Unsubscribe: {unsub_url}"
    )

    sender_domain = gmail_user.split("@")[-1] if "@" in gmail_user else "gmail.com"
    image_id = make_msgid(domain=sender_domain)
    clean_cid = image_id.strip("<>")

    html_body = f"""
    <div style="background-color: #f3f4f6; padding: 24px 12px; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif; color: #111827; line-height: 1.5;">
        <div style="max-width: 600px; margin: 0 auto; background-color: #ffffff; border: 1px solid #e5e7eb; border-radius: 12px; overflow: hidden;">
            <div style="background-color: #0f172a; padding: 18px 24px; color: #ffffff;">
                <div style="font-size: 12px; letter-spacing: 0.06em; text-transform: uppercase; color: #93c5fd; font-weight: 600;">
                    MDCA Alerts &bull; Midday Schedule (12:00 PM AEST)
                </div>
                <div style="font-size: 20px; font-weight: 700; margin-top: 4px;">
                    You're subscribed to {ticker}
                </div>
            </div>

            <div style="padding: 24px;">
                <p style="color: #374151; margin: 0 0 16px 0; font-size: 14px;">
                    Your alert setup is active on a <strong>{frequency_label}</strong> cadence with a
                    <strong>${base_aud:,.2f}</strong> base and <strong>${cap_aud:,.2f}</strong> max cap.
                </p>

                <div style="background-color: #f0fdf4; border: 1px solid #bbf7d0; border-left: 4px solid #16a34a; border-radius: 8px; padding: 12px 16px; margin-bottom: 20px; font-size: 14px; color: #14532d;">
                    <strong>Next scheduled email:</strong> {next_date}
                </div>

                <div style="background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 10px; padding: 16px 20px; margin-bottom: 20px;">
                    <div style="font-size: 11px; text-transform: uppercase; letter-spacing: 0.05em; color: #64748b; font-weight: 600;">
                        Live Sample Preview &bull; {ticker}
                    </div>
                    <div style="font-size: 32px; font-weight: 800; color: #0f172a; margin-top: 4px; line-height: 1.15;">
                        ${buy_formatted} <span style="font-size: 16px; font-weight: 600; color: #475569;">{currency_code}</span>
                    </div>
                    <div style="font-size: 13px; color: #475569; margin-top: 6px;">
                        Multiplier <strong>{multi_formatted}</strong> &bull; {trend_label}
                    </div>
                </div>

                <table style="width: 100%; border-collapse: collapse; margin-bottom: 20px; font-size: 14px;">
                    <tr>
                        <td style="padding: 8px 0; color: #64748b; border-bottom: 1px solid #f1f5f9;">21-Day Return</td>
                        <td style="padding: 8px 0; color: #0f172a; font-weight: 600; text-align: right; border-bottom: 1px solid #f1f5f9;">{ret_21d_formatted}</td>
                    </tr>
                    <tr>
                        <td style="padding: 8px 0; color: #64748b; border-bottom: 1px solid #f1f5f9;">Latest Close ({price_history[-1][0]})</td>
                        <td style="padding: 8px 0; color: #0f172a; font-weight: 600; text-align: right; border-bottom: 1px solid #f1f5f9;">{latest_close_formatted} {currency_code}</td>
                    </tr>
                    <tr>
                        <td style="padding: 8px 0; color: #64748b;">200-Day SMA</td>
                        <td style="padding: 8px 0; color: #0f172a; font-weight: 600; text-align: right;">{sma_200_formatted} {currency_code}</td>
                    </tr>
                </table>

                <div style="margin-bottom: 20px; border: 1px solid #e5e7eb; border-radius: 10px; padding: 10px; background-color: #ffffff;">
                    <img src="cid:{clean_cid}" alt="{ticker} 21-day price chart" style="max-width: 100%; width: 100%; height: auto; display: block; border-radius: 6px;" />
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
        price_graph,
        maintype="image",
        subtype="png",
        cid=image_id,
        disposition="inline",
    )
    return email_msg


def mark_welcome_sent(supabase, sub: dict) -> None:
    query = supabase.table("subscribers").update({"welcome_sent": True})
    if sub.get("id") is not None:
        query = query.eq("id", sub["id"])
    else:
        query = query.eq("email", sub["email"])
        if sub.get("ticker"):
            query = query.eq("ticker", sub["ticker"])
    query.execute()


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
        res = (
            supabase.table("subscribers")
            .select("*")
            .eq("active", True)
            .or_("welcome_sent.is.null,welcome_sent.eq.false")
            .execute()
        )
        recipients = res.data or []
        print(f"Catch-up mode: {len(recipients)} unsent active subscribers loaded.")
    elif target_email:
        res = (
            supabase.table("subscribers")
            .select("*")
            .eq("email", target_email)
            .eq("active", True)
            .or_("welcome_sent.is.null,welcome_sent.eq.false")
            .execute()
        )
        recipients = res.data or []
        if not recipients:
            fallback = (
                supabase.table("subscribers")
                .select("*")
                .eq("email", target_email)
                .eq("active", True)
                .order("created_at", desc=True)
                .limit(1)
                .execute()
            )
            recipients = fallback.data or []
    else:
        raw_payload = os.getenv("WEBHOOK_PAYLOAD", "{}").strip()
        payload = json.loads(raw_payload) if raw_payload else {}
        sub = payload.get("record") or payload
        if sub and sub.get("email"):
            email = sub["email"].strip().lower()
            row_id = sub.get("id")
            raw_ticker = (sub.get("ticker") or "").strip().upper()

            query = supabase.table("subscribers").select("*")
            if row_id is not None:
                query = query.eq("id", row_id)
            else:
                query = (
                    query.eq("email", email)
                    .or_("welcome_sent.is.null,welcome_sent.eq.false")
                    .order("created_at", desc=True)
                )
                if raw_ticker:
                    query = query.eq("ticker", raw_ticker)

            res = query.limit(1).execute()
            full_row = res.data[0] if res.data else sub

            if full_row.get("active") is False:
                print(f"Subscriber {email} (id={row_id}) is inactive; skipping.")
                recipients = []
            elif full_row.get("welcome_sent") is True:
                print(f"Welcome email already sent for row id={full_row.get('id')} ({email}); skipping.")
                recipients = []
            else:
                recipients = [full_row]
        else:
            recipients = []

    if not recipients:
        print("No recipients to send welcome email to.")
        sys.exit(0)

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
            ticker = sub.get("resolved_ticker")
            cached = market_cache.get(ticker)
            if not cached:
                continue
            msg = build_welcome_message(sub, ticker, cached, gmail_user)
            server.send_message(msg)
            mark_welcome_sent(supabase, sub)
            print(f"Welcome email sent to {sub['email']} ({ticker})!")


if __name__ == "__main__":
    main()
