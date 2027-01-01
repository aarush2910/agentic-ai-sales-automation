"""Run from Backend. No network activity without the explicit --send flag."""
import argparse
import getpass
import re
import warnings

from app.services.smtp_delivery import DeliveryError, SMTPSettings, SMTPVerificationMailer


def gmail_settings(address: str, password: str) -> SMTPSettings:
    address = address.strip().lower()
    password = password.replace(" ", "")
    if not re.fullmatch(r"[a-z0-9.]+@gmail\.com", address):
        raise ValueError("Use a personal Gmail address")
    if not re.fullmatch(r"[A-Za-z0-9]{16}", password):
        raise ValueError("Invalid app password format")
    return SMTPSettings(host="smtp.gmail.com", port=587, mode="starttls",
                        username=address, password=password, sender=address,
                        frontend_origin="http://localhost:5173")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--send", action="store_true", help="Send one message to yourself")
    args = parser.parse_args(argv)
    if not args.send:
        gmail_settings("demo@gmail.com", "x" * 16)
        print("Configuration check passed. No login attempted or email sent.")
        return 0
    try:
        address = input("Your personal Gmail address: ")
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass("Google App Password (hidden): ")
        settings = gmail_settings(address, password)
        del password
        SMTPVerificationMailer(settings).send_self_test()
    except (getpass.GetPassWarning, EOFError, KeyboardInterrupt):
        print("Cancelled. Use an interactive terminal with hidden password input.")
        return 1
    except ValueError:
        print("Check your personal Gmail address and 16-character App Password.")
        return 1
    except DeliveryError:
        print("SMTP did not confirm success. Check Sent before retrying, then check App Password and port 587.")
        return 1
    print("Gmail SMTP accepted the message. Check Inbox, All Mail and Spam.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
