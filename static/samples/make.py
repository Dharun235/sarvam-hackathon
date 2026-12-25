"""Draw the made-up sample pictures. Run: python static/samples/make.py (needs rsvg-convert)"""

import subprocess
from pathlib import Path

HERE = Path(__file__).parent


def plate(x, y, w, text):
    h = w * 0.24
    return f"""<rect x="{x - w / 2}" y="{y}" width="{w}" height="{h}" rx="6" fill="#fff" stroke="#111" stroke-width="4"/>
<text x="{x}" y="{y + h * 0.71}" font-size="{h * 0.58}" font-weight="700" text-anchor="middle"
 fill="#111">{text}</text>"""


def scooter(number, colour):
    return f"""<rect x="372" y="430" width="56" height="150" rx="26" fill="#1b1b1b"/>
<path d="M250 190 Q400 150 550 190" stroke="#333" stroke-width="14" fill="none"/>
<path d="M262 188 L240 120 M538 188 L560 120" stroke="#333" stroke-width="8"/>
<ellipse cx="236" cy="104" rx="36" ry="24" fill="#333"/><ellipse cx="564" cy="104" rx="36" ry="24" fill="#333"/>
<path d="M330 190 H470 L490 300 H310 Z" fill="{colour}"/>
<rect x="300" y="255" width="200" height="44" rx="20" fill="#2a2a2a"/>
<path d="M296 300 H504 Q540 400 492 470 H308 Q260 400 296 300 Z" fill="{colour}"/>
<rect x="345" y="318" width="110" height="34" rx="14" fill="#ff5a36" stroke="#701" stroke-width="3"/>
<circle cx="322" cy="336" r="13" fill="#ffb02e"/><circle cx="478" cy="336" r="13" fill="#ffb02e"/>
{plate(400, 380, 240, number)}"""


def truck(number, colour):
    return f"""<rect x="215" y="480" width="80" height="105" rx="12" fill="#1b1b1b"/>
<rect x="505" y="480" width="80" height="105" rx="12" fill="#1b1b1b"/>
<rect x="180" y="60" width="440" height="400" fill="{colour}" stroke="#222" stroke-width="8"/>
<path d="M400 60 V460 M180 160 H620 M180 260 H620 M180 360 H620" stroke="#222" stroke-width="5"/>
<rect x="165" y="455" width="470" height="42" fill="#3a3a3a"/>
<rect x="185" y="463" width="60" height="24" fill="#d22"/><rect x="555" y="463" width="60" height="24" fill="#d22"/>
{plate(400, 500, 210, number)}"""


def scene(vehicle, caption):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="800" height="680" font-family="Arial">
<rect width="800" height="680" fill="#b9c4cc"/><rect y="300" width="800" height="300" fill="#7d8287"/>
<path d="M70 600 L250 300 M730 600 L550 300" stroke="#f5f5f5" stroke-width="7" stroke-dasharray="40 26"/>
{vehicle}
<rect y="600" width="800" height="80" fill="#111"/>
<text x="400" y="650" font-size="28" fill="#fff" text-anchor="middle">{caption}</text></svg>"""


def challan():
    rows = [
        ("Challan No.", "SAMPLE261220001"),
        ("Vehicle No.", "TN00AB1234"),
        ("Offence", "Riding without helmet"),
        ("Place", "Sample Junction, Coimbatore"),
        ("Challan date", "20-12-2026"),
        ("Amount", "Rs 1000"),
    ]
    text = "".join(
        f'<text x="60" y="{230 + 70 * i}" font-size="28" fill="#555">{k}</text>'
        f'<text x="310" y="{230 + 70 * i}" font-size="30" font-weight="700" fill="#111">{v}</text>'
        for i, (k, v) in enumerate(rows)
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="900" height="720" font-family="Arial">
<rect width="900" height="720" fill="#fff"/><rect width="900" height="130" fill="#ddd"/>
<text x="60" y="58" font-size="36" font-weight="700" fill="#111">Traffic e-Challan</text>
<text x="60" y="104" font-size="26" fill="#a11">SAMPLE ONLY. NOT A REAL CHALLAN.</text>{text}</svg>"""


PICTURES = {
    "challan": challan(),
    "mine": scene(scooter("TN 00 AB 1234", "#c62828"), "SAMPLE DRAWING: rider's own vehicle"),
    "truck": scene(truck("TN 00 AD 7284", "#d9a520"), "SAMPLE DRAWING: offence photo"),
    # Modelled on a real Chennai case: a grey scooter was carrying the number of the owner's red one.
    "copied": scene(scooter("TN 00 AB 1234", "#8a8f94"), "SAMPLE DRAWING: offence photo"),
    "same": scene(scooter("TN 00 AB 1234", "#c62828"), "SAMPLE DRAWING: offence photo"),
    "lookalike": scene(scooter("TN 00 A8 1234", "#c62828"), "SAMPLE DRAWING: offence photo"),
}

for name, svg in PICTURES.items():
    subprocess.run(["rsvg-convert", "-o", HERE / f"{name}.png"], input=svg.encode(), check=True)
