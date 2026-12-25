"""All calls to Sarvam. Models read, listen, translate and speak; checks.py decides."""

import base64
import io
import json
import time
from concurrent.futures import ThreadPoolExecutor

from PIL import Image
from sarvamai import SarvamAI
from sarvamai.errors import TooManyRequestsError

from checks import REASONS, compare_types, normalise_plate

VEHICLE_TYPES = ["scooter", "motorcycle", "car", "auto rickshaw", "van", "bus", "truck", "tractor", "unknown"]
COLOURS = ["black", "white", "grey", "red", "blue", "green", "yellow", "orange", "brown", "unknown"]

# One Bulbul v4 voice for each language the app speaks.
VOICES = {
    "hi-IN": "kavya_hi_conversational",
    "ta-IN": "thenmozhi_ta_customer",
    "te-IN": "kavitha_te_conversation",
    "kn-IN": "chaitra_kn_conversation",
    "ml-IN": "sreejith_ml_customer",
    "mr-IN": "ishita_mr_conversational",
    "bn-IN": "roopa_bn_conversational",
    "gu-IN": "pooja_gu_conversational",
    "pa-IN": "anand_pa_conversation",
    "od-IN": "snigdha_or_customer",
    "en-IN": "ishita_en_customer",
}

CHALLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "number": {"type": "string", "description": "Challan number, exactly as printed"},
        "plate": {"type": "string", "description": "Vehicle registration number, exactly as printed"},
        "offence": {"type": "string", "description": "Offence or violation, in English"},
        "place": {"type": "string", "description": "Place of the offence"},
        "issue_date": {"type": "string", "description": "Date the challan was issued, as YYYY-MM-DD"},
        "amount": {"type": "string", "description": "Fine amount in rupees, digits only"},
    },
}

VEHICLE_SCHEMA = {
    "type": "object",
    "properties": {
        "plate": {"type": "string"},
        "type": {"type": "string", "enum": VEHICLE_TYPES},
        "colour": {"type": "string", "enum": COLOURS},
        "several": {"type": "boolean"},
    },
    "required": ["plate", "type", "colour", "several"],
    "additionalProperties": False,
}

VEHICLE_PROMPT = """Describe the main vehicle in this photo. If one vehicle is boxed or marked, use that one.
plate: copy the number plate on the vehicle itself, character by character. Ignore any number typed
on the page or printed over the photo. If you cannot read every character, return an empty string. Never guess.
type and colour: use "unknown" if you cannot tell.
several: true if more than one vehicle could be the main one."""

client = SarvamAI()  # Reads SARVAM_API_KEY from the environment.


def read_challan(name, data, content_type):
    """Read the printed challan fields with Document AI. Missing fields come back as ''."""
    job = client.doc_ai.extract(
        file=[(name, data, content_type)], schema=json.dumps(CHALLAN_SCHEMA), language="en-IN"
    )
    for _ in range(45):
        status = client.doc_ai.get_status(job_id=job.job_id).status
        if status in ("completed", "partially_completed"):
            result = client.doc_ai.get_results(job_id=job.job_id).result
            return {field: str(result.get(field) or "") for field in CHALLAN_SCHEMA["properties"]}
        if status in ("failed", "rejected"):
            break
        time.sleep(2)
    raise RuntimeError("The challan could not be read. Try a clearer photo.")


def ask_glm(content, schema):
    """Ask GLM-5.3 Flash and return its answer as a dict in the shape of schema. Waits if we ask too fast."""
    for wait in (2, 4, 8, None):
        try:
            response = client.chat.completions_v2(
                model="glm5.3-flash",
                messages=[{"role": "user", "content": content}],
                response_format={
                    "type": "json_schema",
                    "json_schema": {"name": "answer", "strict": True, "schema": schema},
                },
                reasoning_effort="low",
                temperature=0,
                max_tokens=8000,
            )
            return json.loads(response.choices[0].message.content)
        except TooManyRequestsError:
            if wait is None:
                raise
            time.sleep(wait)


def enlarge(data):
    """Return the photo 1.5 times as large, as JPEG."""
    image = Image.open(io.BytesIO(data)).convert("RGB")
    out = io.BytesIO()
    image.resize((image.width * 3 // 2, image.height * 3 // 2), Image.Resampling.LANCZOS).save(out, "JPEG", quality=90)
    return out.getvalue()


def agree(first, second):
    """Keep only what both readings of the photo confirm. The rider fills in the rest.

    If the plate is not confirmed, the photo is too poor to trust the vehicle type either: on tiny copies
    of a scooter, both readings once said "car".
    """
    sure = normalise_plate(first["plate"]) == normalise_plate(second["plate"]) != ""
    return {
        "plate": first["plate"] if sure else "",
        "type": first["type"] if sure and compare_types(first["type"], second["type"]) != "mismatch" else "unknown",
        "colour": first["colour"] if first["colour"] == second["colour"] else "unknown",
        "several": first["several"] or second["several"],
    }


def read_vehicle(data, content_type):
    """Read plate, type and colour from one photo. Each photo is read alone, so neither biases the other.

    On a blurred plate the model guesses instead of saying it cannot read it. The guess changes with the
    size of the photo and a real reading does not, so the photo is read at two sizes.
    """
    with ThreadPoolExecutor(2) as pool:
        larger = pool.submit(lambda: look(enlarge(data), "image/jpeg"))
        return agree(look(data, content_type), larger.result())


def look(data, content_type):
    """Read one photo once."""
    image = f"data:{content_type};base64,{base64.b64encode(data).decode()}"
    return ask_glm(
        [{"type": "text", "text": VEHICLE_PROMPT}, {"type": "image_url", "image_url": {"url": image}}],
        VEHICLE_SCHEMA,
    )


def read_all(challan, offence, mine):
    """Read the three files at the same time. Each is a (name, bytes, content type) tuple."""
    with ThreadPoolExecutor(3) as pool:
        fields = pool.submit(read_challan, *challan)
        photo = pool.submit(read_vehicle, *offence[1:])
        own = pool.submit(read_vehicle, *mine[1:])
        return {"challan": fields.result(), "photo": photo.result(), "mine": own.result()}


def transcribe(data, codec, language):
    """Turn the rider's speech into text in the same language."""
    response = client.speech_to_text.transcribe(
        file=(f"speech.{codec}", data, f"audio/{codec}"),
        model="saaras:v4",
        mode="transcribe",
        language_code=language,
        input_audio_codec=codec,
        keyterms=["challan", "Form 29", "RC", "FIR", "number plate"],
    )
    return response.transcript.strip()


def translate(text, source, target):
    """Translate up to 2000 characters with Sarvam Translate."""
    if source == target or not text.strip():
        return text
    response = client.text.translate(
        input=text, source_language_code=source, target_language_code=target, model="sarvam-translate:v1"
    )
    return response.translated_text


def to_english(statement, language):
    """Translate the rider's own words for the letter.

    The letter must keep their exact meaning. In our tests the translation API once turned "too much"
    into "too little" in spoken Tamil, and Sarvam 105B did not. The API is only the fallback.
    """
    if language == "en-IN":
        return statement
    response = client.chat.completions(
        model="sarvam-105b",
        messages=[
            {
                "role": "system",
                "content": "Translate the vehicle owner's statement about a traffic fine into plain English. "
                "Keep the exact meaning. Do not add or drop anything. Reply with the translation only.",
            },
            {"role": "user", "content": statement},
        ],
        temperature=0,
        reasoning_effort="low",
        max_tokens=3000,
    )
    english = (response.choices[0].message.content or "").strip()
    return english or translate(statement, language, "en-IN")


def understand(statement, offence):
    """Return the rider's reason: a key of REASONS, 'did_it', or 'not_clear' if Prism is not sure.

    statement stays in the rider's language, because Prism reads Indian languages directly.
    """
    options = {
        "not_my_vehicle": "The photo shows a different vehicle, with a different number, from the one the rider owns",
        "elsewhere": "The rider owns the vehicle, but it was parked or somewhere else at that time",
        "sold": "The rider used to own the vehicle and has sold it or given it away",
        "stolen_or_cloned": "The vehicle was stolen, or the rider's number plate was copied, duplicated or faked by someone else",
        "already_paid": "The rider has already paid this fine",
        "offence_not_shown": "The rider was driving but did not break the rule, for example they did wear a helmet",
        "did_it": "The rider says in words that they broke the rule, or only wants to pay less",
        "none": "None of these, or only yes, no or a greeting, or it is not clear",
    }
    answer = client.decisions.create(
        model="sarvam-prism",
        state={
            "fined_for": offence,
            "rider_was_asked": "What is wrong with this fine?",
            "rider_says": statement,
        },
        questions={
            "reason": {
                "type": "choice",
                "instructions": "What does the rider say about this traffic fine, as an answer to what they were asked?",
                "criteria": options,
            }
        },
    ).answers["reason"]
    sure = answer.probabilities[answer.choice] >= 0.5
    return answer.choice if sure and answer.choice != "none" else "not_clear"


def says_they_have(statement, reason):
    """Return True if the rider clearly says they have the proof that was asked for."""
    answer = client.decisions.create(
        model="sarvam-prism",
        state={"question": f"Do you have {REASONS[reason]['proof']}?", "answer": statement},
        questions={"has": {"type": "noul", "instructions": "Does the answer say they have this proof now?"}},
    ).answers["has"]
    return answer.noul >= 0.7


def speak(text, language):
    """Return MP3 speech as base64."""
    response = client.text_to_speech.convert(
        text=text,
        language_code=language,
        model="bulbul:v4-flash",
        speaker=VOICES[language],
        output_audio_codec="mp3",
    )
    return response.audios[0]
