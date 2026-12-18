"""Сценарные проверки Streamlit-интерфейса через живой FastAPI."""
from __future__ import annotations

import os
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from catalog import ApiError
from tests.support import PNG_BYTES, RunningApiServer

PROJECT_ROOT = Path(__file__).resolve().parents[1]
APP_PATH = PROJECT_ROOT / "app.py"
RECOGNIZED_IDS = ["P01", "P02", "P03"]


class AppFlowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.api = RunningApiServer()
        cls.api.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.api.stop()

    def setUp(self) -> None:
        self.at = AppTest.from_file(str(APP_PATH), default_timeout=15).run()
        self.assert_no_exception()

    def assert_no_exception(self) -> None:
        self.assertFalse(
            self.at.exception,
            [str(item.value) for item in self.at.exception],
        )

    def click(self, key: str) -> None:
        self.at.button(key=key).click().run()
        self.assert_no_exception()

    def titles(self) -> list[str]:
        return [item.value for item in self.at.title]

    def subheaders(self) -> list[str]:
        return [item.value for item in self.at.subheader]

    def test_photo_api_to_recipe_and_back_keeps_settings(self) -> None:
        self.assertEqual(self.titles(), ["Подбор рецептов"])

        self.at.file_uploader(key="photo_uploader").upload(
            "fridge.png", PNG_BYTES, "image/png"
        ).run()
        self.assert_no_exception()
        self.click("photo_recognize")
        self.assertEqual(self.titles(), ["Продукты"])
        self.assertEqual(
            self.at.multiselect(key="available_widget").value,
            RECOGNIZED_IDS,
        )

        self.click("products_next")
        self.assertEqual(self.titles(), ["Ограничения"])
        self.assertEqual(self.at.radio(key="purchase_limit_widget").value, 1)

        self.click("settings_search")
        self.assertEqual(self.titles(), ["Подходящие рецепты"])
        self.assertEqual(
            self.subheaders(),
            ["Рисовый омлет", "Рис с морковью и луком", "Рис с морковью и арахисом"],
        )
        self.assertEqual(
            self.at.session_state["search_params"]["available"],
            RECOGNIZED_IDS,
        )

        self.click("open_recipe_R01")
        self.assertEqual(self.titles(), ["Рисовый омлет"])
        markdown = "\n".join(item.value for item in self.at.markdown)
        self.assertIn("<td>Рис</td>", markdown)
        self.assertIn("150 г", markdown)
        self.assertIn("Отварить рис до готовности в воде.", markdown)
        self.assertIn("Совпадение", markdown)
        self.assertIn("100%", markdown)

        self.click("recipe_back_bottom")
        self.assertEqual(self.titles(), ["Подходящие рецепты"])
        self.assertIn("Рисовый омлет", self.subheaders())

        self.click("results_to_settings")
        self.assertEqual(self.titles(), ["Ограничения"])
        self.assertEqual(self.at.radio(key="purchase_limit_widget").value, 1)

        # Повторный поиск идёт через API по сохранённым продуктам и настройкам.
        self.click("settings_search")
        self.assertEqual(self.titles(), ["Подходящие рецепты"])
        self.assertIn("Рисовый омлет", self.subheaders())

        self.click("results_to_settings")
        self.click("settings_back")
        self.assertEqual(self.titles(), ["Продукты"])
        self.assertEqual(
            self.at.multiselect(key="available_widget").value,
            RECOGNIZED_IDS,
        )

    def test_search_request_uses_edited_product_list(self) -> None:
        self.click("photo_manual")
        self.at.multiselect(key="available_widget").set_value(
            ["P01", "P02", "P03"]
        ).run()
        self.assert_no_exception()
        self.click("products_next")
        self.at.radio(key="purchase_limit_widget").set_value(0).run()
        self.assert_no_exception()
        self.click("settings_search")
        self.assertEqual(self.subheaders(), ["Рисовый омлет"])

        self.click("results_to_settings")
        self.click("settings_back")
        self.at.multiselect(key="available_widget").set_value(
            ["P01", "P02", "P03", "P04"]
        ).run()
        self.assert_no_exception()
        self.click("products_next")
        self.click("settings_search")
        self.assertEqual(self.subheaders(), ["Рисовый омлет", "Рис с морковью и луком"])

    def test_limit_switch_recomputes_results(self) -> None:
        self.click("photo_manual")
        self.at.multiselect(key="available_widget").set_value(["P01"]).run()
        self.assert_no_exception()
        self.click("products_next")
        self.click("settings_search")
        self.assertEqual(self.subheaders(), ["Рисовый омлет"])

        self.click("results_to_settings")
        self.at.radio(key="purchase_limit_widget").set_value(2).run()
        self.assert_no_exception()
        self.click("settings_search")
        self.assertEqual(len(self.subheaders()), 5)
        self.assertIn("Рисовый омлет", self.subheaders())

    def test_excluding_optional_product_can_empty_results(self) -> None:
        self.click("photo_manual")
        self.at.multiselect(key="available_widget").set_value(
            ["P01", "P03", "P04"]
        ).run()
        self.assert_no_exception()
        self.click("products_next")
        self.at.radio(key="purchase_limit_widget").set_value(0).run()
        self.assert_no_exception()
        self.at.multiselect(key="excluded_widget").set_value(["P05"]).run()
        self.assert_no_exception()
        self.click("settings_search")

        warnings = [item.value for item in self.at.warning]
        self.assertTrue(
            any("Подходящих рецептов не найдено" in item for item in warnings)
        )
        self.assertEqual(
            [button.key for button in self.at.button],
            ["results_to_settings", "results_to_products"],
        )

    def test_missing_ingredient_is_shown_with_quantity(self) -> None:
        self.click("photo_manual")
        self.at.multiselect(key="available_widget").set_value(["P01"]).run()
        self.assert_no_exception()
        self.click("products_next")
        self.click("settings_search")
        self.click("open_recipe_R01")

        markdown = "\n".join(item.value for item in self.at.markdown)
        self.assertIn("Докупить: Яйцо — 2 шт.", markdown)
        self.assertNotIn("2 шт..", markdown)
        self.assertIn("Нужно купить", markdown)

    def test_recognition_error_is_rendered(self) -> None:
        self.at.file_uploader(key="photo_uploader").upload(
            "fridge.png", PNG_BYTES, "image/png"
        ).run()
        self.assert_no_exception()
        with patch(
            "catalog.CatalogRepository.recognize",
            side_effect=ApiError("Сервер недоступен."),
        ):
            self.click("photo_recognize")
        self.assertEqual(self.titles(), ["Подбор рецептов"])
        self.assertTrue(
            any(
                "Не удалось распознать продукты" in item.value
                for item in self.at.error
            )
        )

    def test_empty_recognition_result_is_handled(self) -> None:
        self.at.file_uploader(key="photo_uploader").upload(
            "fridge.png", PNG_BYTES, "image/png"
        ).run()
        self.assert_no_exception()
        with patch("catalog.CatalogRepository.recognize", return_value=()):
            self.click("photo_recognize")
        self.assertEqual(self.titles(), ["Продукты"])
        self.assertEqual(self.at.session_state["available_ids"], [])
        self.assertTrue(
            any(
                "Сервер не распознал продукты" in item.value
                for item in self.at.info
            )
        )

    def test_recipe_loading_error_is_rendered(self) -> None:
        self.click("photo_manual")
        self.at.multiselect(key="available_widget").set_value(["P01"]).run()
        self.assert_no_exception()
        self.click("products_next")
        self.click("settings_search")
        with patch(
            "catalog.CatalogRepository.get_recipe",
            side_effect=ApiError("Сервер не ответил."),
        ):
            self.click("open_recipe_R01")
        self.assertTrue(
            any(
                "Не удалось загрузить рецепт" in item.value
                for item in self.at.error
            )
        )
        self.assertIn("recipe_retry", [button.key for button in self.at.button])

    def test_api_search_error_is_rendered(self) -> None:
        self.at.session_state["screen"] = "results"
        self.at.session_state["search_params"] = {
            "available": ["P01"],
            "excluded": ["UNKNOWN"],
            "purchase_limit": 3,
        }
        self.at.session_state["search_results"] = None
        self.at.session_state["search_error"] = None
        self.at.session_state["search_loading"] = True
        self.at.run()
        self.assert_no_exception()
        errors = [item.value for item in self.at.error]
        self.assertTrue(
            any("Не удалось выполнить подбор" in item for item in errors)
        )
        self.assertTrue(
            any("Уточните исключённые продукты" in item for item in errors)
        )

    def test_error_state_is_rendered(self) -> None:
        self.at.session_state["screen"] = "results"
        self.at.session_state["search_error"] = "Тестовая ошибка подбора."
        self.at.run()
        self.assert_no_exception()
        self.assertEqual(
            [item.value for item in self.at.error],
            ["Тестовая ошибка подбора."],
        )

    def test_unknown_available_product_is_reported(self) -> None:
        self.at.session_state["screen"] = "products"
        self.at.session_state["unknown_available"] = ["Молоко"]
        self.at.run()
        self.assert_no_exception()
        warnings = [item.value for item in self.at.warning]
        self.assertTrue(any("Молоко" in item for item in warnings))

    def test_invalid_image_is_rejected(self) -> None:
        self.at.file_uploader(key="photo_uploader").upload(
            "broken.png", b"this is not an image", "image/png"
        ).run()
        self.assert_no_exception()
        self.assertTrue(
            any(
                "Не удалось открыть изображение" in item.value
                for item in self.at.error
            )
        )
        self.assertIsNone(self.at.session_state["photo_bytes"])

    def test_backend_unavailable_is_shown(self) -> None:
        with patch.dict(
            os.environ, {"AI_KITCHEN_API_URL": "http://127.0.0.1:9"}
        ):
            at = AppTest.from_file(str(APP_PATH), default_timeout=15).run()
        self.assertFalse(
            at.exception,
            [str(item.value) for item in at.exception],
        )
        self.assertTrue(
            any(
                "Не удалось загрузить данные с сервера" in item.value
                for item in at.error
            )
        )


if __name__ == "__main__":
    unittest.main()
