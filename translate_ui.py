"""Translate the page's words and the spoken replies once, and save them in static/i18n.json.

The English text is the only source: data-t in index.html, the TEXT block of app.js, the sentences in
checks.py and the error messages in app.py.
The model sees all the phrases of a screen together, so short words like "Same" get the right sense.
Run after changing it: uv run --env-file .env python translate_ui.py
"""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import checks
import sarvam_api

STATIC = Path(__file__).parent / "static"
NAMES = {
    "hi-IN": "Hindi",
    "ta-IN": "Tamil",
    "te-IN": "Telugu",
    "kn-IN": "Kannada",
    "ml-IN": "Malayalam",
    "mr-IN": "Marathi",
    "bn-IN": "Bengali",
    "gu-IN": "Gujarati",
    "pa-IN": "Punjabi (Gurmukhi)",
    "od-IN": "Odia",
}
KEEP = {"days", "Form", "FIR", "CCTV", "PDF", "JPG", "PNG", "MB", "Sarvam", "AI"}
PROMPT = """Translate the words of a phone web page into {language}. The page helps vehicle owners in India
check whether a traffic fine (challan) sent to them is wrong. Use simple, polite, everyday {language} in its own
script, the way a helpful person speaks. Keep words people use anyway, such as challan, photo and number plate,
written in the {language} script. Keep the exact meaning. Buttons stay short.
Never leave an English word in English letters. Only {{days}}, Form 29, FIR, CCTV, PDF, JPG, PNG, MB and Sarvam AI stay
as they are.
Each value in your reply translates the English text that has the same key."""


def page_strings():
    """Return every English string the rider can see or hear, once each."""
    html = (STATIC / "index.html").read_text()
    script = (STATIC / "app.js").read_text().split("// TEXT START")[1].split("// TEXT END")[0]
    found = re.findall(r"data-t[^>]*>([^<]+)<", html) + re.findall(r'"([^"]+)"', script)
    server = "".join((STATIC.parent / name).read_text() for name in ("app.py", "sarvam_api.py"))
    found += re.findall(r'(?:HTTPException\(\d+, |RuntimeError\(|text = |else )"([^"]+ [^"]+)"', server)
    for table in (checks.WHY, checks.SAY, checks.ASK, checks.FIND):
        found += table.values()
    return [text for text in dict.fromkeys(found) if text not in ("bad", "wait", "good")]


def usable(text, words):
    """Return True if words are in an Indian script, without stray English, and kept the {days} slot."""
    english = set(re.findall(r"[A-Za-z]+", words)) - KEEP
    return (
        bool(re.search(r"[\u0900-\u0D7F]", words))
        and not english
        and ("{days}" in text) == ("{days}" in words)
    )


def translate_block(job):
    """Translate one block of strings and return (language, {English: translation})."""
    language, block = job
    keys = [f"text_{i}" for i in range(len(block))]
    schema = {
        "type": "object",
        "properties": {key: {"type": "string"} for key in keys},
        "required": keys,
        "additionalProperties": False,
    }
    request = PROMPT.format(language=NAMES[language]) + "\n\n" + json.dumps(dict(zip(keys, block)))
    reply = sarvam_api.ask_glm(request, schema)
    words = {text: reply.get(key, "").strip() for key, text in zip(keys, block)}
    # Keep only lines that really are in an Indian script. The rest are tried again on the next run.
    return language, {text: w for text, w in words.items() if usable(text, w)}


if __name__ == "__main__":
    strings = page_strings()
    target = STATIC / "i18n.json"
    old = json.loads(target.read_text()) if target.exists() else {}
    table = {
        code: {s: w for s, w in old.get(code, {}).items() if s in strings and usable(s, w)} for code in NAMES
    }
    jobs = []
    for code in NAMES:
        missing = [text for text in strings if text not in table[code]]
        jobs += [(code, missing[i : i + 30]) for i in range(0, len(missing), 30)]
    with ThreadPoolExecutor(6) as pool:
        for code, words in pool.map(translate_block, jobs):
            table[code].update(words)
    target.write_text(json.dumps(table, ensure_ascii=False, indent=1) + "\n")
    for code in NAMES:
        print(code, len(table[code]), "of", len(strings))
