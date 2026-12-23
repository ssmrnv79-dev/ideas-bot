from openai import AsyncOpenAI
from config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL, SYSTEM_PROMPT

client = AsyncOpenAI(api_key=LLM_API_KEY, base_url=LLM_BASE_URL)


async def _chat(user: str, temperature: float = 0.8) -> str:
    resp = await client.chat.completions.create(
        model=LLM_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user},
        ],
        temperature=temperature,
    )
    return resp.choices[0].message.content.strip()


async def generate_themes(n: int, niche: str, segment: str, rubric: str,
                          used: str) -> str:
    return await _chat(
        f"Сценарий: идея поста. Сгенерируй {n} тем. Ниша: {niche}. "
        f"Сегмент: {segment}. Рубрика: {rubric}. "
        f"Уже использованные темы: {used}."
    )


async def generate_headlines(n: int, theme: str, niche: str,
                             segment: str, rubric: str) -> str:
    return await _chat(
        f"Сценарий: заголовки. Тема: {theme}. Ниша: {niche}. "
        f"Сегмент: {segment}. Рубрика: {rubric}. Сгенерируй {n} заголовков."
    )


async def generate_one_headline(theme: str, niche: str, segment: str,
                                rubric: str, exclude: str = "") -> str:
    return await _chat(
        f"Сценарий: заголовки. Тема: {theme}. Ниша: {niche}. Сегмент: {segment}. "
        f"Рубрика: {rubric}. Сгенерируй 1 новый заголовок, не похожий на: "
        f"{exclude or 'нет'}. Верни только заголовок, без нумерации.",
        temperature=0.9,
    )


async def generate_post(theme: str, headline: str, niche: str,
                        segment: str, rubric: str) -> str:
    return await _chat(
        f"Сценарий: черновик текста. Тема: {theme}. Заголовок: {headline}. "
        f"Ниша: {niche}. Сегмент: {segment}. Рубрика: {rubric}. "
        f"Напиши пост по шаблону «проблема → решение → призыв», 800–1500 знаков.",
        temperature=0.7,
    )


async def generate_hashtags(category: str, platform: str, base: list[str]) -> str:
    base_text = ", ".join(base) if base else "нет"
    return await _chat(
        f"Сценарий: подбор хештегов. Категория: {category}. Платформа: {platform}. "
        f"Банк хештегов: {base_text}. Предложи 10–15 релевантных хештегов."
    )


async def adapt_post(post: str, platform: str) -> str:
    return await _chat(
        f"Сценарий: адаптация под платформу. Платформа: {platform}. "
        f"Пост:\n{post}\n\nПерепиши под эту платформу, сохранив смысл."
    )


async def generate_cta(n: int, niche: str) -> str:
    return await _chat(
        f"Сценарий: заголовки и CTA. Ниша: {niche}. "
        f"Предложи {n} вариантов призывов к действию и вовлекающих вопросов."
    )