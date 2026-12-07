import os
import time
import threading
import secrets
import requests
from flask import Flask, request, jsonify, send_from_directory

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID", "").strip()
SITE_URL = os.getenv("SITE_URL", "").strip()
PORT = int(os.getenv("PORT", "8080"))

app = Flask(__name__, static_folder=".", static_url_path="")
API = f"https://api.telegram.org/bot{BOT_TOKEN}"

def telegram(method, payload=None, timeout=35):
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN не настроен")
    r = requests.post(f"{API}/{method}", json=payload or {}, timeout=timeout)
    r.raise_for_status()
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(data.get("description", "Ошибка Telegram API"))
    return data["result"]

def notify_admin(text):
    if not ADMIN_CHAT_ID:
        raise RuntimeError("ADMIN_CHAT_ID не настроен")
    telegram("sendMessage", {"chat_id": ADMIN_CHAT_ID, "text": text})

@app.get("/")
def home():
    return send_from_directory(".", "index.html")

@app.post("/api/order")
def create_order():
    data = request.get_json(silent=True) or {}
    game = str(data.get("game", "")).strip()[:60]
    package = str(data.get("package", "")).strip()[:60]
    player_id = str(data.get("player_id", "")).strip()[:80]
    server_id = str(data.get("server_id", "")).strip()[:30]

    allowed = {
        "PUBG MOBILE", "FREE FIRE", "MOBILE LEGENDS", "GENSHIN IMPACT"
    }
    if game not in allowed or not package or not player_id:
        return jsonify(error="Проверь игру, пакет и игровой ID"), 400
    if game == "MOBILE LEGENDS" and not server_id:
        return jsonify(error="Для Mobile Legends нужен Server ID"), 400

    order_id = "DUS-" + secrets.token_hex(4).upper()
    message = (
        "НОВАЯ ЗАЯВКА Donat.US.SHOP\n"
        f"Номер: {order_id}\n"
        f"Игра: {game}\n"
        f"Пакет: {package}\n"
        f"Игровой ID: {player_id}\n"
        + (f"Server ID: {server_id}\n" if server_id else "")
        + "Цена: уточняется\nСтатус: ожидает проверки администратора"
    )
    try:
        notify_admin(message)
    except Exception as exc:
        app.logger.exception("Не удалось уведомить Telegram")
        return jsonify(error="Сервер не смог отправить заявку в Telegram. Проверь настройки бота."), 503

    return jsonify(ok=True, order_id=order_id)

def handle_update(update):
    msg = update.get("message") or update.get("edited_message")
    if not msg or not msg.get("text"):
        return
    chat_id = msg["chat"]["id"]
    text = msg["text"].strip()
    if text.startswith("/start"):
        reply = (
            "Добро пожаловать в Donat.US.SHOP!\\n"
            "Заявку можно оформить на сайте.\\n"
            + (f"Сайт: {SITE_URL}" if SITE_URL else "Сайт пока доступен только на устройстве, где запущен сервер.")
            + "\\nКоманды: /catalog, /help"
        )
    elif text.startswith("/catalog"):
        reply = "Игры: PUBG MOBILE, FREE FIRE, MOBILE LEGENDS, GENSHIN IMPACT. Оформление заявок — на сайте."
        if SITE_URL:
            reply += "\\n" + SITE_URL
    elif text.startswith("/help"):
        reply = "Помощь Donat.US.SHOP: отправь /start. Никогда не отправляй пароль от игрового аккаунта."
    else:
        reply = "Я бот Donat.US.SHOP. Напиши /start, чтобы увидеть информацию о магазине."
    telegram("sendMessage", {"chat_id": chat_id, "text": reply})

def polling():
    offset = None
    while True:
        try:
            params = {"timeout": 25}
            if offset is not None:
                params["offset"] = offset
            r = requests.get(f"{API}/getUpdates", params=params, timeout=35)
            r.raise_for_status()
            payload = r.json()
            if not payload.get("ok"):
                time.sleep(4)
                continue
            for update in payload.get("result", []):
                offset = update["update_id"] + 1
                try:
                    handle_update(update)
                except Exception:
                    app.logger.exception("Ошибка обработки сообщения Telegram")
        except Exception:
            app.logger.exception("Ошибка Telegram polling")
            time.sleep(5)

if __name__ == "__main__":
    if not BOT_TOKEN:
        raise SystemExit("Сначала настрой BOT_TOKEN в переменных окружения.")
    if not ADMIN_CHAT_ID:
        raise SystemExit("Сначала настрой ADMIN_CHAT_ID в переменных окружения.")
    threading.Thread(target=polling, daemon=True).start()
    print(f"Donat.US.SHOP запущен: http://127.0.0.1:{PORT}")
    app.run(host="0.0.0.0", port=PORT, debug=False, use_reloader=False)
