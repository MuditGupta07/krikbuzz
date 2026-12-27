import re
import httpx

from app.config import get_settings

_LEET_MAP = str.maketrans(
    {
        "@": "a",
        "4": "a",
        "3": "e",
        "1": "i",
        "!": "i",
        "0": "o",
        "$": "s",
        "5": "s",
        "7": "t",
    }
)

# Word-boundary patterns for English + common Hinglish abuse/profanity/hate terms
_LOCAL_ABUSIVE_TERMS = (
    # English profanity / abuse
    r"fuck\w*",
    r"shit\w*",
    r"bitch\w*",
    r"bastard\w*",
    r"asshole\w*",
    r"dickhead\w*",
    r"motherfucker\w*",
    r"retard\w*",
    r"idiot",
    r"moron",
    r"slut\w*",
    r"whore\w*",
    r"cunt\w*",
    r"nigger\w*",
    r"faggot\w*",
    r"kill\s+yourself",
    r"kys",
    r"die\s+you",
    # Hinglish profanity / abuse
    r"bc",
    r"mc",
    r"bhenchod\w*",
    r"behenchod\w*",
    r"madarchod\w*",
    r"maderchod\w*",
    r"chutiya\w*",
    r"chutiye\w*",
    r"harami\w*",
    r"haramkhor\w*",
    r"gandu\w*",
    r"gaandu\w*",
    r"bhosdike\w*",
    r"bhosdi\w*",
    r"bsdk",
    r"lodu\w*",
    r"laude\w*",
    r"lawde\w*",
    r"randi\w*",
    r"kamina\w*",
    r"kamine\w*",
    r"kutta",
    r"kutte",
    r"saala",
    r"saale",
)

_LOCAL_ABUSE_RE = re.compile(
    r"\b(?:" + "|".join(_LOCAL_ABUSIVE_TERMS) + r")\b",
    re.IGNORECASE,
)


def _normalize_text(text: str) -> str:
    lowered = text.lower().translate(_LEET_MAP)
    # Remove punctuation separating letters inside obvious evasions like f.u.c.k
    collapsed_dots = re.sub(r"(?<=\w)[.\-_]+(?=\w)", "", lowered)
    # Collapse 3+ repeated characters (e.g., fuuuuuck -> fuuck, chuuutiya -> chuutiya)
    deduped = re.sub(r"(.)\1{2,}", r"\1\1", collapsed_dots)
    return re.sub(r"\s+", " ", deduped).strip()


def is_locally_abusive(text: str) -> bool:
    if not text:
        return False
    if _LOCAL_ABUSE_RE.search(text):
        return True
    normalized = _normalize_text(text)
    if _LOCAL_ABUSE_RE.search(normalized):
        return True
    # Also check single-char collapse for elongated forms like "fuuck" -> "fuck"
    single_collapsed = re.sub(r"(.)\1+", r"\1", normalized)
    return bool(_LOCAL_ABUSE_RE.search(single_collapsed))


async def _llm_moderation_check(text: str) -> bool:
    """
    Fast async LLM moderation check (2s timeout).
    Returns True if abusive, False if safe or if provider is unavailable (fail-open).
    """
    settings = get_settings()
    prompt = (
        "You are a cricket fan chat moderator. Classify whether the following message "
        "contains abuse, hate speech, harassment, threats, or profanity in English or Hinglish. "
        "Reply with ONLY one word: BLOCK or ALLOW.\n\n"
        f"Message: {text}"
    )

    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            if settings.GEMINI_API_KEY:
                for model in ("gemini-2.5-flash", "gemini-2.0-flash"):
                    url = (
                        "https://generativelanguage.googleapis.com/v1beta/models/"
                        f"{model}:generateContent?key={settings.GEMINI_API_KEY}"
                    )
                    resp = await client.post(
                        url,
                        json={
                            "contents": [{"parts": [{"text": prompt}]}],
                            "generationConfig": {"temperature": 0, "maxOutputTokens": 8},
                        },
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        verdict = (
                            data.get("candidates", [{}])[0]
                            .get("content", {})
                            .get("parts", [{}])[0]
                            .get("text", "")
                            .strip()
                            .upper()
                        )
                        return verdict.startswith("BLOCK")
                return False

            if settings.GROQ_API_KEY:
                resp = await client.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
                    json={
                        "model": "openai/gpt-oss-20b",
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0,
                        "max_tokens": 16,
                    },
                )
                if resp.status_code == 200:
                    data = resp.json()
                    verdict = (
                        data.get("choices", [{}])[0]
                        .get("message", {})
                        .get("content", "")
                        .strip()
                        .upper()
                    )
                    return verdict.startswith("BLOCK")
                return False
    except Exception:
        # Fail-open on timeout / 429 / network errors so chat stays responsive
        return False

    return False


async def check_moderation(text: str) -> tuple[bool, str | None]:
    """Returns (is_allowed, rejection_reason)."""
    if is_locally_abusive(text):
        return False, "Message blocked by moderation filter"

    settings = get_settings()
    if settings.GEMINI_API_KEY or settings.GROQ_API_KEY:
        if await _llm_moderation_check(text):
            return False, "Message blocked by moderation filter"

    return True, None
