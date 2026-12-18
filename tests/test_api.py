"""Проверки HTTP-контракта FastAPI."""
from __future__ import annotations

import unittest

import requests

from tests.support import PNG_BYTES, RunningApiServer


class ApiContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.api = RunningApiServer()
        cls.base_url = cls.api.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.api.stop()

    def get(self, path: str) -> requests.Response:
        return requests.get(f"{self.base_url}{path}", timeout=10)

    def post_json(self, path: str, payload: dict) -> requests.Response:
        return requests.post(
            f"{self.base_url}{path}", json=payload, timeout=10
        )

    def test_ping_and_product_directory(self) -> None:
        self.assertEqual(self.get("/api/v1/ping").json()["status"], "success")

        response = self.get("/api/v1/products")
        self.assertEqual(response.status_code, 200)
        products = response.json()
        self.assertEqual(len(products), 14)
        self.assertEqual(products[0]["product_id"], "P01")
        self.assertEqual(products[0]["name"], "Рис")
        self.assertIn("рисовая крупа", products[0]["synonyms"])

    def test_recognize_accepts_image_and_rejects_non_image(self) -> None:
        response = requests.post(
            f"{self.base_url}/api/v1/recognize",
            files={"file": ("photo.png", PNG_BYTES, "image/png")},
            timeout=10,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["products"], ["P01", "P02", "P03"])

        bad = requests.post(
            f"{self.base_url}/api/v1/recognize",
            files={"file": ("notes.txt", b"text", "text/plain")},
            timeout=10,
        )
        self.assertEqual(bad.status_code, 400)

    def test_search_returns_enriched_result_fields(self) -> None:
        response = self.post_json(
            "/api/v1/recipes/search",
            {
                "available_products": ["P01", "P02", "P03", "P04"],
                "excluded_products": [],
                "purchase_limit": 0,
            },
        )
        self.assertEqual(response.status_code, 200)
        rows = response.json()
        self.assertEqual([row["recipe_id"] for row in rows], ["R01", "R02"])

        r02 = rows[1]
        self.assertEqual(r02["match_percentage"], 100.0)
        self.assertEqual(r02["cooking_time"], 25)
        self.assertEqual(r02["servings"], 2)
        self.assertEqual(r02["ingredient_count"], 4)
        self.assertEqual(r02["required_count"], 3)
        self.assertEqual(r02["available_ingredients"], ["P01", "P03", "P04"])
        self.assertEqual(r02["missing_required_ingredients"], [])
        self.assertEqual(r02["missing_products"], [])

    def test_empty_search_result(self) -> None:
        response = self.post_json(
            "/api/v1/recipes/search",
            {
                "available_products": [],
                "excluded_products": [],
                "purchase_limit": 0,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_unknown_exclusion_returns_400(self) -> None:
        response = self.post_json(
            "/api/v1/recipes/search",
            {
                "available_products": ["P01"],
                "excluded_products": ["Булгур"],
                "purchase_limit": 3,
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Булгур", response.json()["detail"])

    def test_recipe_card_contains_quantities_and_sources(self) -> None:
        response = self.get("/api/v1/recipes/R02")
        self.assertEqual(response.status_code, 200)
        recipe = response.json()
        self.assertEqual(recipe["name"], "Рис с морковью и луком")
        self.assertEqual(recipe["servings"], 2)
        self.assertEqual(recipe["cooking_time"], 25)
        self.assertTrue(recipe["instructions"])
        self.assertTrue(recipe["sources"])

        rice = next(
            item for item in recipe["ingredients"]
            if item["product_id"] == "P01"
        )
        self.assertEqual(rice["quantity"], 150)
        self.assertEqual(rice["unit"], "г")
        self.assertTrue(rice["required"])

    def test_unknown_recipe_returns_404(self) -> None:
        response = self.get("/api/v1/recipes/R99")
        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
