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

    base_aud = float(sub.get
