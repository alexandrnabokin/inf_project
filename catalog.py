"""HTTP-клиент и модели данных для Streamlit-интерфейса.

Frontend получает справочник, распознавание, результаты поиска и карточки
рецептов только через FastAPI. Локальные recipes.json/products.json читает
только backend.
"""
from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote

import requests

DEFAULT_API_URL = "http://127.0.0.1:8000"
DEFAULT_TIMEOUT = 30.0
RECOGNIZE_TIMEOUT = 300.0


class ApiError(RuntimeError):
    """Ошибка обращения к backend API, пригодная для показа пользователю."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        self.status_code = status_code
        super().__init__(message)


@dataclass(frozen=True)
class Product:
    product_id: str
    name: str
    synonyms: tuple[str, ...] = ()


@dataclass(frozen=True)
class Ingredient:
    product_id: str
    name: str
    quantity: int | float
    unit: str
    required: bool

    @property
    def quantity_text(self) -> str:
        return format_amount(self.quantity, self.unit)


@dataclass(frozen=True)
class Source:
    title: str
    url: str


@dataclass(frozen=True)
class Recipe:
    recipe_id: str
    name: str
    servings: int
    cooking_time: int
    instructions: tuple[str, ...]
    ingredients: tuple[Ingredient, ...]
    sources: tuple[Source, ...]

    @property
    def ingredient_count(self) -> int:
        return len(self.ingredients)

    @property
    def required_count(self) -> int:
        return len({item.product_id for item in self.ingredients if item.required})


@dataclass(frozen=True)
class SearchResult:
    recipe_id: str
    name: str
    servings: int
    cooking_time: int
    available_ingredient_ids: tuple[str, ...]
    missing_required_ingredient_ids: tuple[str, ...]
    missing_count: int
    match_percent: float
    ingredient_count: int
    required_count: int


def format_amount(quantity: float, unit: str) -> str:
    """Форматирует количество продукта для карточки рецепта."""
    if isinstance(quantity, bool):
        number: int | float = int(quantity)
    elif isinstance(quantity, float) and quantity.is_integer():
        number = int(quantity)
    else:
        number = quantity

    if isinstance(number, float):
        number_text = f"{number:.2f}".rstrip("0").rstrip(".").replace(".", ",")
    else:
        number_text = str(number)

    return f"{number_text} {unit}".strip()


class CatalogRepository:
    """Клиент API или совместимый локальный источник для UI."""

    def __init__(
        self,
        base_url: str = DEFAULT_API_URL,
        timeout: float = DEFAULT_TIMEOUT,
        session: requests.Session | None = None,
    ) -> None:
        self.base_url = (base_url or DEFAULT_API_URL).rstrip("/")
        self.timeout = timeout
        self._session = session or requests.Session()

        products = self._request("GET", "/api/v1/products")
        if not isinstance(products, list):
            raise ApiError("Сервер вернул некорректный справочник продуктов.")
        try:
            self._products = tuple(
                Product(
                    product_id=str(item["product_id"]),
                    name=str(item["name"]),
                    synonyms=tuple(
                        str(value) for value in item.get("synonyms", [])
                    ),
                )
                for item in products
            )
        except (KeyError, TypeError) as exc:
            raise ApiError("Сервер вернул некорректный справочник продуктов.") from exc

        self._products_by_id = {
            product.product_id: product for product in self._products
        }
        self._product_names = {
            product.product_id: product.name for product in self._products
        }
        self._products_sorted = tuple(
            sorted(
                self._products,
                key=lambda product: (product.name.casefold(), product.product_id),
            )
        )

    @property
    def products(self) -> tuple[Product, ...]:
        return self._products

    @property
    def products_sorted(self) -> tuple[Product, ...]:
        return self._products_sorted

    @property
    def product_ids(self) -> tuple[str, ...]:
        return tuple(product.product_id for product in self._products_sorted)

    def product_name(self, product_id: str) -> str:
        return self._product_names.get(product_id, product_id)

    def recognize(
        self,
        file_bytes: bytes,
        filename: str = "photo.jpg",
        mime_type: str = "image/jpeg",
    ) -> tuple[str, ...]:
        data = self._request(
            "POST",
            "/api/v1/recognize",
            files={
                "file": (
                    filename or "photo.jpg",
                    file_bytes,
                    mime_type or "image/jpeg",
                )
            },
            timeout=RECOGNIZE_TIMEOUT,
        )
        if not isinstance(data, dict) or not isinstance(data.get("products"), list):
            raise ApiError("Сервер вернул некорректный результат распознавания.")
        return tuple(str(product_id) for product_id in data["products"])

    def search(
        self,
        available_product_ids: list[str] | tuple[str, ...],
        excluded_product_ids: list[str] | tuple[str, ...],
        purchase_limit: int | str,
    ) -> tuple[SearchResult, ...]:
        data = self._request(
            "POST",
            "/api/v1/recipes/search",
            json={
                "available_products": list(available_product_ids),
                "excluded_products": list(excluded_product_ids),
                "purchase_limit": purchase_limit,
            },
        )
        if not isinstance(data, list):
            raise ApiError("Сервер вернул некорректные результаты поиска.")
        try:
            results = tuple(
                SearchResult(
                    recipe_id=str(row["recipe_id"]),
                    name=str(row["name"]),
                    servings=int(row["servings"]),
                    cooking_time=int(row["cooking_time"]),
                    available_ingredient_ids=tuple(row["available_ingredients"]),
                    missing_required_ingredient_ids=tuple(
                        row["missing_required_ingredients"]
                    ),
                    missing_count=int(row["missing_count"]),
                    match_percent=float(row["match_percentage"]),
                    ingredient_count=int(row["ingredient_count"]),
                    required_count=int(row["required_count"]),
                )
                for row in data
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ApiError("Сервер вернул некорректные результаты поиска.") from exc
        return results

    def get_recipe(self, recipe_id: str) -> Recipe:
        data = self._request(
            "GET",
            f"/api/v1/recipes/{quote(recipe_id, safe='')}",
        )
        try:
            ingredients = tuple(
                Ingredient(
                    product_id=str(item["product_id"]),
                    name=str(item["name"]),
                    quantity=item["quantity"],
                    unit=str(item["unit"]),
                    required=bool(item["required"]),
                )
                for item in data["ingredients"]
            )
            sources = tuple(
                Source(title=str(item.get("title", "")), url=str(item.get("url", "")))
                for item in data.get("sources", [])
            )
            return Recipe(
                recipe_id=str(data["recipe_id"]),
                name=str(data["name"]),
                servings=int(data["servings"]),
                cooking_time=int(data["cooking_time"]),
                instructions=tuple(str(step) for step in data["instructions"]),
                ingredients=ingredients,
                sources=sources,
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ApiError("Сервер вернул некорректную карточку рецепта.") from exc

    def _request(self, method: str, path: str, **kwargs):
        url = f"{self.base_url}{path}"
        timeout = kwargs.pop("timeout", self.timeout)
        try:
            response = self._session.request(
                method,
                url,
                timeout=timeout,
                **kwargs,
            )
        except requests.Timeout as exc:
            raise ApiError("Сервер не ответил вовремя. Попробуйте ещё раз.") from exc
        except requests.ConnectionError as exc:
            raise ApiError(
                f"Не удалось подключиться к API по адресу {self.base_url}."
            ) from exc
        except requests.RequestException as exc:
            raise ApiError("Не удалось выполнить запрос к API.") from exc

        if not response.ok:
            raise ApiError(_api_error_message(response), response.status_code)
        try:
            return response.json()
        except ValueError as exc:
            raise ApiError("Сервер вернул ответ в неожиданном формате.") from exc


def _api_error_message(response: requests.Response) -> str:
    detail: object = None
    try:
        payload = response.json()
        if isinstance(payload, dict):
            detail = payload.get("detail")
    except ValueError:
        pass

    if isinstance(detail, list):
        messages = []
        for item in detail:
            if isinstance(item, dict) and item.get("msg"):
                messages.append(str(item["msg"]))
        detail = "; ".join(messages) or None

    if detail:
        return str(detail)
    if response.status_code >= 500:
        return f"Ошибка сервера (HTTP {response.status_code})."
    return f"Запрос завершился ошибкой (HTTP {response.status_code})."
