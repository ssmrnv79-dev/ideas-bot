import asyncio
import logging

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton,
)

from config import BOT_TOKEN, NICHES, SEGMENTS, RUBRICS, PLATFORMS
from llm import (
    generate_themes, generate_headlines, generate_one_headline, generate_post,
    generate_hashtags, adapt_post, generate_cta,
)
from filters import validate_text
from storage import (
    init_db, add_theme, get_themes, get_theme, mark_theme, used_themes_text,
    save_pending, get_pending, update_pending_headline, update_pending_post,
    log_decision, get_hashtags, get_cta,
)
from stats import format_stats

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())


class Flow(StatesGroup):
    niche = State()
    themes_segment = State()
    themes_rubric = State()
    themes_count = State()
    ideas_segment = State()
    ideas_rubric = State()
    ideas_count = State()
    hashtags_category = State()
    hashtags_platform = State()
    adapt_platform = State()
    cta_count = State()


def kb_dict(prefix: str, data: dict):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=name, callback_data=f"{prefix}:{key}")]
        for key, name in data.items()
    ])


def kb_segments(prefix: str):
    buttons = [[InlineKeyboardButton(text=name, callback_data=f"{prefix}:{key}")]
               for key, name in SEGMENTS.items()]
    buttons.append([InlineKeyboardButton(text="Все сегменты", callback_data=f"{prefix}:any")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def kb_rubrics(prefix: str):
    buttons = [[InlineKeyboardButton(text=name, callback_data=f"{prefix}:{key}")]
               for key, name in RUBRICS.items()]
    buttons.append([InlineKeyboardButton(text="Разные", callback_data=f"{prefix}:any")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def kb_count(prefix: str):
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=str(n), callback_data=f"{prefix}:{n}") for n in (3, 5, 7)
    ]])


def kb_decision(theme_id: int, idx: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Взять", callback_data=f"take:{theme_id}:{idx}"),
            InlineKeyboardButton(text="🔄 Перегенерировать", callback_data=f"regen:{theme_id}:{idx}"),
        ],
        [
            InlineKeyboardButton(text="❌ Отклонить", callback_data=f"rej:{theme_id}:{idx}"),
        ],
    ])


@dp.message(CommandStart())
async def start(msg: Message, state: FSMContext):
    await state.clear()
    await msg.answer(
        "Привет! Я нейроассистент для контента: идеи, заголовки, посты, хештеги, CTA.\n\n"
        "Команды:\n"
        "/themes — идеи тем (добор в банк)\n"
        "/ideas — заголовки + посты по темам\n"
        "/hashtags — подбор хештегов\n"
        "/adapt — адаптация поста под платформу\n"
        "/cta — призывы к действию\n"
        "/stats — метрика"
    )


# ---------- /themes ----------

@dp.message(Command("themes"))
async def themes_cmd(msg: Message, state: FSMContext):
    await state.clear()
    await msg.answer("Выберите нишу:", reply_markup=kb_dict("tniche", NICHES))
    await state.set_state(Flow.niche)


@dp.callback_query(F.data.startswith("tniche:"))
async def themes_niche(cb: CallbackQuery, state: FSMContext):
    niche = cb.data.split(":", 1)[1]
    await state.update_data(niche=niche)
    await cb.message.edit_text("Сегмент:", reply_markup=kb_segments("tseg"))
    await state.set_state(Flow.themes_segment)
    await cb.answer()


@dp.callback_query(F.data.startswith("tseg:"))
async def themes_segment(cb: CallbackQuery, state: FSMContext):
    key = cb.data.split(":", 1)[1]
    segment = None if key == "any" else SEGMENTS[key]
    await state.update_data(segment=segment)
    await cb.message.edit_text("Рубрика:", reply_markup=kb_rubrics("trub"))
    await state.set_state(Flow.themes_rubric)
    await cb.answer()


@dp.callback_query(F.data.startswith("trub:"))
async def themes_rubric(cb: CallbackQuery, state: FSMContext):
    key = cb.data.split(":", 1)[1]
    rubric = None if key == "any" else RUBRICS[key]
    await state.update_data(rubric=rubric)
    await cb.message.edit_text("Сколько тем?", reply_markup=kb_count("tcnt"))
    await state.set_state(Flow.themes_count)
    await cb.answer()


@dp.callback_query(F.data.startswith("tcnt:"))
async def themes_count(cb: CallbackQuery, state: FSMContext):
    n = int(cb.data.split(":", 1)[1])
    data = await state.get_data()
    niche = data.get("niche")
    segment = data.get("segment") or "Все сегменты"
    rubric = data.get("rubric") or "Разные"
    await cb.message.edit_text("Генерирую темы…")
    await cb.answer()
    try:
        raw = await generate_themes(n, niche, segment, rubric, used_themes_text())
    except Exception as e:
        await cb.message.answer(f"Ошибка LLM: {e}")
        await state.clear()
        return
    added = []
    for line in [l.strip() for l in raw.splitlines() if l.strip()]:
        ok, _ = validate_text(line)
        if not ok:
            continue
        theme = line.lstrip("0123456789. )").strip()
        if theme:
            added.append(add_theme(theme, niche, segment, rubric, "ИИ-добор"))
    if not added:
        await cb.message.answer("Не удалось добавить темы.")
    else:
        await cb.message.answer(
            "Добавлено в банк тем:\n\n" +
            "\n".join(f"• [{t['id']}] {t['theme']}" for t in added)
        )
    await state.clear()


# ---------- /ideas ----------

@dp.message(Command("ideas"))
async def ideas_cmd(msg: Message, state: FSMContext):
    await state.clear()
    await msg.answer("Выберите нишу:", reply_markup=kb_dict("iniche", NICHES))
    await state.set_state(Flow.niche)


@dp.callback_query(F.data.startswith("iniche:"))
async def ideas_niche(cb: CallbackQuery, state: FSMContext):
    niche = cb.data.split(":", 1)[1]
    await state.update_data(niche=niche)
    await cb.message.edit_text("Сегмент:", reply_markup=kb_segments("iseg"))
    await state.set_state(Flow.ideas_segment)
    await cb.answer()


@dp.callback_query(F.data.startswith("iseg:"))
async def ideas_segment(cb: CallbackQuery, state: FSMContext):
    key = cb.data.split(":", 1)[1]
    segment = None if key == "any" else SEGMENTS[key]
    await state.update_data(segment=segment)
    await cb.message.edit_text("Рубрика:", reply_markup=kb_rubrics("irub"))
    await state.set_state(Flow.ideas_rubric)
    await cb.answer()


@dp.callback_query(F.data.startswith("irub:"))
async def ideas_rubric(cb: CallbackQuery, state: FSMContext):
    key = cb.data.split(":", 1)[1]
    rubric = None if key == "any" else RUBRICS[key]
    await state.update_data(rubric=rubric)
    await cb.message.edit_text("Сколько заголовков?", reply_markup=kb_count("icnt"))
    await state.set_state(Flow.ideas_count)
    await cb.answer()


@dp.callback_query(F.data.startswith("icnt:"))
async def ideas_count(cb: CallbackQuery, state: FSMContext):
    n = int(cb.data.split(":", 1)[1])
    data = await state.get_data()
    niche = data.get("niche")
    segment = data.get("segment")
    rubric = data.get("rubric")
    themes = get_themes(niche=niche, segment=segment, rubric=rubric, status="new")
    if not themes:
        await cb.message.answer(
            "Нет новых тем под фильтр. Добавьте через /themes или снимите фильтр."
        )
        await state.clear()
        return
    theme = themes[0]
    await cb.message.edit_text(f"Тема: {theme['theme']}\nГенерирую заголовки…")
    await cb.answer()
    try:
        raw = await generate_headlines(
            n, theme["theme"], theme["niche"], theme["segment"], theme["rubric"]
        )
    except Exception as e:
        await cb.message.answer(f"Ошибка LLM: {e}")
        await state.clear()
        return
    headlines = []
    for line in [l.strip() for l in raw.splitlines() if l.strip()]:
        ok, _ = validate_text(line)
        if not ok:
            continue
        h = line.lstrip("0123456789. )").strip()
        if h:
            headlines.append(h)
    if not headlines:
        await cb.message.answer("Все заголовки отфильтрованы.")
        await state.clear()
        return
    await cb.message.answer(f"Тема: {theme['theme']}\n\nЗаголовки:")
    for idx, h in enumerate(headlines):
        save_pending(cb.from_user.id, theme["id"], idx, theme["theme"],
                     theme["segment"], theme["rubric"], h)
        await cb.message.answer(
            f"{idx + 1}. {h}",
            reply_markup=kb_decision(theme["id"], idx),
        )
    await state.clear()


# ---------- Перегенерация ----------

@dp.callback_query(F.data.startswith("regen:"))
async def on_regen(cb: CallbackQuery):
    _, theme_id_s, idx_s = cb.data.split(":")
    theme_id, idx = int(theme_id_s), int(idx_s)
    item = get_pending(cb.from_user.id, theme_id, idx)
    if not item:
        await cb.answer("Не найдено")
        return
    await cb.answer("Генерирую новый заголовок…")
    niche = (get_theme(theme_id) or {}).get("niche") or item["theme"]
    try:
        new_h = await generate_one_headline(
            item["theme"], niche, item["segment"],
            item["rubric"], exclude=item["headline"]
        )
    except Exception as e:
        await cb.message.answer(f"Ошибка LLM: {e}")
        return
    new_h = new_h.lstrip("0123456789. )\"").strip().strip('"')
    ok, reason = validate_text(new_h)
    if not ok:
        await cb.message.answer(f"Отфильтрован ({reason}).")
        return
    update_pending_headline(cb.from_user.id, theme_id, idx, new_h)
    await cb.message.edit_text(
        f"{idx + 1}. {new_h}",
        reply_markup=kb_decision(theme_id, idx),
    )


# ---------- Взять / Отклонить ----------

@dp.callback_query(F.data.startswith("take:"))
async def on_take(cb: CallbackQuery):
    _, theme_id_s, idx_s = cb.data.split(":")
    theme_id, idx = int(theme_id_s), int(idx_s)
    item = get_pending(cb.from_user.id, theme_id, idx)
    if not item:
        await cb.answer("Уже обработано")
        return
    await cb.message.edit_reply_markup(reply_markup=None)
    await cb.answer("Генерирую пост…")
    niche = (get_theme(theme_id) or {}).get("niche") or item["theme"]
    try:
        post = await generate_post(
            item["theme"], item["headline"], niche,
            item["segment"], item["rubric"]
        )
    except Exception as e:
        await cb.message.answer(f"Ошибка: {e}")
        return
    update_pending_post(cb.from_user.id, theme_id, idx, post)
    log_decision(cb.from_user.id, theme_id, item["theme"], item["segment"],
                 item["rubric"], item["headline"], post, "taken")
    mark_theme(theme_id, "taken")
    await cb.message.answer(
        f"✅ Взято\n\nЗаголовок:\n{item['headline']}\n\nПост:\n\n{post}"
    )


@dp.callback_query(F.data.startswith("rej:"))
async def on_reject(cb: CallbackQuery):
    _, theme_id_s, idx_s = cb.data.split(":")
    theme_id, idx = int(theme_id_s), int(idx_s)
    item = get_pending(cb.from_user.id, theme_id, idx)
    if not item:
        await cb.answer("Уже обработано")
        return
    await cb.message.edit_reply_markup(reply_markup=None)
    log_decision(cb.from_user.id, theme_id, item["theme"], item["segment"],
                 item["rubric"], item["headline"], "", "rejected")
    await cb.answer("Отклонено")


# ---------- /hashtags ----------

@dp.message(Command("hashtags"))
async def hashtags_cmd(msg: Message, state: FSMContext):
    await state.clear()
    await msg.answer("Категория:", reply_markup=kb_dict("hcat", NICHES))
    await state.set_state(Flow.hashtags_category)


@dp.callback_query(F.data.startswith("hcat:"))
async def hashtags_category(cb: CallbackQuery, state: FSMContext):
    category = cb.data.split(":", 1)[1]
    await state.update_data(category=category)
    await cb.message.edit_text("Платформа:", reply_markup=kb_dict("hplat", PLATFORMS))
    await state.set_state(Flow.hashtags_platform)
    await cb.answer()


@dp.callback_query(F.data.startswith("hplat:"))
async def hashtags_platform(cb: CallbackQuery, state: FSMContext):
    platform = cb.data.split(":", 1)[1]
    data = await state.get_data()
    category = data.get("category")
    base = get_hashtags(platform=platform, category=category)
    await cb.message.edit_text("Подбираю хештеги…")
    await cb.answer()
    try:
        raw = await generate_hashtags(category, platform, base)
    except Exception as e:
        await cb.message.answer(f"Ошибка: {e}")
        await state.clear()
        return
    ok, reason = validate_text(raw)
    if not ok:
        await cb.message.answer(f"Отфильтровано: {reason}")
    else:
        await cb.message.answer(raw)
    await state.clear()


# ---------- /adapt ----------

@dp.message(Command("adapt"))
async def adapt_cmd(msg: Message, state: FSMContext):
    await state.clear()
    await msg.answer("Пришлите текст поста, который нужно адаптировать.")
    await state.set_state(Flow.adapt_platform)


@dp.message(Flow.adapt_platform)
async def adapt_receive(msg: Message, state: FSMContext):
    post = msg.text or ""
    await state.update_data(post=post)
    await msg.answer("Платформа:", reply_markup=kb_dict("aplat", PLATFORMS))


@dp.callback_query(F.data.startswith("aplat:"))
async def adapt_platform(cb: CallbackQuery, state: FSMContext):
    platform = cb.data.split(":", 1)[1]
    data = await state.get_data()
    post = data.get("post", "")
    await cb.message.edit_text("Адаптирую…")
    await cb.answer()
    try:
        adapted = await adapt_post(post, platform)
    except Exception as e:
        await cb.message.answer(f"Ошибка: {e}")
        await state.clear()
        return
    await cb.message.answer(adapted)
    await state.clear()


# ---------- /cta ----------

@dp.message(Command("cta"))
async def cta_cmd(msg: Message, state: FSMContext):
    await state.clear()
    await msg.answer("Ниша:", reply_markup=kb_dict("cniche", NICHES))
    await state.set_state(Flow.cta_count)


@dp.callback_query(F.data.startswith("cniche:"))
async def cta_niche(cb: CallbackQuery, state: FSMContext):
    niche = cb.data.split(":", 1)[1]
    await state.update_data(niche=niche)
    base = get_cta()
    await cb.message.edit_text("Генерирую CTA…")
    await cb.answer()
    try:
        raw = await generate_cta(5, niche)
    except Exception as e:
        await cb.message.answer(f"Ошибка: {e}")
        await state.clear()
        return
    text = raw
    if base:
        text += "\n\nИз банка:\n" + "\n".join(f"• {c}" for c in base[:5])
    await cb.message.answer(text)
    await state.clear()


# ---------- /stats ----------

@dp.message(Command("stats"))
async def stats_cmd(msg: Message):
    await msg.answer(format_stats())


async def main():
    init_db()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())