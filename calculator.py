import requests
import datetime as dt
from zoneinfo import ZoneInfo
import os
import sys
from dotenv import load_dotenv
load_dotenv()
from email.message import EmailMessage
import smtplib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot
from io import BytesIO
from email.utils import make_msgid

gmail_user = os.environ.get("GMAIL_USER")
gmail_password = os.environ.get("GMAIL_PASSWORD")
if not gmail_user or not gmail_password:
    sys.exit()
print(gmail_user)
    

def fetch_ghhf_closes():
    url = "https://query1.finance.yahoo.com/v8/finance/chart/GHHF.AX?range=45d&interval=1d"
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
        date_string = (
            dt.datetime.fromtimestamp(ts, tz=tz)
            .strftime("%Y-%m-%d")
        )
        clean_data.append((date_string, float(close)))
    return clean_data

def calculate_df_order(latest_close, prev_21d_close):
    base_aud = 50.0
    return_21d = (latest_close - prev_21d_close) / prev_21d_close 
    sensitivity = 40.0 

    raw_multi = 1.0 - (sensitivity * return_21d)
    multi = min(6.0, max(1.0, raw_multi))
    buy_aud = round(base_aud * multi, 2)

    return {
        "return_21d": round(return_21d, 4),
        "multiplier": multi,
        "buy_aud": buy_aud,
    }

def create_email_chart(price_history):
    recent_prices = price_history[-21:]
    dates = []
    closes = []
    for row in recent_prices:
        dates.append(row[0])
        closes.append(row[1])
    fig, ax = matplotlib.pyplot.subplots(figsize=(6, 2.4), dpi=150)
    ax.plot(closes, marker="o")
    ax.set_xticks([0, len(closes) - 1])
    ax.set_xticklabels([dates[0], dates[-1]])
    ax.set_title("GHHF Price Graph")
    ax.set_ylabel("GHHF Price")
    buffer = BytesIO()
    fig.savefig(buffer, format="png", bbox_inches="tight")
    matplotlib.pyplot.close(fig)
    buffer.seek(0)
    return buffer.getvalue()

price_history = fetch_ghhf_closes()
print(price_history)

if len(price_history) < 22:
    print("Not enough data collected")
else:
    latest_close = price_history[-1][1]
    past_close = price_history[-22][1]
    percentage_return = ((latest_close - past_close)/past_close)*100
    print(round(percentage_return, 2))
    order_info = calculate_df_order(latest_close, past_close)
    print("Buy", order_info["buy_aud"], "Multiplier:", round(order_info["multiplier"], 2), "Previous 21 Days Return", percentage_return)
    email_msg = EmailMessage()
    email_msg["From"] = gmail_user
    email_msg["To"] = "macko.smacko88@gmail.com"
    email_msg["Subject"] = f"GHHF.AX: ${order_info['buy_aud']}"
    email_msg.set_content(
        f"Buy: ${order_info['buy_aud']}\n"
        f"Multiplier: X{round(order_info['multiplier'], 2)}\n"
        f"21D Return: {round(percentage_return, 2)}%\n"
        f"Latest Close: {latest_close} as of {price_history[-1][0]}"
    )

    price_graph = create_email_chart(price_history)
    image_id = make_msgid()     #unique ID string for the graph image
    clean_cid = image_id.strip("<>")

    price_graph = create_email_chart(price_history)
    image_id = make_msgid()     #unique ID string for the graph image
    clean_cid = image_id.strip("<>")

    html_body = f"""
    <div style="font-family: Arial, sans-serif; max-width: 600px; color: #111;">
        <div style="font-size: 36px; font-weight: bold; margin-bottom: 8px;">
            Buy: ${order_info['buy_aud']} AUD
        </div>
        <div style="font-size: 15px; color: #444; margin-bottom: 16px;">
            Multiplier: X{round(order_info['multiplier'], 2)} &bull;
            21D Return: {round(percentage_return, 2)}% &bull;
            Latest Close: ${round(latest_close, 2)} ({price_history[-1][0]})
        </div>
        <img src="cid:{clean_cid}" alt="GHHF 21-day price chart" style="max-width: 100%; height: auto; display: block;" />
    </div>
    """

    email_msg.add_alternative(html_body, subtype="html")
    email_msg.get_payload()[-1].add_related(
        price_graph,
        maintype="image",
        subtype="png",
        cid=image_id,
    )
    
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(gmail_user, gmail_password)
        server.send_message(email_msg)
        print("Email has been sent!")
