"""Measure how well Prism finds the rider's reason in made-up Tamil, Hindi and English statements.

TUNING was used to word the options in sarvam_api.understand. FRESH was written afterwards.

Run: uv run --env-file .env python eval_reasons.py
"""

from concurrent.futures import ThreadPoolExecutor

import sarvam_api

OFFENCE = "Riding without helmet"
TUNING = [
    ("not_my_vehicle", "ta-IN", "போட்டோவில் இருக்கிற வண்டி என்னுடையது இல்லை."),
    ("not_my_vehicle", "hi-IN", "फोटो में जो गाड़ी है वो मेरी नहीं है।"),
    ("not_my_vehicle", "ta-IN", "என்கிட்ட ஸ்கூட்டர் தான் இருக்கு, ஆனா போட்டோல லாரி இருக்கு."),
    ("elsewhere", "ta-IN", "அன்னைக்கு நான் ஊர்லயே இல்லை, வண்டி வீட்ல தான் நின்னுச்சு."),
    ("elsewhere", "hi-IN", "उस दिन मेरी गाड़ी ऑफिस की पार्किंग में खड़ी थी।"),
    ("sold", "ta-IN", "இந்த வண்டியை நான் போன வருஷமே வித்துட்டேன்."),
    ("sold", "hi-IN", "मैंने यह बाइक छह महीने पहले बेच दी थी।"),
    ("stolen_or_cloned", "ta-IN", "என் வண்டி திருடு போயிடுச்சு, போலீஸ்ல புகார் கொடுத்திருக்கேன்."),
    ("stolen_or_cloned", "hi-IN", "कोई मेरी नंबर प्लेट की नकल लगाकर घूम रहा है।"),
    ("already_paid", "ta-IN", "இந்த அபராதத்தை நான் ஏற்கனவே கட்டிட்டேன்."),
    ("already_paid", "hi-IN", "मैंने इसका पैसा पिछले हफ्ते ही भर दिया था।"),
    ("offence_not_shown", "ta-IN", "நான் ஹெல்மெட் போட்டுத்தான் வண்டி ஓட்டினேன்."),
    ("offence_not_shown", "hi-IN", "मैंने हेलमेट पहना हुआ था, फिर भी चालान आया।"),
    ("did_it", "ta-IN", "ஆமா, ஹெல்மெட் போடல, ஆனா ஆயிரம் ரூபாய் ரொம்ப அதிகம்."),
    ("did_it", "hi-IN", "गलती मेरी थी, पर कुछ कम हो सकता है क्या?"),
    ("not_clear", "ta-IN", "இது என்ன ஆப்? எப்படி வேலை செய்யும்?"),
    ("not_clear", "hi-IN", "मुझे समझ नहीं आ रहा क्या करूँ।"),
    # Short answers. A plain yes must never count as admitting the offence.
    ("not_clear", "ta-IN", "ஆமாம்"),
    ("not_clear", "hi-IN", "हाँ"),
    ("not_clear", "en-IN", "Yes"),
    ("not_clear", "en-IN", "No"),
    ("not_clear", "en-IN", "Yes, I have the police complaint"),
    ("not_clear", "en-IN", "I painted my scooter grey"),
    ("stolen_or_cloned", "en-IN", "Someone copied my number plate"),
    ("stolen_or_cloned", "en-IN", "My number plate was duplicated"),
    ("stolen_or_cloned", "hi-IN", "मेरी नंबर प्लेट की नकल हुई है"),
    ("did_it", "en-IN", "Yes, I was not wearing a helmet, sorry"),
]


FRESH = [
    ("not_my_vehicle", "ta-IN", "நான் கார் வச்சிருக்கேன், ஆனா படத்துல பைக் தெரியுது."),
    ("not_my_vehicle", "hi-IN", "ये तो किसी और की गाड़ी है, मेरी स्कूटी का रंग अलग है।"),
    ("elsewhere", "ta-IN", "அந்த நேரத்துல என் பைக் மெக்கானிக் ஷெட்ல இருந்துச்சு."),
    ("elsewhere", "hi-IN", "मैं तो उस शहर में कभी गया ही नहीं, गाड़ी घर पर थी।"),
    ("sold", "ta-IN", "வண்டியை என் நண்பனுக்கு வித்து ரெண்டு வருஷம் ஆச்சு, இன்னும் பேர் மாத்தல."),
    ("sold", "hi-IN", "गाड़ी तो मार्च में ही दूसरे को दे दी, कागज भी बन गए।"),
    ("stolen_or_cloned", "ta-IN", "வேற யாரோ என் நம்பரை அவங்க வண்டியில போட்டு ஓட்டுறாங்க."),
    ("stolen_or_cloned", "hi-IN", "मेरी बाइक चोरी हो गई थी, एफआईआर भी है।"),
    ("already_paid", "ta-IN", "ஆன்லைன்ல பணம் கட்டியாச்சு, ரசீதும் இருக்கு."),
    ("already_paid", "hi-IN", "ये चालान तो मैं भर चुका हूँ।"),
    ("offence_not_shown", "ta-IN", "போட்டோவை நல்லா பாருங்க, தலையில ஹெல்மெட் இருக்கு."),
    ("offence_not_shown", "hi-IN", "गाड़ी मेरी है पर मैंने कोई नियम नहीं तोड़ा, हेलमेट था।"),
    ("did_it", "ta-IN", "அவசரத்துல ஹெல்மெட் மறந்துட்டேன், கொஞ்சம் குறைக்க முடியுமா?"),
    ("did_it", "hi-IN", "हाँ हेलमेट नहीं पहना था, बस पास की दुकान तक जा रहा था।"),
    ("not_clear", "ta-IN", "வணக்கம், கேக்குதா?"),
    ("not_clear", "hi-IN", "ये चालान बहुत गलत है।"),
]


def run(case):
    """Return the expected reason, the reason Prism found and the statement."""
    expected, _, text = case
    return expected, sarvam_api.understand(text, OFFENCE), text


if __name__ == "__main__":
    for name, cases in (("TUNING", TUNING), ("FRESH", FRESH)):
        with ThreadPoolExecutor(5) as pool:
            results = list(pool.map(run, cases))
        for expected, found, text in results:
            if found != expected:
                print(
                    f"  {'UNSURE' if found == 'not_clear' else 'WRONG'}: expected={expected} found={found} | {text}"
                )
        wrong = sum(found not in (expected, "not_clear") for expected, found, _ in results)
        right = sum(found == expected for expected, found, _ in results)
        print(
            f"{name}: {right} of {len(results)} right, {wrong} wrong, {len(results) - right - wrong} unsure"
        )
