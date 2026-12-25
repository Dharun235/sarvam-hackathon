# Challan checker

**Try it: https://challan-checker-4iia.onrender.com** (the first visit can take a minute to wake up)

Traffic cameras in India sometimes fine the wrong person. A scooter in Coimbatore collected
[249 challans, many with photos of other vehicles](https://www.businesstoday.in/latest/trends/story/a-scooter-in-coimbatore-was-slapped-with-249-traffic-challans-worth-rs3-69-lakh-but-theres-a-twist-545289-2026-07-27).
Under the 2026 rules, a challan you do not contest within 45 days counts as accepted.

This phone page checks a challan with you, by photo and voice, in 10 Indian languages and English:

1. Add the challan, the offence photo and a photo of your vehicle.
2. Check what was read, and fix any mistake.
3. Say what is wrong, in your own language.
4. Hear the answer. If the challan looks wrong, you get a letter to send. If it looks correct, the page tells you to pay it.

You send the letter yourself on the official website. The page saves nothing.

Built for the Sarvam Year-End Hackathon, track "Stop Procrastinating".

## How it decides

Models read, listen and speak. They never give the verdict: plain rules in [checks.py](checks.py) do,
using only facts you saw on screen and could correct.

| Step | Sarvam product |
| --- | --- |
| Read the printed challan | Document AI Extract |
| Read plate, vehicle type and colour from each photo separately | GLM-5.3 Flash on Token Factory |
| Hear what you say | Saaras v4 |
| Understand your reason, or say it is not sure | Sarvam Prism |
| Translate your words for the letter | Sarvam 105B |
| Show the letter in your language | Sarvam Translate |
| Speak the answer | Bulbul v4 Flash |

- If two plates differ only in lookalike characters, such as 8 and B, the page shows you the photo and asks. It does not blame the camera for its own reading mistake.
- A vision model guesses when a plate is blurred. So each photo is read at two sizes, and a plate counts only if both readings agree. Otherwise you type the number and pick the vehicle type.
- Colour alone never makes a challan "wrong", because night photos and repainting change it. If only the colour differs, the page asks what happened, since the plate may be a copy.
- If Prism is less than 50% sure of your reason, the page asks again.
- Every spoken sentence is fixed text, translated once and stored in `static/i18n.json`.

## Run it

You need [uv](https://docs.astral.sh/uv/) and a [Sarvam API key](https://indus.sarvam.ai/key-management).

```bash
echo "SARVAM_API_KEY=your_key" > .env
uv venv && uv pip install -r requirements.txt
uv run --env-file .env uvicorn app:app --port 8020
```

Open http://localhost:8020 and press one of the sample buttons. The microphone needs localhost or HTTPS.

## Tests

```bash
uv run --env-file .env python -m unittest        # rules, letter and translations, no API calls
uv run --env-file .env python eval_reasons.py    # does Prism find the reason? uses the API
uv run --env-file .env python eval_plates.py photos/   # are plates read or guessed? uses the API
```

`eval_reasons.py` uses made-up Tamil, Hindi and English sentences (25 December 2026). On the 27 used to word the
prompt: 26 right, 1 wrong. On the 16 kept apart: 15 right, 1 wrong. Both sets are small.

`eval_plates.py` makes small, blurred copies of your own photos. On 60 copies of 2 real scooter photos, one reading
gave 24 wrong plates. Two readings that agree gave none: 31 plates were right and 29 were left for the rider to type
(25 December 2026). Two photos are a small set, and the photos are not in this repo.

## Put it online

`render.yaml` sets up a free [Render](https://render.com) web service. The key is typed into Render's dashboard and
is never in this repo. `DAILY_RUPEES` and `PERSON_RUPEES` cap what visitors can spend in a day. The count is kept
in memory, so it starts again whenever the server restarts.

## Limits

- Tested on made-up samples and 2 real scooter photos, not on real challans.
- The translations were made by a model. Native speakers have not reviewed them yet.
- The rule text comes from [this LiveLaw article](https://www.livelaw.in/articles/pay-first-ask-later-echallan-enforcement-grievance-system-561646) on Rule 167. States may do it differently. This is not legal advice.
