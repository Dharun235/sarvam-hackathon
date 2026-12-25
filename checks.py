"""Rules that decide whether a traffic challan looks wrong.

Nothing here calls a model. Every verdict and every line of the letter can be traced to a
fact the rider has seen on screen and can correct.
"""

import re
from datetime import date, timedelta

# Rule 167, Central Motor Vehicles Rules 1989, as substituted on 20 January 2026.
CONTEST_DAYS = 45

# Characters that cameras, OCR and people commonly swap. EF and 89 come from cases reported in India.
LOOKALIKES = ["0ODQ", "1IL", "2Z", "5S", "8B", "6G", "4A", "7T", "VY", "MNW", "UV", "EF", "89"]

# What each reason needs as proof, and how the letter states it.
REASONS = {
    "not_my_vehicle": {
        "proof": "a photo of your vehicle with its number plate, and your registration certificate",
        "letter": "The vehicle in the offence photo is not my vehicle.",
    },
    "elsewhere": {
        "proof": "something that shows where your vehicle was at that time, such as a parking slip, "
        "a work entry record or a CCTV photo",
        "letter": "My vehicle was not at the place of the offence at that time.",
    },
    "sold": {
        "proof": "the sale paper or Form 29 with the sale date",
        "letter": "I had sold this vehicle before the date of the offence.",
    },
    "stolen_or_cloned": {
        "proof": "the police complaint or FIR about the theft or the copied number plate",
        "letter": "The vehicle was stolen, or another vehicle is using my registration number.",
    },
    "already_paid": {
        "proof": "the payment receipt with the challan number",
        "letter": "I have already paid this challan.",
    },
    "offence_not_shown": {
        "proof": "a clear copy of the offence photo",
        "letter": "The photo does not show the offence that is written in the challan.",
    },
}

# Every sentence the rider can hear. translate_ui.py translates them once, so they can be reviewed
# and a verdict is never mistranslated while someone is using the page.
WHY = {
    "challan_plate": "The number on the challan is not your number.",
    "photo_plate": "The number plate in the offence photo is not yours.",
    "type": "The offence photo shows a different type of vehicle.",
    "close": "The two number plates look almost the same.",
    "did_it": "You said the offence happened, and nothing in the photo shows otherwise.",
    "has_proof": "The photo alone does not decide this, but you have proof.",
    "needs_proof": "The photo alone does not decide this. You need proof.",
    "not_clear": "I did not understand the reason.",
    "same_plate": "The number plate in the offence photo is the same as yours.",
    "colour": "The number is the same, but the colour is different. Someone may have copied your number plate.",
    "no_plate": "The number plate in the offence photo cannot be read.",
}
SAY = {
    "wrong": "This challan looks wrong.",
    "letter": "Your letter is ready. Check it before you send it.",
    "zoom": "Look at the photo. Is the number there really different from yours?",
    "contest": "You can object to this challan.",
    "correct": "This challan looks correct.",
    "pay": "It is best to pay it on the official website.",
    "again": "Please tell me again what is wrong with this challan.",
    "explain": "Tell me what happened.",
    "days": "Days left to object: {days}.",
    "late": "The 45 days to object seem to be over. Ask the traffic police office first.",
}
ASK = {reason: f"Do you have {text['proof']}?" for reason, text in REASONS.items()}
FIND = {
    reason: f"Without proof this is hard to win. First try to get {text['proof']}."
    for reason, text in REASONS.items()
}

# Only the voice says these. On the page, the heading, the plates and the letter already show them.
SPOKEN_ONLY = {WHY["close"], SAY["wrong"], SAY["letter"], SAY["contest"], SAY["correct"]}
SENTENCES = {sentence for table in (WHY, SAY, ASK, FIND) for sentence in table.values()}


def normalise_plate(text):
    """Return a plate as capital letters and digits only, for example 'TN37AB1234'."""
    plate = re.sub(r"[^A-Z0-9]", "", (text or "").upper())
    return re.sub(r"^IND(?=[A-Z]{2}\d)", "", plate)


def compare_plates(first, second):
    """Compare two plates: 'match', 'close' (lookalike characters only), 'mismatch' or 'unknown'."""
    a, b = normalise_plate(first), normalise_plate(second)
    if len(a) < 6 or len(b) < 6:  # Too short to be a full plate: treat as unreadable.
        return "unknown"
    if a == b:
        return "match"
    if len(a) == len(b) and all(
        x == y or any(x in group and y in group for group in LOOKALIKES) for x, y in zip(a, b)
    ):
        return "close"
    return "mismatch"


def compare_words(first, second):
    """Compare two labels such as 'scooter' and 'truck'."""
    a, b = (first or "").strip().lower(), (second or "").strip().lower()
    if not a or not b or "unknown" in (a, b):
        return "unknown"
    return "match" if a == b else "mismatch"


def compare_types(first, second):
    """Compare vehicle types. Scooter and motorcycle are easy to confuse, so they are only 'close'."""
    result = compare_words(first, second)
    pair = {(first or "").strip().lower(), (second or "").strip().lower()}
    return "close" if result == "mismatch" and pair == {"scooter", "motorcycle"} else result


def days_left(issue_date, today):
    """Return the days left to contest, negative if it is too late, or None if the date is unusable."""
    try:
        issued = date.fromisoformat(issue_date or "")
    except ValueError:
        return None
    if issued > today:
        return None
    return (issued + timedelta(days=CONTEST_DAYS) - today).days


def run_checks(facts):
    """Compare the challan, the offence photo and the rider's vehicle.

    facts["zoomed_in"] is True once the rider has looked again at two plates that nearly match.
    """
    challan, photo, mine = facts["challan"], facts["photo"], facts["mine"]
    checks = [
        ("challan_plate", challan.get("plate"), mine.get("plate"), compare_plates),
        ("photo_plate", photo.get("plate"), mine.get("plate"), compare_plates),
        ("type", photo.get("type"), mine.get("type"), compare_types),
        ("colour", photo.get("colour"), mine.get("colour"), compare_words),
    ]
    rows = []
    for key, theirs, own, compare in checks:
        result = compare(theirs, own)
        if compare is compare_plates:
            theirs, own = normalise_plate(theirs), normalise_plate(own)
            if result == "close" and facts.get("zoomed_in"):
                result = "mismatch"
        rows.append({"id": key, "theirs": theirs, "mine": own, "result": result})
    return rows


def decide(facts, reason=None, has_proof=None):
    """Return the verdict and why.

    reason is a key of REASONS, 'did_it', 'not_clear', or None when the rider said nothing.
    Verdicts: likely_wrong, look_closer, need_proof, can_contest, looks_correct, unclear.
    """
    results = {check["id"]: check["result"] for check in run_checks(facts)}

    # The photo outranks what anyone says about it.
    for check in ("challan_plate", "photo_plate", "type"):
        if results[check] == "mismatch":
            return "likely_wrong", WHY[check]
    if "close" in (results["challan_plate"], results["photo_plate"]):
        return "look_closer", WHY["close"]

    if reason == "did_it":
        return "looks_correct", WHY["did_it"]
    if reason in REASONS:
        return ("can_contest", WHY["has_proof"]) if has_proof else ("need_proof", WHY["needs_proof"])
    if reason == "not_clear":
        return "unclear", WHY["not_clear"]
    if results["photo_plate"] == "match" and results["colour"] == "mismatch":
        return "unclear", WHY["colour"]  # Repainted, badly lit or a copied plate: only the rider knows.
    if results["photo_plate"] == "match":
        return "looks_correct", WHY["same_plate"]
    return "unclear", WHY["no_plate"]


def spoken_reply(verdict, why, reason, has_proof, days):
    """Return the reply as a list of sentences from WHY, SAY, ASK and FIND."""
    if verdict == "look_closer":
        return [why, SAY["zoom"]]
    if verdict == "looks_correct":
        return [SAY["correct"], why, SAY["pay"]]
    if verdict == "likely_wrong":
        reply = [SAY["wrong"], why, SAY["letter"]]
    elif verdict == "can_contest":
        reply = [SAY["contest"], why, SAY["letter"]]
    elif verdict == "need_proof":
        reply = [FIND[reason]] if has_proof is False else [why, ASK[reason]]
    else:
        reply = [why, SAY["again" if reason else "explain"]]
    if days is not None:
        reply.append(SAY["days"] if days >= 0 else SAY["late"])
    return reply


def write_letter(facts, verdict, reason, statement):
    """Build the dispute letter from checked facts, or return '' when there is no case to make."""
    if verdict not in ("likely_wrong", "can_contest"):
        return ""
    wording = {
        "challan_plate": "The challan is for {theirs}. My vehicle is {mine}.",
        "photo_plate": "The number plate in the offence photo reads {theirs}. My vehicle is {mine}.",
        "type": "The offence photo shows a {theirs}. My vehicle is a {mine}.",
        "colour": "The vehicle in the photo looks {theirs}. Mine is {mine}.",
    }
    challan, attach = facts["challan"], ["Copy of the challan"]
    wrong = [row for row in run_checks(facts) if row["result"] == "mismatch"]
    # Colour is weak evidence on its own (night photos, repainting), so it only supports another ground.
    if [row["id"] for row in wrong] == ["colour"] and reason not in ("stolen_or_cloned", "not_my_vehicle"):
        wrong = []
    grounds = [wording[row["id"]].format(**row) for row in wrong]
    if grounds:
        attach += ["Offence photo", "Photo of my vehicle with its number plate", "Registration certificate"]
    if verdict == "can_contest":
        grounds.append(REASONS[reason]["letter"])
        proof = REASONS[reason]["proof"].replace("your ", "my ")
        attach.append(proof[0].upper() + proof[1:])

    details = [
        ("Challan number", challan.get("number")),
        ("Vehicle number", normalise_plate(facts["mine"].get("plate"))),
        ("Offence", challan.get("offence")),
        ("Place", challan.get("place")),
        ("Date of issue", challan.get("issue_date")),
        ("Amount", f"Rs {challan['amount']}" if challan.get("amount") else ""),
    ]
    lines = [
        "To: The traffic challan grievance authority",
        "",
        "Subject: Request to cancel a wrong challan",
        "",
    ]
    lines += [f"{name}: {value}" for name, value in details if value]
    lines += [
        "",
        "I am contesting this challan under Rule 167 of the Central Motor Vehicles Rules, 1989.",
        "",
    ]
    lines += [f"{number}. {ground}" for number, ground in enumerate(grounds, 1)]
    if statement:
        lines += ["", f'My statement, translated into English: "{statement}"']
    lines += ["", "Please check the original photo and cancel this challan.", "", "Attached:"]
    lines += [f"- {item}" for item in attach]
    lines += ["", "Name:", "Phone:", "Date:"]
    return "\n".join(lines)
