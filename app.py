"""Web server for the challan checker. Nothing the rider sends is saved.

Run: uv run --env-file .env uvicorn app:app
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sarvamai.core.api_error import ApiError

import checks
import sarvam_api

MAX_BYTES = 6 * 1024 * 1024
IMAGES = {"image/jpeg", "image/png"}
WORDS = json.loads((Path(__file__).parent / "static" / "i18n.json").read_text())

app = FastAPI(title="Challan checker")


@app.exception_handler(ApiError)
def sarvam_failed(request, error):
    """Show the rider a plain message. The details go to the server log only."""
    print("Sarvam error", error.status_code, error.body)
    busy = error.status_code in (429, 503)
    text = (
        "Sarvam is busy. Try again in a minute."
        if busy
        else "Sarvam could not process this. Please try again."
    )
    return JSONResponse({"detail": text}, status_code=502)


@app.exception_handler(RuntimeError)
def reading_failed(request, error):
    return JSONResponse({"detail": str(error)}, status_code=422)


def load(upload, allowed):
    """Return an upload as (name, bytes, content type) after checking its size and type."""
    if upload.content_type not in allowed:
        raise HTTPException(415, "Use a JPG or PNG photo. The challan can also be a PDF.")
    data = upload.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "That file is over 6 MB. Use a smaller one.")
    return upload.filename or "file", data, upload.content_type


def check_language(language):
    if language not in sarvam_api.VOICES:
        raise HTTPException(422, "That language is not supported.")


@app.post("/api/read")
def read(challan: UploadFile, mine: UploadFile, offence: Annotated[UploadFile | None, File()] = None):
    """Read the challan, the offence photo and the rider's vehicle photo."""
    challan_file = load(challan, IMAGES | {"application/pdf"})
    if offence is None and challan_file[2] == "application/pdf":
        raise HTTPException(422, "Add the offence photo too. It cannot be read from inside a PDF.")
    offence_file = load(offence, IMAGES) if offence else challan_file
    facts = sarvam_api.read_all(challan_file, offence_file, load(mine, IMAGES))
    for part in facts.values():
        part["plate"] = checks.normalise_plate(part["plate"])
    return {"facts": facts}


@app.post("/api/decide")
def decide(
    facts: Annotated[str, Form()],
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
        days = checks.days_left(
            facts["challan"].get("issue_date"), datetime.now(ZoneInfo("Asia/Kolkata")).date()
        )
    except (ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(422, "The challan details are incomplete.") from None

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
    sentences = checks.spoken_reply(verdict, why, reason, has_proof, days)
    table = WORDS.get(language, {})  # Empty for English.
    reply = " ".join(table.get(sentence, sentence) for sentence in sentences).replace("{days}", str(days))
    try:
        speech = sarvam_api.speak(reply, language)
    except ApiError as error:  # The verdict is still useful as text.
        print("Speech failed", error.status_code, error.body)
        speech = None
    return {
        "verdict": verdict,
        "checks": rows,
        "heard": heard,
        "statement": statement,
        "reason": reason,
        "reply": reply,
        "audio": speech,
        "letter": checks.write_letter(facts, verdict, reason, statement),
    }


@app.post("/api/letter-in")
def letter_in(letter: Annotated[str, Form(max_length=4000)], language: Annotated[str, Form()]):
    """Translate the letter so the rider can read what they are sending."""
    check_language(language)
    return {"letter": "\n\n".join(sarvam_api.translate(p, "en-IN", language) for p in letter.split("\n\n"))}


app.mount("/", StaticFiles(directory="static", html=True))
