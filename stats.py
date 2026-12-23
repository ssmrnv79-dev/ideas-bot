from storage import get_stats


def format_stats() -> str:
    s = get_stats()
    if s["total"] == 0:
        return "Пока нет данных. Сгенерируйте заголовки и примите решение."

    lines = [
        "📊 Метрика",
        f"Всего заголовков: {s['total']}",
        f"Взято: {s['taken']} | Отклонено: {s['rejected']}",
        f"Доля взятых: {s['take_rate']}%",
        "",
        "По сегментам:",
    ]
    for name, d in s["by_segment"].items():
        rate = round(d["taken"] / d["total"] * 100, 1) if d["total"] else 0
        lines.append(f"  • {name}: {d['taken']}/{d['total']} ({rate}%)")
    lines.append("")
    lines.append("По рубрикам:")
    for name, d in s["by_rubric"].items():
        rate = round(d["taken"] / d["total"] * 100, 1) if d["total"] else 0
        lines.append(f"  • {name}: {d['taken']}/{d['total']} ({rate}%)")
    return "\n".join(lines)