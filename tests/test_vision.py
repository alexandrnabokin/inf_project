import unittest
from unittest.mock import patch
from fastapi import HTTPException
from main import recognize_products
from tests.support import PNG_BYTES


class VisionTest(unittest.TestCase):
    @patch("main.QwenVLModule.analyze_to_allowed_list", return_value="яйца, сыр, Яйцо, кефир")
    def test_dictionary(self, model):
        self.assertEqual(recognize_products(PNG_BYTES), ["P02", "P12"])
        self.assertTrue(model.call_args.args[0].startswith(b"\xff\xd8"))

    @patch("main.QwenVLModule.analyze_to_allowed_list", return_value="[]")
    def test_empty(self, model):
        self.assertEqual(recognize_products(PNG_BYTES), [])

    def test_bad_image(self):
        with self.assertRaises(HTTPException) as error:
            recognize_products(b"not an image")
        self.assertEqual(error.exception.status_code, 400)
