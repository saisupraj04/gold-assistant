"""The website. It reads only the database, so visitors never use up the price or news limits.

streamlit run app.py
"""

import re
from datetime import timezone
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

import altair as alt
import pandas as pd
import psycopg
import streamlit as st
from google import genai

from agent import Agent
from calculators import (
    GST_PERCENT,
    IMPORT_DUTY_PERCENT,
    WINDOWS,
    calculate_final_cost,
    calculate_trend,
    estimate_indian_rate,
)
from database import get_current_price, get_price_history, get_recent_news
from formatting import rupees
from gemini import GeminiError
from settings import read_settings
from tools import Tools

INDIA = ZoneInfo("Asia/Kolkata")
METALS = {"22K gold": "gold_22k", "24K gold": "gold_24k", "Silver": "silver"}
EFFECTS = {
    "may_raise_prices": ":material/trending_up: Can push prices up",
    "may_lower_prices": ":material/trending_down: Can push prices down",
    "unclear": ":material/help: Effect on prices is unclear",
}
EXAMPLES = [
    "Why has the gold price moved this week?",
    "I need 20 g for a wedding in March. What should I think about?",
    "What will a 10 g 22K chain cost with 12% making charges?",
]
MAX_QUESTIONS = 15  # for each visit, so that one person can't use up the free Gemini limit
CACHE_SECONDS = 600


@st.cache_data(ttl=CACHE_SECONDS, show_spinner="Getting the latest rates...")
def load_prices(metal):
    [database_url] = read_settings("DATABASE_URL")
    return get_current_price(database_url, metal), get_price_history(database_url, metal)


@st.cache_data(ttl=CACHE_SECONDS, show_spinner="Getting the news...")
def load_news():
    [database_url] = read_settings("DATABASE_URL")
    return get_recent_news(database_url, days=7, limit=10)


@st.cache_resource
def gemini_client():
    [gemini_key] = read_settings("GEMINI_API_KEY")
    return genai.Client(api_key=gemini_key)


def plain(text):
    """Show text from the AI or the internet exactly as written, never as formatting or links."""
    return re.sub(r"([\\`*_{}\[\]()<>#$~|:!+.-])", r"\\\1", text).replace("\n", "  \n")


def show_source(title, publisher, published_at, url, prefix=""):
    link = quote(url, safe=":/?&=%#+,;@~")  # encodes brackets, which would break the link
    st.markdown(f"{prefix}[{plain(title)}]({link})")
    st.caption(f"{plain(publisher)}, {published_at.astimezone(INDIA):%d %B %Y}")


def describe(trend):
    """Say in one sentence how high today's rate is."""
    share = trend.days_cheaper / trend.days_compared
    if share >= 2 / 3:
        position = "higher than most days"
    elif share <= 1 / 3:
        position = "lower than most days"
    else:
        position = "around the middle"
    return (
        f"Today's rate is **{position}** in this period. It is higher than "
        f"{trend.days_cheaper} of the {trend.days_compared} days with a price."
    )


def price_chart(rows, average):
    """A line of daily rates, with the average as a dashed line."""
    dark = st.context.theme.type == "dark"
    line_color, muted = ("#d3a84c", "#93a59e") if dark else ("#0f5c4a", "#5f6f69")
    data = pd.DataFrame(rows, columns=["day", "rate"])
    data["day"], data["rate"] = pd.to_datetime(data["day"]), data["rate"].astype(float)
    data["label"] = [rupees(rate) for _, rate in rows]

    x = alt.X("day:T", title=None, axis=alt.Axis(format="%d %b", grid=False, tickCount=5))
    y = alt.Y(
        "rate:Q",
        title=None,
        scale=alt.Scale(zero=False, nice=True),
        axis=alt.Axis(format=",.0f" if average >= 1000 else ",.1f", tickCount=4),
    )
    tooltip = [
        alt.Tooltip("day:T", title="Date", format="%d %b %Y"),
        alt.Tooltip("label:N", title="Rate per gram"),
    ]
    nearest = alt.selection_point(on="pointerover", nearest=True, fields=["day"], empty=False)
    base = alt.Chart(data).encode(x=x)
    line = base.mark_line(color=line_color, strokeWidth=2, strokeCap="round").encode(y=y)
    dots = (
        base.mark_point(color=line_color, filled=True, size=80)
        .encode(
            y=y, tooltip=tooltip, opacity=alt.condition(nearest, alt.value(1), alt.value(0))
        )
        .add_params(nearest)
    )
    average_line = (
        alt.Chart(pd.DataFrame({"rate": [float(average)]}))
        .mark_rule(color=muted, strokeDash=[6, 4], strokeWidth=1.5)
        .encode(y="rate:Q")
    )
    return (average_line + line + dots).properties(height=260)


def estimated_rates(metal):
    """Return today's rate, its day and time, and earlier (day, rate) pairs, or None."""
    latest, history = load_prices(metal)
    if latest is None:
        return None
    price, price_time, _ = latest
    today = price_time.astimezone(timezone.utc).date()
    earlier = [(day, estimate_indian_rate(past)) for day, past in history if day < today]
    return estimate_indian_rate(price), price_time, today, earlier


def show_header():
    """The panel at the top, with all three rates."""
    rates, when = [], "No rates saved yet"
    for name, metal in METALS.items():
        found = estimated_rates(metal)
        if found is None:
            continue
        rate, price_time, _, earlier = found
        when = f"Estimated rates per gram, {price_time.astimezone(INDIA):%d %B %Y, %I:%M %p} India time"
        change = ""
        if earlier:
            day, past = earlier[-1]
            percent = (rate - past) / past * 100
            arrow = "▲" if percent > 0 else "▼" if percent < 0 else "■"
            change = f"{arrow} {abs(percent):.2f}% since {day:%d %b}"
        rates.append(
            f'<div class="rate"><div class="name">{name}</div>'
            f'<div class="amount">{rupees(rate)}</div><div class="change">{change}</div></div>'
        )
    st.html(
        f'<div class="tray"><h1>Gold and silver rates, made simple</h1>'
        f'<p class="when">{when}</p><div class="rates">{"".join(rates)}</div></div>'
    )
    st.caption(
        f"World market price plus {IMPORT_DUTY_PERCENT}% import duty, before GST. A shop's rate "
        "may differ. [Metal prices by MetalCharts](https://metalcharts.org)"
    )


def show_range(trend, rate):
    """A bar that shows where today's rate sits between the lowest and highest."""
    low, high = min(trend.lowest, rate), max(trend.highest, rate)
    place = float((rate - low) / (high - low) * 100) if high > low else 50
    # Near an end, the label grows inwards so that it stays on the screen.
    shift = "left:-6px" if place < 15 else "right:-6px" if place > 85 else "left:-14px"
    st.html(
        f'<div class="range"><div class="track"><div class="today" style="left:{place:.1f}%">'
        f'<span style="{shift}">Today</span></div></div><div class="ends">'
        f"<div><small>Lowest</small>{rupees(low)}</div>"
        f"<div><small>Highest</small>{rupees(high)}</div></div></div>"
    )


def show_rate():
    left, right = st.columns(2)
    name = left.segmented_control(
        "Metal", list(METALS), default="22K gold", required=True, key="rate_metal"
    )
    days = right.segmented_control(
        "Compare with the last",
        WINDOWS,
        default=30,
        required=True,
        format_func=lambda number: f"{number} days",
    )
    found = estimated_rates(METALS[name])
    if found is None:
        st.info("No rate has been saved yet. Please come back later.")
        return
    rate, _, today, history = found
    trend = calculate_trend(rate, today, history, days)
    if trend is None:
        st.info("There are no earlier rates to compare with yet.")
        return
    st.markdown(describe(trend))
    show_range(trend, rate)
    if not trend.is_complete:
        st.caption(f"We only have rates since {trend.first_day:%d %B %Y}, so this is shorter.")

    rows = [(day, past) for day, past in history if day >= trend.first_day] + [(today, rate)]
    st.markdown(f"**{name}: rate per gram each day**")
    st.altair_chart(price_chart(rows, trend.average), width="stretch")
    st.caption(
        f"The dashed line is the average, {rupees(trend.average)}. The rate has changed by "
        f"{trend.change_percent:+}% since {trend.first_day:%d %B}."
    )
    with st.expander("See every day's rate"):
        st.table(
            [
                {"Date": f"{day:%d %b %Y}", "Rate per gram": rupees(past)}
                for day, past in reversed(rows)
            ]
        )


def show_bill():
    st.markdown("Work out what you will really pay: metal, making charges and GST.")
    inputs, result = st.columns(2, gap="large")
    with inputs:
        name = st.segmented_control(
            "Metal", list(METALS), default="22K gold", required=True, key="bill_metal"
        )
        grams = st.number_input("Weight in grams", min_value=0.1, value=10.0, step=1.0)
        making_type = st.radio(
            "How does the shop charge for making?",
            ["% of metal price", "₹ per gram"],
            horizontal=True,
        )
        making = st.number_input(
            f"Making charges ({making_type})",
            min_value=0.0,
            value=0.0,
            step=1.0,
            help="This is the shop's fee for making the jewellery. Ask your jeweller for it.",
        )
        shop_rate = st.number_input(
            "Your jeweller's rate per gram, before GST (optional)",
            min_value=1.0,
            value=None,
            placeholder="Leave empty to use our estimate",
        )
    if shop_rate:
        rate = shop_rate
    else:
        found = estimated_rates(METALS[name])
        if found is None:
            result.info("No rate has been saved yet. Please enter your jeweller's rate.")
            return
        rate = found[0]

    percent, per_gram = (making, 0) if making_type.startswith("%") else (0, making)
    bill = calculate_final_cost(grams, rate, percent, per_gram)
    making_text = f"{making:g}% of metal" if percent else f"{grams:g} g × {rupees(making)}"
    lines = [
        (name, f"{grams:g} g × {rupees(rate)}", bill.metal),
        ("Making charges", making_text if making else "Not added yet", bill.making_charges),
        ("GST", f"{GST_PERCENT}% of metal and making", bill.gst),
    ]
    rows = "".join(
        f'<div class="line"><div>{part}<small>{detail}</small></div><div>{rupees(amount)}</div></div>'
        for part, detail, amount in lines
    )
    with result:
        st.html(
            f'<div class="bill"><h3>Your estimated bill</h3>{rows}'
            f'<div class="total"><span>Total</span><span>{rupees(bill.total)}</span></div></div>'
        )
        if not making:
            st.warning("Ask your jeweller for the making charges and add them, or the real bill will be higher.")
        st.caption("Always ask for a written bill and check for the BIS hallmark, the official purity mark.")


def show_news():
    st.markdown("News from the last 7 days that can move gold and silver prices.")
    news = load_news()
    if not news:
        st.info("We found no recent news that explains price changes.")
    for item in news:
        with st.container(border=True):
            show_source(item["title"], item["publisher"], item["published_at"], item["url"])
            st.markdown(plain(item["summary"]))
            st.caption(EFFECTS[item["effect"]])
    st.caption(
        "Summaries are written by AI from each article's title and short description, and can "
        "have mistakes. News is at least 12 hours old. "
        "[Powered by NewsData.io API](https://newsdata.io)"
    )


def show_answer(answer):
    st.markdown(plain(answer.text))
    for number, source in enumerate(answer.sources, start=1):
        show_source(
            source["title"], source["publisher"], source["published_at"], source["url"], f"{number}. "
        )


def show_chat():
    st.markdown("Ask in your own words. The assistant looks up the saved rates and news for you.")
    st.caption(
        "Please don't type personal details. Answers are written by Google's AI, which can make "
        "mistakes, and Google may use what you type to improve its products."
    )
    messages = st.session_state.setdefault("messages", [])  # (question, answer) pairs
    for question, answer in messages:
        with st.chat_message("user", avatar=":material/person:"):
            st.markdown(plain(question))
        with st.chat_message("assistant", avatar=":material/diamond:"):
            show_answer(answer)

    if len(messages) >= MAX_QUESTIONS:
        st.info("You've reached the question limit for this visit. Please come back later.")
        return
    question = st.chat_input("Ask about gold or silver", max_chars=500)
    if not messages and not question:
        for example in EXAMPLES:
            if st.button(example, icon=":material/chat:"):
                question = example
    if not question:
        return
    with st.chat_message("user", avatar=":material/person:"):
        st.markdown(plain(question))
    with st.chat_message("assistant", avatar=":material/diamond:"), st.spinner("Checking the saved rates and news..."):
        if "agent" not in st.session_state:
            [database_url] = read_settings("DATABASE_URL")
            st.session_state.agent = Agent(gemini_client(), Tools(database_url))
        try:
            answer = st.session_state.agent.ask(question)
        except GeminiError as error:
            print(f"Gemini error: {error}")  # for the owner, in the app's log
            st.warning("The assistant is busy right now. Please try again in a few minutes.")
            return
        messages.append((question, answer))
    st.rerun()


def show(section):
    """Show one part of the page. If it fails, the other parts still work."""
    try:
        section()
    except psycopg.Error as error:
        print(f"Database error: {type(error).__name__}")
        st.error("We can't reach the saved rates right now. Please try again in a few minutes.")
    except SystemExit as error:  # a key is missing
        print(error)
        st.error("This part of the website is not set up yet.")


st.set_page_config(page_title="Gold and silver rates, made simple", page_icon="🪙")
st.html(Path(__file__).with_name("style.css"))
show(show_header)
rate_tab, bill_tab, news_tab, chat_tab = st.tabs(["Rate", "Bill", "News", "Ask"])
with rate_tab:
    show(show_rate)
with bill_tab:
    show(show_bill)
with news_tab:
    show(show_news)
with chat_tab:
    show(show_chat)
st.divider()
st.caption("For information only. We don't predict prices or tell you to buy or sell.")
