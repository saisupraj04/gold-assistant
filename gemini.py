"""Sends requests to Gemini and explains what went wrong when one fails."""

MODEL = "gemini-3.5-flash-lite"


class GeminiError(Exception):
    """Gemini did not give a usable answer."""


def ask_gemini(client, **request):
    try:
        return client.interactions.create(
            model=MODEL,
            store=False,  # ask Google not to keep the conversation for later retrieval
            **request,
        )
    except Exception as error:  # the library has no public name for these errors
        raise GeminiError(_explain(error)) from error


def _explain(error):
    """Say what went wrong in plain words, without repeating a message that may hold a key."""
    code = getattr(error, "status_code", None)
    if code == 429:
        return "The free Gemini limit is used up for now. Wait a minute, or try again tomorrow."
    if code in (400, 401, 403):
        return f"Gemini refused the request (error {code}). Check GEMINI_API_KEY."
    if code == 404:
        return f"Gemini has no model called {MODEL}. It may have been retired."
    return f"Could not get an answer from Gemini (error {code or type(error).__name__})."
