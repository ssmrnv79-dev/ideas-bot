import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
LLM_API_KEY = os.getenv("LLM_API_KEY")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")

BASE_DIR = Path(__file__).parent
PROMPTS_DIR = BASE_DIR / "prompts"
KB_DIR = BASE_DIR / "knowledge_base"


def load_prompt(name: str) -> str:
    return (PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8")


SYSTEM_PROMPT = load_prompt("system_prompt")

NICHES = {
    "финансы": "Финансы",
    "бьюти": "Бьюти",
    "еда": "Еда",
    "образование": "Образование",
    "услуги": "Услуги",
}

PLATFORMS = {
    "telegram": "Telegram",
    "instagram": "Instagram",
    "vk": "VK",
    "linkedin": "LinkedIn",
}

SEGMENTS = {
    "новички": "Новички",
    "практики": "Практики",
    "скептики": "Скептики",
}

RUBRICS = {
    "образовательный": "Образовательный",
    "кейс": "Кейсы и результаты",
    "инструменты": "Разбор инструментов",
    "новости": "Новости и тренды",
    "провокация": "Вопросы и провокации",
    "личное": "Закулисье и личное",
    "реклама": "Реклама и партнёрство",
}