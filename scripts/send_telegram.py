import os
import sys
import requests

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")
API = f"https://api.telegram.org/bot{TOKEN}"

FILES = [
    ("output/Amazing_Animals_Coloring_Book.pdf", "Your new coloring book"),
]

def main():
    if not TOKEN or not CHAT_ID:
        raise RuntimeError("Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID secret")

    for path, caption in FILES:
        if not os.path.isfile(path):
            raise FileNotFoundError(f"Book PDF not found: {path}")

        with open(path, "rb") as document:
            response = requests.post(
                f"{API}/sendDocument",
                data={"chat_id": CHAT_ID, "caption": caption},
                files={"document": (os.path.basename(path), document, "application/pdf")},
                timeout=120,
            )

        if not response.ok or not response.json().get("ok"):
            raise RuntimeError(f"Telegram delivery failed: {response.status_code} {response.text[:1000]}")

        print(f"Sent {path} to Telegram successfully")

if __name__ == "__main__":
    main()
