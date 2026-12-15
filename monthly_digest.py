import datetime as dt
from email.message import EmailMessage
import os
import sys
from zoneinfo import ZoneInfo

from supabase import create_client
from calculator import DASHBOARD_URL, connect_smtp, send_email_with_retry


def main():
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    gmail_user = os.getenv("GMAIL_USER")
    gmail_password = os.getenv("GMAIL_PASSWORD")
    if not all([supabase_url, supabase_key, gmail_user, gmail_password]):
        sys.exit("Missing required environment variables")

    supabase = create_client(supabase_url, supabase_key)
    now = dt.datetime.now(ZoneInfo("Australia/Brisbane"))
    since_iso = (now - dt.timedelta(days=31)).isoformat()

    pro_subs = (
        supabase.table("subscribers")
        .select("*")
        .eq("active", True)
        .eq("tier", "pro")
        .execute()
    ).data or []

    server = connect_smtp(gmail_user, gmail_password)
    sent = 0
    try:
        for sub in pro_subs:
            logs = (
                supabase.table("alert_logs")
                .select("*")
                .ilike("email", sub["email"])
                .gte("created_at", since_iso)
                .execute()
            ).data or []

            if not logs:
                continue

            total_suggested = sum(float(r["suggested_aud"]) for r in logs)
            avg_multi = sum(float(r["multiplier"]) for r in logs) / len(logs)
            # Weighted average close paid vs simple equal-dollar average close
            weighted_close = sum(float(r["suggested_aud"]) * float(r["close_price"]) for r in logs) / total_suggested
            flat_close = sum(float(r["close_price"]) for r in logs) / len(logs)
            discount_pct = ((flat_close - weighted_close) / flat_close) * 100 if flat_close > 0 else 0.0

            msg = EmailMessage()
            msg["From"] = gmail_user
            msg["To"] = sub["email"]
            msg["Subject"] = f"MDCA Pro Monthly Summary — {avg_multi:.2f}x Avg Multiplier"
            msg.set_content(
                f"Your 30-Day MDCA Pro Execution Summary\n\n"
                f"Alerts Triggered: {len(logs)}\n"
                f"Total Suggested Capital: ${total_suggested:,.2f}\n"
                f"Average Multiplier Achieved: {avg_multi:.2f}x\n"
                f"Estimated Cost-Basis Edge vs. Flat DCA: {discount_pct:+.2f}%\n\n"
                f"Export full Sharesight CSV anytime in your dashboard:\n{DASHBOARD_URL}"
            )
            server, ok = send_email_with_retry(server, msg, gmail_user, gmail_password)
            if ok:
                sent += 1
    finally:
        server.quit()
        print(f"Monthly digests sent: {sent}")


if __name__ == "__main__":
    main()
