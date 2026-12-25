"""Tests for checks.py. All plates and challans here are made up. Run: uv run --env-file .env python -m unittest"""

import copy
import json
import unittest
from datetime import date

import checks
import translate_ui

FACTS = {
    "challan": {
        "number": "SAMPLE-001",
        "plate": "TN 00 AB 1234",
        "offence": "Riding without helmet",
        "place": "Sample Road",
        "issue_date": "2026-12-01",
        "amount": "1000",
    },
    "photo": {"plate": "TN00AB1234", "type": "scooter", "colour": "red"},
    "mine": {"plate": "TN-00-AB-1234", "type": "scooter", "colour": "red"},
}


def facts(**changes):
    """Copy FACTS with changes such as photo_plate='X' or mine_type='car'."""
    new = copy.deepcopy(FACTS)
    for key, value in changes.items():
        part, field = key.split("_", 1)
        new[part][field] = value
    return new


class Plates(unittest.TestCase):
    def test_compare(self):
        for a, b, expected in [
            ("tn 00 ab 1234", "TN-00-AB-1234", "match"),
            ("IND TN00AB1234", "TN00AB1234", "match"),
            ("TN00AB1284", "TN00AB12B4", "close"),
            ("TN00AB1234", "TN00AB1235", "mismatch"),
            ("TN00AB123", "TN00AB1234", "mismatch"),
            ("", "TN00AB1234", "unknown"),
            (None, "TN00AB1234", "unknown"),
            ("1234", "TN00AB1234", "unknown"),
        ]:
            self.assertEqual(checks.compare_plates(a, b), expected, (a, b))


class Deadline(unittest.TestCase):
    def test_days(self):
        self.assertEqual(checks.days_left("2026-12-01", date(2026, 12, 25)), 21)
        self.assertEqual(checks.days_left("2026-12-01", date(2027, 1, 15)), 0)
        self.assertEqual(checks.days_left("2026-12-01", date(2027, 1, 16)), -1)

    def test_unusable_dates(self):
        for value in ("", None, "01/12/2026", "2027-01-01"):
            self.assertIsNone(checks.days_left(value, date(2026, 12, 25)), value)


class Verdicts(unittest.TestCase):
    def test_verdicts(self):
        for changes, reason, proof, expected in [
            ({}, None, None, "looks_correct"),
            ({}, "did_it", None, "looks_correct"),
            ({}, "not_clear", None, "unclear"),
            ({"photo_plate": "KA01CD9999"}, None, None, "likely_wrong"),
            ({"photo_plate": "KA01CD9999"}, "did_it", None, "likely_wrong"),
            ({"challan_plate": "KA01CD9999"}, None, None, "likely_wrong"),
            ({"photo_type": "truck"}, None, None, "likely_wrong"),
            ({"photo_plate": "TN0OAB1234"}, "sold", True, "look_closer"),
            ({"photo_type": "motorcycle"}, None, None, "looks_correct"),
            ({"photo_colour": "black"}, None, None, "unclear"),
            ({"photo_colour": "unknown"}, None, None, "looks_correct"),
            ({"photo_plate": ""}, None, None, "unclear"),
            ({"photo_plate": ""}, "elsewhere", None, "need_proof"),
            ({}, "sold", False, "need_proof"),
            ({}, "sold", True, "can_contest"),
        ]:
            self.assertEqual(checks.decide(facts(**changes), reason, proof)[0], expected, (changes, reason))

    def test_zooming_in_settles_a_near_match(self):
        near = facts(photo_plate="TN0OAB1234")
        self.assertEqual(checks.decide(near)[0], "look_closer")
        self.assertEqual(checks.decide({**near, "zoomed_in": True})[0], "likely_wrong")


class Letters(unittest.TestCase):
    def test_no_letter_for_a_correct_challan(self):
        for verdict in ("looks_correct", "look_closer", "need_proof", "unclear"):
            self.assertEqual(checks.write_letter(FACTS, verdict, "sold", "x"), "")

    def test_letter_uses_only_known_facts(self):
        letter = checks.write_letter(facts(photo_type="truck", challan_place=""), "likely_wrong", None, "")
        self.assertIn("shows a truck. My vehicle is a scooter.", letter)
        self.assertIn("Challan number: SAMPLE-001", letter)
        for absent in (
            "Place:",
            "number plate in the offence photo reads",
            "looks red",
            "My statement",
            "None",
        ):
            self.assertNotIn(absent, letter)

    def test_every_reason_has_a_letter(self):
        for reason, text in checks.REASONS.items():
            self.assertIn(text["letter"], checks.write_letter(FACTS, "can_contest", reason, "It is wrong."))


class ColourInLetter(unittest.TestCase):
    def test_colour_only_supports_a_different_vehicle(self):
        grey = facts(photo_colour="grey")
        line = "looks grey. Mine is red."
        self.assertIn(line, checks.write_letter(grey, "can_contest", "stolen_or_cloned", ""))
        self.assertNotIn(line, checks.write_letter(grey, "can_contest", "elsewhere", ""))


class Replies(unittest.TestCase):
    def test_days_are_only_mentioned_when_known(self):
        self.assertIn(checks.SAY["days"], checks.spoken_reply("likely_wrong", "x", None, None, 0))
        self.assertIn(checks.SAY["late"], checks.spoken_reply("likely_wrong", "x", None, None, -1))
        self.assertEqual(len(checks.spoken_reply("likely_wrong", "x", None, None, None)), 3)

    def test_every_text_is_translated(self):
        strings = translate_ui.page_strings()
        self.assertIn("Sarvam is busy. Try again in a minute.", strings)
        table = json.loads((translate_ui.STATIC / "i18n.json").read_text())
        for code in translate_ui.NAMES:
            for text in strings:
                self.assertTrue(translate_ui.usable(text, table[code].get(text, "")), (code, text))


if __name__ == "__main__":
    unittest.main()
