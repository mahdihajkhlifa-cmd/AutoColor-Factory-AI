import os
import requests

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
API = f"https://api.telegram.org/bot{TOKEN}" if TOKEN else ""

FILES = [
    ("output/Amazing_Animals_Coloring_Book.pdf", "Book 1 of 3: Amazing Animals Coloring Book"),
    ("output/Milo_and_Pips_Forest_Adventure.pdf", "Book 2 of 3: Milo and Pip's Forest Adventure — English coloring story"),
    ("output/Daily_Educational_Book.pdf", "Book 3 of 3: Daily Educational Book"),
]

def main():
    if not TOKEN or not CHAT_ID:
        raise RuntimeError("Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID GitHub secret")

    # Verify the bot token first so authentication problems are explicit.
    check = requests.get(f"{API}/getMe", timeout=30)
    try:
        check_data = check.json()
    except ValueError:
        raise RuntimeError(f"Telegram getMe returned HTTP {check.status_code}: {check.text[:500]}")
    if not check.ok or not check_data.get("ok"):
        raise RuntimeError(f"Telegram bot authentication failed: HTTP {check.status_code}: {check.text[:500]}")
    print("Telegram bot authenticated:", check_data.get("result", {}).get("username", "unknown"))

    for path, caption in FILES:
        if not os.path.isfile(path):
            raise FileNotFoundError(f"Expected PDF was not generated: {path}")
        with open(path, "rb") as document:
            response = requests.post(
                f"{API}/sendDocument",
                data={"chat_id": CHAT_ID, "caption": caption},
                files={"document": (os.path.basename(path), document, "application/pdf")},
                timeout=180,
            )
        try:
            result = response.json()
        except ValueError:
            raise RuntimeError(f"Telegram returned non-JSON response for {path}: HTTP {response.status_code}")
        if not response.ok or not result.get("ok"):
            raise RuntimeError(f"Telegram delivery failed for {path}: HTTP {response.status_code} {response.text[:1000]}")
        print("Sent successfully:", path)

if __name__ == "__main__":
    main()
