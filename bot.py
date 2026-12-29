import json
import os
import requests
from pathlib import Path

# --- Paramètres de filtrage ---
MIN_SAVINGS = 40        # Remise minimale en %
MIN_PRICE = 0.50         # Exclut les jeux gratuits (0.00 $) pour monétiser
MAX_PRICE = 50          # Prix maximal en $
MAX_POSTS_PER_RUN = 15   # Évite le spam au premier lancement
# IDs CheapShark courants : 1=Steam, 7=GOG, 11=Humble Store, 15=Fanatical, 25=Epic
STORE_IDS = "1,7,11,15,25"

SEEN_FILE = Path("seen_deals.json")
DISCORD_WEBHOOK_URL = os.getenv("DISCORD_WEBHOOK_URL")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")


def load_seen() -> list[str]:
    if not SEEN_FILE.exists():
        return []
    return json.loads(SEEN_FILE.read_text(encoding="utf-8"))


def save_seen(seen_ids: list[str]) -> None:
    # Garde les 500 derniers identifiants pour limiter la taille du fichier
    SEEN_FILE.write_text(json.dumps(seen_ids[-500:], indent=2), encoding="utf-8")


def fetch_deals() -> list[dict]:
    allowed_stores = set(STORE_IDS.split(","))
    url = "https://www.cheapshark.com/api/1.0/deals"
    headers = {
        "User-Agent": "GameDealsBot/1.0 (https://github.com/malikhslpch24-sudo/game-deals-bot)"
    }
    params = {
        "lowerPrice": MIN_PRICE,
        "upperPrice": MAX_PRICE,
        "sortBy": "Deal Rating",
        "pageSize": 60,
    }
    for attempt in range(3):
        try:
            resp = requests.get(url, headers=headers, params=params, timeout=30)
            if not resp.ok:
                print(f"Erreur CheapShark ({resp.status_code}) : {resp.text}")
                resp.raise_for_status()
            deals = resp.json()
            return [
                d for d in deals
                if d.get("storeID") in allowed_stores
                and float(d.get("savings", 0)) >= MIN_SAVINGS
                and float(d.get("salePrice", 0)) >= MIN_PRICE
            ]
        except requests.exceptions.Timeout:
            if attempt == 2:
                raise
            print(f"CheapShark trop lent, nouvelle tentative ({attempt + 2}/3)...")
            time.sleep(5)






def send_discord(deal: dict) -> None:
    if not DISCORD_WEBHOOK_URL:
        return
    savings = round(float(deal["savings"]))
    deal_url = f"https://www.cheapshark.com/redirect?dealID={deal['dealID']}"
    payload = {
        "embeds": [
            {
                "title": f"🔥 {deal['title']} (-{savings}%)",
                "url": deal_url,
                "color": 3066993,
                "fields": [
                    {"name": "Prix promo", "value": f"**{deal['salePrice']} $**", "inline": True},
                    {"name": "Prix normal", "value": f"~~{deal['normalPrice']} $~~", "inline": True},
                ],
                "thumbnail": {"url": deal.get("thumb", "")},
                "footer": {"text": "Bon plan PC • Lien affilié / redirection boutique"},
            }
        ]
    }
    requests.post(DISCORD_WEBHOOK_URL, json=payload, timeout=15).raise_for_status()


def send_telegram(deal: dict) -> None:
    if not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID):
        return
    savings = round(float(deal["savings"]))
    deal_url = f"https://www.cheapshark.com/redirect?dealID={deal['dealID']}"
    text = (
        f"🔥 *{deal['title']}* (-{savings}%)\n"
        f"💰 *{deal['salePrice']} $* (au lieu de {deal['normalPrice']} $)\n"
        f"👉 [Voir l'offre]({deal_url})"
    )
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    requests.post(
        url,
        json={"chat_id": TELEGRAM_CHAT_ID, "text": text, "parse_mode": "Markdown"},
        timeout=15,
    ).raise_for_status()


def main() -> None:
    seen = load_seen()
    seen_set = set(seen)
    new_deals = [d for d in fetch_deals() if d["dealID"] not in seen_set]

    posted = 0
    for deal in new_deals[:MAX_POSTS_PER_RUN]:
        send_discord(deal)
        send_telegram(deal)
        seen.append(deal["dealID"])
        posted += 1

    if posted > 0:
        save_seen(seen)
    print(f"{posted} nouvelle(s) promo(s) publiée(s).")


if __name__ == "__main__":
    main()
