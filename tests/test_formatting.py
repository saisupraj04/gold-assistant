import pytest

from formatting import rupees, use_indian_commas


@pytest.mark.parametrize(
    "amount, text",
    [
        ("5", "₹5.00"),
        ("999.999", "₹1,000.00"),
        ("11352.44", "₹11,352.44"),
        ("130961.75", "₹1,30,961.75"),
        ("12345678.9", "₹1,23,45,678.90"),
    ],
)
def test_rupees(amount, text):
    assert rupees(amount) == text


def test_use_indian_commas():
    text = "It is ₹131,226.84, or ₹ 1300000, not $130,000. ₹11,352."
    assert use_indian_commas(text) == "It is ₹1,31,226.84, or ₹13,00,000, not $130,000. ₹11,352."
