"""Tests the agent with prepared Gemini replies, so no key or internet is needed."""

import json
from types import SimpleNamespace

import pytest

from agent import MAX_ROUNDS, NO_SAFE_ANSWER, Agent, find_unknown_amounts
from gemini import GeminiError


class Step:
    def __init__(self, **values):
        self.values = values

    def model_dump(self, **options):
        return self.values


def call(name, call_id="c1", **arguments):
    return Step(type="function_call", id=call_id, name=name, arguments=arguments)


def wants(*steps):
    return SimpleNamespace(steps=list(steps), output_text=None)


def says(text):
    step = Step(type="model_output", content=[{"type": "text", "text": text}])
    return SimpleNamespace(steps=[step], output_text=text)


class FakeGemini:
    """Gives the prepared replies in order and records what it was sent."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.sent = []
        self.interactions = self

    def create(self, **request):
        self.sent.append(request)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class FakeTools:
    def __init__(self):
        self.ran = []
        self.news_found = {}

    def run(self, name, arguments):
        self.ran.append((name, arguments))
        if name == "search_news":
            self.news_found.update({153: "duty article", 154: "rupee article"})
            return {"news": [{"id": 153}, {"id": 154}]}
        return {"rate_per_gram": "11352.44", "change_percent": "-1.26"}


def test_runs_the_tool_and_sends_back_the_result():
    thought = Step(type="thought", signature="abc")
    gemini = FakeGemini(
        wants(thought, call("get_current_price", metal="gold_22k")),
        says("22K gold is ₹11,352.44 per gram."),
    )
    tools = FakeTools()
    answer = Agent(gemini, tools).ask("What is the rate?")

    assert answer.text == "22K gold is ₹11,352.44 per gram."
    assert answer.tool_calls == tools.ran == [("get_current_price", {"metal": "gold_22k"})]
    # Gemini needs its own steps back unchanged, then the result with the matching id.
    question, sent_thought, sent_call, result = gemini.sent[1]["input"]
    assert question["content"][0]["text"] == "What is the rate?"
    assert sent_thought == thought.values
    assert sent_call["id"] == result["call_id"] == "c1"
    assert json.loads(result["result"][0]["text"])["rate_per_gram"] == "11352.44"
    assert gemini.sent[0]["store"] is False


def test_runs_two_tools_asked_for_together():
    gemini = FakeGemini(
        wants(call("calculate_trend", "a"), call("calculate_final_cost", "b")), says("Done.")
    )
    Agent(gemini, FakeTools()).ask("Wedding?")
    assert [step["call_id"] for step in gemini.sent[1]["input"][-2:]] == ["a", "b"]


def test_remembers_the_conversation():
    gemini = FakeGemini(says("Hello."), says("Yes."))
    agent = Agent(gemini, FakeTools())
    agent.ask("Hi")
    agent.ask("Really?")
    assert [step["type"] for step in gemini.sent[1]["input"]] == [
        "user_input",
        "model_output",
        "user_input",
    ]


def test_invented_price_is_corrected():
    gemini = FakeGemini(
        says("It is ₹9,999."),
        wants(call("get_current_price", metal="gold_22k")),
        says("It is ₹11,352."),
    )
    assert Agent(gemini, FakeTools()).ask("Rate?").text == "It is ₹11,352."
    assert "₹9,999" in gemini.sent[1]["input"][-1]["content"][0]["text"]


def test_repeated_invented_price_is_never_shown():
    gemini = FakeGemini(says("It is ₹9,999."), says("It is ₹9,999."), says("Hello."))
    agent = Agent(gemini, FakeTools())
    assert agent.ask("Rate?").text == NO_SAFE_ANSWER
    agent.ask("Hi")
    assert len(gemini.sent[2]["input"]) == 1  # the bad answer was forgotten


def test_stops_after_too_many_tool_calls():
    gemini = FakeGemini(*[wants(call("get_current_price"))] * MAX_ROUNDS)
    assert Agent(gemini, FakeTools()).ask("Rate?").text == NO_SAFE_ANSWER


def test_empty_answer_is_an_error():
    with pytest.raises(GeminiError):
        Agent(FakeGemini(says(" ")), FakeTools()).ask("Rate?")


@pytest.mark.parametrize("code, hint", [(429, "limit"), (400, "GEMINI_API_KEY"), (503, "503")])
def test_gemini_errors_are_explained_without_the_key(code, hint):
    error = Exception("bad key SECRET")
    error.status_code = code
    with pytest.raises(GeminiError, match=hint) as caught:
        Agent(FakeGemini(error), FakeTools()).ask("Rate?")
    assert "SECRET" not in str(caught.value)


STEPS = [
    {"type": "user_input", "content": [{"type": "text", "text": "My shop says ₹11,500 and 12%"}]},
    {"type": "function_result", "result": [{"type": "text", "text": '{"total": "130961.75"}'}]},
]


@pytest.mark.parametrize(
    "text, unknown",
    [
        ("The total is ₹1,30,961.75.", []),
        ("About ₹130,962, or Rs. 130961.8", []),  # correct rounding
        ("At ₹11,500 with 12% making", []),  # from the person
        ("10 grams of 22K on 23 December", []),  # not money
        ("It costs ₹1,30,000.", ["₹1,30,000"]),
        ("Gold is at $3,599", ["$3,599"]),
        ("Read https://fake.example/gold now", ["https://fake.example/gold"]),
        ("It will rise 8% to 140000 rupees", ["8%", "140000 rupees"]),
    ],
)
def test_find_unknown_amounts(text, unknown):
    assert find_unknown_amounts(text, STEPS) == unknown


@pytest.mark.parametrize(
    "said, shown, sources",
    [
        (
            "Rupee fell [154]. Duty rose [153, 154].",
            "Rupee fell [1]. Duty rose [2] [1].",
            ["rupee article", "duty article"],
        ),
        ("Rupee fell [154]. Made up [999].", "Rupee fell [1]. Made up.", ["rupee article"]),
        ("Rupee fell.", "Rupee fell.", ["duty article", "rupee article"]),  # forgot to say which
    ],
)
def test_news_sources_come_from_python(said, shown, sources):
    gemini = FakeGemini(wants(call("search_news", days=7)), says(said))
    answer = Agent(gemini, FakeTools()).ask("Why?")
    assert (answer.text, answer.sources) == (shown, sources)


def test_answers_without_news_have_no_sources():
    gemini = FakeGemini(
        wants(call("search_news", days=7)), says("Rupee fell [154]."), says("You're welcome.")
    )
    agent = Agent(gemini, FakeTools())
    agent.ask("Why?")
    assert agent.ask("Thanks").sources == []
