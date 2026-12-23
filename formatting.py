"""Writes money the Indian way: ₹1,30,961.75 rather than ₹130,961.75."""

import re
from decimal import ROUND_HALF_UP, Decimal


def rupees(amount):
    amount = Decimal(amount).quantize(Decimal("0.01"), ROUND_HALF_UP)
    whole, paise = str(amount).split(".")
    return f"₹{_group(whole)}.{paise}"


def use_indian_commas(text):
    """Rewrite every rupee amount in some text, without changing its digits."""
    return re.sub(
        r"₹\s*(\d[\d,]*)(?=(\D|$))", lambda match: "₹" + _regroup(match[1]), text
    )


def _regroup(number):
    # A comma at the end belongs to the sentence, not to the number.
    digits = number.rstrip(",")
    return _group(digits.replace(",", "")) + number[len(digits) :]


def _group(whole):
    """The last three digits go together, then the rest in pairs."""
    start, end = whole[:-3], whole[-3:]
    pairs = re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", start)
    return f"{pairs},{end}" if start else end
