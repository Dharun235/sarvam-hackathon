"""Web server for the challan checker. Nothing the rider sends is saved.

Run: uv run --env-file .env uvicorn app:app
"""

import io
import json
import os
from collections import Counter
from datetime import datetime
from pathlib import Path
from threading import Lock
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader
from pypdf.errors import PyPdfError
from sarvamai.core.api_error import ApiError

import checks
import sarvam_api

MAX_BYTES = 6 * 1024 * 1024
MAX_PIXELS = 20_000_000  # The page sends at most 1800 x 1800.
PDF_PAGES = 2  # Document AI charges for every page.
IMAGES = {"image/jpeg": b"\xff\xd8\xff", "image/png": b"\x89PNG"}  # Type and the bytes it starts with.
DOCUMENTS = IMAGES | {"application/pdf": b"%PDF"}
INDIA = ZoneInfo("Asia/Kolkata")

# Rough highest cost of one request in rupees. Together they keep strangers from using up the Sarvam credit.
READ_COST, ANSWER_COST, SPEECH_COST, COST_PER_LETTER_CHARACTER = 4, 0.5, 1, 0.002
DAILY_RUPEES = float(os.environ.get("DAILY_RUPEES", "150"))
PERSON_RUPEES = float(os.environ.get("PERSON_RUPEES", "40"))
WORDS = json.loads((Path(__file__).parent / "static" / "i18n.json").read_text())

app = FastAPI(title="Challan checker")
spent = Counter()  # Rupees by (day, visitor) and (day, "all"). Kept in memory, so a restart clears it.
spending = Lock()


def spend(rupees, request):
    """Count the cost of a request, or refuse it when today's limit is reached."""
    today = datetime.now(INDIA).date()
    person, everyone = (today, request.client.host), (today, "all")
    with spending:
        for old in [key for key in spent if key[0] != today]:
            del spent[old]
        if spent[everyone] + rupees > DAILY_RUPEES:
            raise HTTPException(429, "The free limit for today is used up. Please come back tomorrow.")
        if spent[person] + rupees > PERSON_RUPEES:
            raise HTTPException(429, "You have reached your limit for today. Please come back tomorrow.")
        spent[person] += rupees
        spent[everyone] += rupees


@app.exception_handler(ApiError)
def sarvam_failed(request, error):
    """Show the rider a plain message. The details go to the server log only."""
    print("Sarvam error", error.status_code, error.body)
    text = "Sarvam could not process this. Please try again."
    if error.status_code in (429, 503):
        text = "Sarvam is busy. Try again in a minute."
    return JSONResponse({"detail": text}, status_code=502)


@app.exception_handler(RuntimeError)
def reading_failed(request, error):
    return JSONResponse({"detail": str(error)}, status_code=422)


def load(upload, allowed):
    """Return an upload as (name, bytes, content type) after checking its type, size and pages."""
    if upload.content_type not in allowed:
        raise HTTPException(415, "Use a JPG or PNG photo. The challan can also be a PDF.")
    data = upload.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "That file is over 6 MB. Use a smaller one.")
    if not data.startswith(allowed[upload.content_type]):
        raise HTTPException(415, "This file could not be opened. Try another one.")
    if upload.content_type == "application/pdf":
        try:
            pages = len(PdfReader(io.BytesIO(data)).pages)
        except (PyPdfError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            raise HTTPException(415, "This file could not be opened. Try another one.") from None
        if pages > PDF_PAGES:
            raise HTTPException(413, "This PDF has too many pages. Send only the challan page.")
    else:
        try:
            with Image.open(io.BytesIO(data)) as image:
                if image.width * image.height > MAX_PIXELS:
                    raise ValueError("too many pixels")
                image.verify()
        except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError):
            raise HTTPException(415, "This file could not be opened. Try another one.") from None
    return upload.filename or "file", data, upload.content_type


def check_language(language):
    if language not in sarvam_api.VOICES:
        raise HTTPException(422, "That language is not supported.")


@app.post("/api/read")
def read(
    request: Request,
    challan: UploadFile,
    mine: UploadFile,
    offence: Annotated[UploadFile | None, File()] = None,
):
    """Read the challan, the offence photo and the rider's vehicle photo."""
    challan_file = load(challan, DOCUMENTS)
    if offence is None and challan_file[2] == "application/pdf":
        raise HTTPException(422, "Add the offence photo too. It cannot be read from inside a PDF.")
    offence_file = load(offence, IMAGES) if offence else challan_file
    mine_file = load(mine, IMAGES)
    spend(READ_COST, request)
    facts = sarvam_api.read_all(challan_file, offence_file, mine_file)
    for part in facts.values():
        part["plate"] = checks.normalise_plate(part["plate"])
    return {"facts": facts}


@app.post("/api/decide")
def decide(
    request: Request,
    facts: Annotated[str, Form(max_length=3000)],
    language: Annotated[str, Form()],
    audio: Annotated[UploadFile | None, File()] = None,
    text: Annotated[str, Form(max_length=600)] = "",
    statement: Annotated[str, Form(max_length=1500)] = "",
    reason: Annotated[str, Form()] = "",
):
    """Decide on the facts the rider confirmed, plus what they say.

    statement and reason come back from an earlier reply when the rider is answering our question.
    """
    check_language(language)
    try:
        facts = json.loads(facts)
        rows = checks.run_checks(facts)
        days = checks.days_left(facts["challan"].get("issue_date"), datetime.now(INDIA).date())
    except (ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(422, "The challan details are incomplete.") from None

    spend(ANSWER_COST, request)
    heard = text.strip()
    if audio:
        codec = "mp4" if "mp4" in (audio.content_type or "") else "webm"
        heard = sarvam_api.transcribe(audio.file.read(MAX_BYTES), codec, language)
        if not heard:
            raise HTTPException(422, "I could not hear anything. Please record again.")

    has_proof = None
    if heard and reason in checks.REASONS:
        has_proof = sarvam_api.says_they_have(heard, reason)
    elif heard:
        reason = sarvam_api.understand(heard, facts["challan"].get("offence"))
        statement = sarvam_api.to_english(heard, language)
    reason = reason or None

    verdict, why = checks.decide(facts, reason, has_proof)
    reply = checks.spoken_reply(verdict, why, reason, has_proof, days)
    return {
        "verdict": verdict,
        "checks": rows,
        "heard": heard,
        "statement": statement,
        "reason": reason,
        "reply": reply,
        "shown": [sentence for sentence in reply if sentence not in checks.SPOKEN_ONLY],
        "days": days,
        "letter": checks.write_letter(facts, verdict, reason, statement),
    }


@app.post("/api/speak")
def speak(
    request: Request,
    reply: Annotated[list[str], Form(max_length=5)],
    language: Annotated[str, Form()],
    days: Annotated[int, Form()] = 0,
):
    """Say a reply from /api/decide. Only our own sentences are allowed, so nobody can use this as a free voice."""
    check_language(language)
    if not checks.SENTENCES.issuperset(reply):
        raise HTTPException(422, "Something went wrong. Please try again.")
    spend(SPEECH_COST, request)
    table = WORDS.get(language, {})  # Empty for English.
    text = " ".join(table.get(sentence, sentence) for sentence in reply).replace("{days}", str(days))
    return {"audio": sarvam_api.speak(text, language)}


@app.post("/api/letter-in")
def letter_in(
    request: Request,
    letter: Annotated[str, Form(max_length=4000)],
    language: Annotated[str, Form()],
):
    """Translate the letter so the rider can read what they are sending."""
    check_language(language)
    spend(len(letter) * COST_PER_LETTER_CHARACTER, request)
    return {"letter": "\n\n".join(sarvam_api.translate(p, "en-IN", language) for p in letter.split("\n\n"))}


app.mount("/", StaticFiles(directory="static", html=True))
