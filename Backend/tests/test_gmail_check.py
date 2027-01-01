import smtplib
from unittest.mock import patch

import pytest
from gmail_check import gmail_settings, main


@pytest.fixture(autouse=True)
def transport():
    with patch("smtplib.SMTP") as factory, patch("smtplib.SMTP_SSL") as implicit:
        smtp = factory.return_value.__enter__.return_value
        smtp.send_message.return_value = {}
        yield factory, smtp
        implicit.assert_not_called()


def test_default_is_offline(transport):
    assert main([]) == 0
    transport[0].assert_not_called()


def test_send_self_only(transport, capsys):
    with patch("builtins.input", return_value="Demo@gmail.com"), patch(
        "getpass.getpass", return_value="abcd efgh ijkl mnop"
    ):
        assert main(["--send"]) == 0
    factory, smtp = transport
    factory.assert_called_once_with("smtp.gmail.com", 587, timeout=15)
    smtp.starttls.assert_called_once()
    smtp.login.assert_called_once_with("demo@gmail.com", "abcdefghijklmnop")
    smtp.send_message.assert_called_once()
    call = smtp.send_message.call_args
    assert call.kwargs["to_addrs"] == ["demo@gmail.com"]
    assert "abcdefghijklmnop" not in capsys.readouterr().out
    assert "verify-email" not in call.args[0].get_content()


@pytest.mark.parametrize("address", ["bad", "a@example.com", "a@gmail.com,b@gmail.com"])
def test_address(address):
    with pytest.raises(ValueError):
        gmail_settings(address, "x" * 16)


def test_invalid_password():
    with pytest.raises(ValueError):
        gmail_settings("demo@gmail.com", "short")


def test_auth_error(transport, capsys):
    transport[1].login.side_effect = smtplib.SMTPAuthenticationError(535, b"private")
    with patch("builtins.input", return_value="demo@gmail.com"), patch(
        "getpass.getpass", return_value="x" * 16
    ):
        assert main(["--send"]) == 1
    assert "private" not in capsys.readouterr().out
    transport[1].send_message.assert_not_called()
