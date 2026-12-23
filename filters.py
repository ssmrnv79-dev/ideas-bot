STOP_PHRASES = [
    "гарантированный доход",
    "гарантированная доходность",
    "100% прибыль",
    "100% доход",
    "безрисковый",
    "без риска",
    "точно вырастет",
    "обязательно принесёт",
]

FORBIDDEN_TOPICS = ["секс", "эротик", "интим", "порн", "18+"]


def validate_text(text: str) -> tuple[bool, str]:
    low = text.lower()
    for phrase in STOP_PHRASES:
        if phrase in low:
            return False, f"стоп-фраза: «{phrase}»"
    for topic in FORBIDDEN_TOPICS:
        if topic in low:
            return False, f"запрещённая тема: «{topic}»"
    return True, ""