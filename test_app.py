"""Tests for the usage limit, upload checks and plate readings. No API calls."""

import io
import unittest
from types import SimpleNamespace

from fastapi import HTTPException, UploadFile
from PIL import Image
from pypdf import PdfWriter
from starlette.datastructures import Headers

import app


def visitor(host):
    return SimpleNamespace(client=SimpleNamespace(host=host))


def upload(data, content_type):
    return UploadFile(io.BytesIO(data), filename="file", headers=Headers({"content-type": content_type}))


def pdf(pages):
    writer, out = PdfWriter(), io.BytesIO()
    for _ in range(pages):
        writer.add_blank_page(200, 200)
    writer.write(out)
    return out.getvalue()


class Spending(unittest.TestCase):
    def setUp(self):
        app.spent.clear()

    def test_one_person_cannot_use_everything(self):
        app.spend(app.PERSON_RUPEES, visitor("a"))
        with self.assertRaises(HTTPException) as refused:
            app.spend(1, visitor("a"))
        self.assertEqual(refused.exception.status_code, 429)
        app.spend(1, visitor("b"))

    def test_day_limit_holds_for_everyone(self):
        people = int(app.DAILY_RUPEES // app.READ_COST)
        for number in range(people):
            app.spend(app.READ_COST, visitor(str(number)))
        with self.assertRaises(HTTPException):
            app.spend(app.READ_COST, visitor("new"))


class Uploads(unittest.TestCase):
    def refused(self, data, content_type):
        with self.assertRaises(HTTPException) as error:
            app.load(upload(data, content_type), app.DOCUMENTS)
        return error.exception.status_code

    def test_pdf_pages(self):
        self.assertEqual(app.load(upload(pdf(2), "application/pdf"), app.DOCUMENTS)[2], "application/pdf")
        self.assertEqual(self.refused(pdf(3), "application/pdf"), 413)

    def test_wrong_or_broken_files(self):
        self.assertEqual(self.refused(pdf(1), "image/jpeg"), 415)
        self.assertEqual(self.refused(b"%PDF-1.7 broken", "application/pdf"), 415)
        self.assertEqual(self.refused(b"GIF89a", "image/gif"), 415)

    def test_images(self):
        def png(width, height):
            out = io.BytesIO()
            Image.new("1", (width, height)).save(out, "PNG")
            return out.getvalue()

        self.assertEqual(app.load(upload(png(30, 20), "image/png"), app.IMAGES)[2], "image/png")
        self.assertEqual(self.refused(png(9000, 9000), "image/png"), 415)
        self.assertEqual(self.refused(png(30, 20)[:40], "image/png"), 415)


class Plates(unittest.TestCase):
    def read(self, *plates):
        readings = [{"plate": plate, "type": "car", "colour": "red", "several": False} for plate in plates]
        return app.sarvam_api.agree(*readings)["plate"]

    def test_only_a_repeated_plate_is_kept(self):
        self.assertEqual(self.read("KA-01 AB 1234", "KA01AB1234"), "KA-01 AB 1234")
        self.assertEqual(self.read("KA-01 AB 1234", "KA01A81234"), "")
        self.assertEqual(self.read("", "KA01AB1234"), "")

    def test_type_needs_a_confirmed_plate(self):
        def kind(plate, first, second):
            reading = {"plate": plate, "colour": "red", "several": False}
            return app.sarvam_api.agree({**reading, "type": first}, {**reading, "type": second})["type"]

        self.assertEqual(kind("KA01AB1234", "truck", "truck"), "truck")
        self.assertEqual(kind("KA01AB1234", "scooter", "motorcycle"), "scooter")
        self.assertEqual(kind("KA01AB1234", "truck", "car"), "unknown")
        self.assertEqual(kind("", "car", "car"), "unknown")


if __name__ == "__main__":
    unittest.main()
