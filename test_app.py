"""Tests for the usage limit and upload checks. No API calls."""

import io
import unittest
from types import SimpleNamespace

from fastapi import HTTPException, UploadFile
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


if __name__ == "__main__":
    unittest.main()
