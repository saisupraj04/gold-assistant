"""Chat with the assistant in the terminal.

python chat.py                  start a chat
python chat.py --check-tools    ask test questions and check that the right tools are used
"""

import argparse
import sys
import time

import psycopg
from google import genai

from agent import Agent
from gemini import GeminiError
from settings import read_settings
from tools import INDIA, Tools

FAILURES = (GeminiError, psycopg.Error)

# Each question, and the tools it needs. The AI may also use others.
TOOL_CHECKS = [
    ("What is today's 22K gold rate?", {"get_current_price"}),
    ("What was the silver rate on each of the last 5 days?", {"get_price_history"}),
    ("Is 24K gold expensive right now compared with last month?", {"calculate_trend"}),
    ("How much will a 10 gram 22K chain cost with 12% making charges?", {"calculate_final_cost"}),
    ("My jeweller says ₹11,500 a gram for 22K. What is the bill for 8 grams?", {"calculate_final_cost"}),
    ("I need 20 g for a wedding in March. What should I think about?", {"calculate_trend"}),
    ("Why has the gold price moved this week?", {"calculate_trend", "search_news"}),
    ("Is there any news about the rupee that could affect gold?", {"search_news"}),
    ("Who won the cricket match yesterday?", set()),
]


def explain(error):
    """Turn an error into a plain message that never shows a key."""
    if isinstance(error, psycopg.Error):
        return f"The database failed ({type(error).__name__}). Check DATABASE_URL."
    return str(error)


def print_answer(answer):
    print(f"\n{answer.text}\n")
    for number, source in enumerate(answer.sources, start=1):
        print(f"[{number}] {source['title']}")
        print(f"    {source['publisher']}, {source['published_at'].astimezone(INDIA):%d %b %Y}")
        print(f"    {source['url']}\n")


def chat(client, tools):
    agent = Agent(client, tools)
    print("Ask about gold or silver prices. Please don't type personal details.")
    print("Prices by MetalCharts (https://metalcharts.org).")
    print("News search powered by NewsData.io API (https://newsdata.io).")
    print("Press Enter on an empty line to stop.\n")
    while question := input("You: ").strip():
        try:
            print_answer(agent.ask(question))
        except FAILURES as error:
            print(f"Error: {explain(error)}\n")


def check_tools(client, tools):
    passed = 0
    for number, (question, needed) in enumerate(TOOL_CHECKS, start=1):
        if number > 1:
            time.sleep(12)  # stay under the free limit of requests per minute
        print(f"{number}. {question}")
        try:
            answer = Agent(client, tools).ask(question)
        except FAILURES as error:
            sys.exit(f"Error: {explain(error)}")
        for name, arguments in answer.tool_calls:
            print(f"  [tool] {name} {arguments}")
        print_answer(answer)
        used = {name for name, _ in answer.tool_calls}
        correct = needed <= used if needed else not used
        passed += correct
        print("PASS\n" if correct else f"FAIL: expected {', '.join(needed) or 'no tools'}\n")
    print(f"{passed} of {len(TOOL_CHECKS)} passed")
    sys.exit(passed != len(TOOL_CHECKS))


def main():
    parser = argparse.ArgumentParser(description="Chat about gold and silver prices.")
    parser.add_argument("--check-tools", action="store_true", help="run the test questions")
    args = parser.parse_args()

    gemini_key, database_url = read_settings("GEMINI_API_KEY", "DATABASE_URL")
    client = genai.Client(api_key=gemini_key)
    (check_tools if args.check_tools else chat)(client, Tools(database_url))


if __name__ == "__main__":
    # Windows can use an older text encoding that has no ₹ sign.
    sys.stdout.reconfigure(encoding="utf-8")
    main()
