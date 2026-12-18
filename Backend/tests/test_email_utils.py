import pytest

from app.utils.email import normalize_email


@pytest.mark.parametrize(
    "email, expected",
    [
        ("ABC@gmail.com", "abc@gmail.com"),
        ("  abc@gmail.com  ", "abc@gmail.com"),
        ("ABC@GMAIL.COM", "abc@gmail.com"),
        ("abc@gmail.com", "abc@gmail.com"),
        ("  AbC@Gmail.Com ", "abc@gmail.com"),
    ],
)
def test_normalize_email(email: str, expected: str):
    assert normalize_email(email) == expected