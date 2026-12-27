import logging
import re
import httpx

from app.config import get_settings

logger = logging.getLogger("krikbuzz.moderation")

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

# Strict word-boundary patterns (avoid false positives like "Shitij", "lauded", "class", "pass")
_LOCAL_ABUSIVE_TERMS = (
    # English profanity / abuse
    r"fuck(?:ing|er|ers|ed|s|off)?",
    r"motherfuck(?:er|ers|ing)?",
    r"shit(?:s|ty|head|hole|ting)?",
    r"bullshit",
    r"bitch(?:es|y|ing)?",
    r"bastard(?:s)?",
    r"asshole(?:s)?",
    r"dickhead(?:s)?",
    r"retard(?:ed|s)?",
    r"idiot(?:s)?",
    r"moron(?:s)?",
    r"slut(?:s|ty)?",
    r"whore(?:s)?",
    r"cunt(?:s)?",
    r"nigger(?:s)?",
    r"faggot(?:s)?",
    r"kill\s+yourself",
    r"kys",
    r"die\s+you",
    # Hinglish profanity / abuse (strict boundaries; "mc" handled separately to allow "MC Dhoni")
    r"bc",
    r"bhenchod(?:o|on)?",
    r"behenchod(?:o|on)?",
    r"madarchod(?:o|on)?",
    r"maderchod(?:o|on)?",
    r"chutiya(?:pa|pe|s)?",
    r"chutiye",
    r"harami(?:yo|pan)?",
    r"haramkhor",
    r"gandu(?:s)?",
    r"gaandu(?:s)?",
    r"bhosdike",
    r"bhosdi(?:ke|wala|wale)?",
    r"bsdk",
    r"lodu(?:s)?",
    r"laude",
    r"lauda",
    r"lawde",
    r"lawda",
    r"randi(?:khana|baz)?",
    r"kamina",
    r"kamine",
    r"kutta",
    r"kutte",
    r"saala",
    r"saale",
)

_LOCAL_ABUSE_RE = re.compile(
    r"\b(?:" + "|".join(_LOCAL_ABUSIVE_TERMS) + r")\b",
    re.IGNORECASE,
)

# Match standalone "mc" ONLY when not followed by a proper name / title like "MC Dhoni" or "MC Donald"
_MC_ABUSE_RE = re.compile(
    r"\bmc\b(?!\s+(?:dhoni|donald|donalds|gregor|kay|carty|cullum|coy|allen)\b)",
    re.IGNORECASE,
)

# Severe slurs checked against whitespace-collapsed short fragments (catches "f u c k", "chu tiya")
_SPACED_SLUR_PATTERNS = (
    "fuck",
    "motherfucker",
    "bitch",
    "asshole",
    "nigger",
    "faggot",
    "chutiya",
    "chutiye",
    "bhenchod",
    "behenchod",
    "madarchod",
    "bhosdike",
    "bsdk",
    "gaandu",
    "gandu",
    "harami",
    "haramkhor",
    "randi",
)

# Devanagari (Hindi-script) abuse terms
_DEVANAGARI_ABUSE_TERMS = (
    "चूतिया",
    "चुतिया",
    "चूतिए",
    "भोसड़ीके",
    "भोसडीके",
    "भोसडी",
    "मादरचोद",
    "बहनचोद",
    "हरामी",
    "हरामखोर",
    "गांडू",
    "रंडी",
    "कमीना",
    "कमीने",
    "कुत्ता",
    "कुत्ते",
    "साला",
    "साले",
    "लौड़े",
    "लोड़े",
)


def _normalize_text(text: str) -> str:
    lowered = text.lower().translate(_LEET_MAP)
    # Remove punctuation separating letters inside evasions like f.u.c.k
    collapsed_dots = re.sub(r"(?<=\w)[.\-_]+(?=\w)", "", lowered)
    # Collapse 3+ repeated characters (e.g., fuuuuuck -> fuuck)
    deduped = re.sub(r"(.)\1{2,}", r"\1\1", collapsed_dots)
    return re.sub(r"\s+", " ", deduped).strip()


def _has_spaced_slur(normalized: str) -> bool:
    tokens = re.findall(r"[a-z]+", normalized)
    if len(tokens) < 2:
        return False
    # Check sliding windows of 2..6 consecutive short fragments joined together
    n = len(tokens)
    for start in range(n):
        if len(tokens[start]) > 4:
            continue
        joined = tokens[start]
        for end in range(start + 1, min(n, start + 6)):
            if len(tokens[end]) > 4:
                break
            joined += tokens[end]
            for slur in _SPACED_SLUR_PATTERNS:
                if joined == slur:
                    return True
    return False


def is_locally_abusive(text: str) -> bool:
    if not text:
        return False

    # 1. Devanagari check
    for term in _DEVANAGARI_ABUSE_TERMS:
        if term in text:
            return True

    # 2. Direct word-boundary check
    if _LOCAL_ABUSE_RE.search(text):
        return True
    if _MC_ABUSE_RE.search(text):
        # Allow capitalized initials like "MC <Name>" (e.g. "MC Dhoni")
        raw_match = _MC_ABUSE_RE.search(text)
        if raw_match:
            after = text[raw_match.end() :]
            if not re.match(r"\s+[A-Z][a-z]+", after):
                return True

    # 3. Leet / punctuation evasion check
    normalized = _normalize_text(text)
    if _LOCAL_ABUSE_RE.search(normalized):
        return True

    # 4. Single-char collapse for elongated spellings ("fuuck" -> "fuck")
    single_collapsed = re.sub(r"(.)\1+", r"\1", normalized)
    if _LOCAL_ABUSE_RE.search(single_collapsed):
        return True

    # 5. Spaced/fragmented slur check ("f u c k", "chu tiya")
    if _has_spaced_slur(normalized):
        return True

    return False


async def _llm_moderation_check(text: str) -> bool:
    """
    Fast async LLM moderation check (2s timeout).
    Returns True if abusive, False if safe or if provider is unavailable (fail-open).
    """
    settings = get_settings()
    prompt = (
        "You are a cricket fan chat moderator. Classify whether the following message "
        "contains abuse, hate speech, harassment, threats, or profanity in English, Hinglish, or Hindi. "
        "Benign names like Shitij or words like lauded are SAFE. "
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
                            "generationConfig": {"temperature": 0, "maxOutputTokens": 16},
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
                    logger.warning(
                        "Gemini moderation (%s) returned HTTP %s: %s",
                        model,
                        resp.status_code,
                        resp.text[:200],
                    )
                return False

            if settings.GROQ_API_KEY:
                resp = await client.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
                    json={
                        "model": "openai/gpt-oss-20b",
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0,
                        "reasoning_effort": "low",
                        "max_completion_tokens": 256,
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
                logger.warning(
                    "Groq moderation returned HTTP %s: %s",
                    resp.status_code,
                    resp.text[:200],
                )
                return False
    except Exception as exc:
        logger.warning("LLM moderation check failed (failing open): %s", exc)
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
