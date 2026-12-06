"""Cheap rule-based language tagging. Returns None when Gemini should decide."""

import re

# Tags: en, hi_deva, hi_latn, hinglish, other_indic, other

# Common romanized-Hindi words. Their presence means "not plain English".
HINDI_ROMAN = {
    "hai", "hain", "nahi", "nahin", "nhi", "bahut", "bohot", "bhot", "acha", "accha", "achha",
    "kya", "kyu", "kyun", "mera", "meri", "mujhe", "aap", "apka", "apna", "karo", "kar", "karna",
    "raha", "rahi", "rahe", "tha", "thi", "ho", "hota", "hoti", "se", "ko", "ka", "ki", "ke",
    "ye", "yeh", "wo", "woh", "bhi", "aur", "lekin", "paisa", "paise", "kab", "kaise",
    "mein", "abhi", "bilkul", "bekar", "bakwas", "ghatiya", "kharab", "sahi", "theek",
    "jaldi", "wala", "wali", "diya", "liya", "gaya", "gayi", "chahiye", "sirf", "zyada",
}

ENGLISH = {
    "the", "is", "are", "was", "to", "and", "of", "it", "this", "that", "in", "for", "on", "not",
    "app", "good", "bad", "nice", "best", "worst", "great", "very", "my", "i", "you", "with",
    "but", "so", "can", "cant", "dont", "no", "please", "money", "order", "delivery", "update",
    "too", "have", "has", "be", "all", "after", "when", "why", "just", "about", "fix", "love",
    "useless", "excellent", "awesome", "slow", "worse", "better", "easy", "work", "works",
}


def _script_counts(text: str) -> dict[str, int]:
    counts = {"deva": 0, "indic": 0, "latin": 0, "other": 0}
    for ch in text:
        if not ch.isalpha():
            continue
        cp = ord(ch)
        if 0x0900 <= cp <= 0x097F:
            counts["deva"] += 1
        elif 0x0980 <= cp <= 0x0DFF:
            counts["indic"] += 1
        elif cp < 0x250:
            counts["latin"] += 1
        else:
            counts["other"] += 1
    return counts


def detect_script(text: str) -> str:
    """Dominant script: deva, indic, latin, other, or none."""
    counts = _script_counts(text)
    if sum(counts.values()) == 0:
        return "none"
    return max(counts, key=counts.get)


def tag_language(text: str) -> str | None:
    counts = _script_counts(text)
    total = sum(counts.values())
    if total == 0:
        return "other"  # emoji or digits only
    if counts["deva"] / total >= 0.5:
        return "hi_deva"
    if counts["indic"] / total >= 0.5:
        return "other_indic"
    if counts["latin"] / total < 0.5:
        return "other"
    words = re.findall(r"[a-z']+", text.lower())
    if not words:
        return None
    if any(w in HINDI_ROMAN for w in words) or counts["deva"] or counts["indic"]:
        return None  # hi_latn vs hinglish needs the LLM
    english_share = sum(w in ENGLISH for w in words) / len(words)
    return "en" if english_share >= 0.4 else None
