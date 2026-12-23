import json
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent


def load_config() -> dict:
    load_dotenv(BASE_DIR / ".env")
    try:
        config = json.loads((BASE_DIR / "config.json").read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise SystemExit("Создайте config.json из config.example.json.") from None
    except (OSError, ValueError):
        raise SystemExit("Не удалось прочитать config.json.") from None

    if not isinstance(config, dict):
        raise SystemExit("config.json должен содержать объект JSON.")
    manager_ids = config.get("manager_users", [])
    if not isinstance(manager_ids, list) or any(
        type(user_id) is not int or user_id <= 0 for user_id in manager_ids
    ):
        raise SystemExit("В manager_users укажите числовые Telegram ID менеджеров.")
    return config


def bot_token(name: str, *, required: bool = True) -> str:
    token = os.getenv(name, "").strip()
    if not token and required:
        raise SystemExit(f"Укажите {name} в .env.")
    return token
