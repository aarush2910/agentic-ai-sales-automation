"""Local interactive Gmail setup. Run from Backend. No credentials written to disk."""
import getpass
import os
import secrets
import warnings

import uvicorn

from gmail_check import gmail_settings


def main():
    address = input("Your personal Gmail sender address: ")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        cfg = gmail_settings(address, getpass.getpass("App Password (hidden): "))
    for name in type(cfg).model_fields:
        value = getattr(cfg, name)
        os.environ["SALES_SMTP_" + name.upper()] = (
            value.get_secret_value() if name == "password" else str(value)
        )
    os.environ.setdefault("SALES_JWT_KEY", secrets.token_hex(32))
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, getpass.GetPassWarning, EOFError, KeyboardInterrupt):
        raise SystemExit("Check terminal input and configuration.") from None
