import json
import os
import warnings
import re
from io import BytesIO
from pathlib import Path
from PIL import Image, ImageOps
from starlette.concurrency import run_in_threadpool
from openai import OpenAIError
from QwenVLModule.qwen_module import QwenVLModule

from fastapi import FastAPI, File, HTTPException, UploadFile

from app.schemas import (
    IngredientDetail,
    ProductOut,
    RecipeDetail,
    RecipeShort,
    RecipeSource,
    RecognizeResponse,
    SearchRequest,
)
from recipe_selector import RecipeSelector, UnknownExcludedProducts

app = FastAPI(
    title="AI Recipe Assistant API",
    description="Серверная часть для проекта по распознаванию продуктов",
    version="0.4.0"
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RECIPES_PATH = os.path.join(BASE_DIR, "recipes.json")
PRODUCTS_PATH = os.path.join(BASE_DIR, "products.json")

with open(RECIPES_PATH, "r", encoding="utf-8-sig") as f:
    RECIPES_DB = json.load(f)

with open(PRODUCTS_PATH, "r", encoding="utf-8-sig") as f:
    PRODUCTS_DB = json.load(f)["products"]

PRODUCTS = {p["product_id"]: p for p in PRODUCTS_DB}
RECIPE_BY_ID = {r["recipe_id"]: r for r in RECIPES_DB["recipes"]}
INGREDIENTS_BY_RECIPE = {}
for i in RECIPES_DB["recipe_ingredients"]:
    INGREDIENTS_BY_RECIPE.setdefault(i["recipe_id"], []).append(i)

SELECTOR = RecipeSelector(RECIPES_DB, PRODUCTS_DB)


@app.get("/api/v1/ping", tags=["System"])
async def ping():
    return {"status": "success", "message": "Сервер AI Recipe Assistant работает!"}


@app.get("/api/v1/products", response_model=list[ProductOut], tags=["Products"])
async def get_products():
    return [
        ProductOut(
            product_id=product["product_id"],
            name=product["name"],
            synonyms=product.get("synonyms", []),
        )
        for product in PRODUCTS_DB
    ]


# --- BE-04 ---
@app.post("/api/v1/recognize", response_model=RecognizeResponse, tags=["ML"])
async def recognize(file: UploadFile = File(...)):  # noqa: B008
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(
            status_code=400,
            detail="Некорректный файл: требуется изображение (jpeg, png и т.д.)"
        )

    limit = 10 * 1024 * 1024
    contents = await file.read(limit + 1)
    if len(contents) > limit:
        raise HTTPException(413, "Максимальный размер файла — 10 МБ.")
    if not contents:
        raise HTTPException(400, "Файл пустой")
    ids = await run_in_threadpool(recognize_products, contents)
    return RecognizeResponse(products=ids)


def recognize_products(contents):
    try:
        with Image.open(BytesIO(contents), formats=["JPEG", "PNG"]) as image:
            if image.width * image.height > 40000000:
                raise HTTPException(413, "Уменьшите разрешение фотографии.")
            image.thumbnail((1280, 1280))
            buf = BytesIO()
            ImageOps.exif_transpose(image).convert("RGB").save(buf, "JPEG", quality=90)
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise HTTPException(400, "Не удалось открыть фото JPG или PNG.") from exc

    lookup = {name.casefold(): p["product_id"] for p in PRODUCTS_DB
              for name in [p["name"], *p.get("synonyms", [])]}
    try:
        model = QwenVLModule(str(Path(__file__).parent / "QwenVLModule/config.json"))
        with model.client:
            answer = model.analyze_to_allowed_list(
                buf.getvalue(), [p["name"] for p in PRODUCTS_DB], temperature=0)
    except OpenAIError as exc:
        raise HTTPException(503, "Проверьте Ollama и модель qwen2.5vl:7b или введите продукты вручную.") from exc
    names = (part.strip(' .-"«»[]').casefold() for part in re.split(r"[,;\n]+", answer or ""))
    return list(dict.fromkeys(lookup[n] for n in names if n in lookup))


# --- BE-05 / BE-07: поиск рецептов через модуль Вари ---
@app.post("/api/v1/recipes/search", response_model=list[RecipeShort], tags=["Recipes"])
async def search_recipes(req: SearchRequest):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            rows = SELECTOR.search(
                req.available_products,
                req.excluded_products,
                req.purchase_limit
            )
    except UnknownExcludedProducts as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Уточните исключённые продукты: {', '.join(exc.names)}"
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    results = []
    for row in rows:
        recipe_id = row["recipe_id"]
        recipe = RECIPE_BY_ID[recipe_id]
        recipe_ingredients = INGREDIENTS_BY_RECIPE.get(recipe_id, [])
        missing_names = [
            PRODUCTS[pid]["name"] for pid in row["missing_required_ingredients"]
        ]
        results.append(
            RecipeShort(
                recipe_id=recipe_id,
                name=recipe["name"],
                match_percentage=row["match_percent"],
                missing_products=missing_names,
                available_ingredients=row["available_ingredients"],
                missing_required_ingredients=row["missing_required_ingredients"],
                missing_count=row["missing_count"],
                cooking_time=recipe["cooking_time"],
                servings=recipe["servings"],
                ingredient_count=len(recipe_ingredients),
                required_count=len(
                    {
                        ingredient["product_id"]
                        for ingredient in recipe_ingredients
                        if ingredient["required"]
                    }
                ),
            )
        )
    return results


# --- BE-05 / BE-07: карточка рецепта из полного каталога Вари ---
@app.get("/api/v1/recipes/{recipe_id}", response_model=RecipeDetail, tags=["Recipes"])
async def get_recipe(recipe_id: str):
    recipe = RECIPE_BY_ID.get(recipe_id)
    if not recipe:
        raise HTTPException(status_code=404, detail="Рецепт не найден")

    ingredients_detail = []
    for ing in INGREDIENTS_BY_RECIPE.get(recipe_id, []):
        p = PRODUCTS[ing["product_id"]]
        ingredients_detail.append(
            IngredientDetail(
                product_id=p["product_id"],
                name=p["name"],
                quantity=ing["quantity"],
                unit=ing["unit"],
                required=ing["required"],
            )
        )

    sources = [
        RecipeSource(title=source.get("title", ""), url=source.get("url", ""))
        for source in recipe.get("sources", [])
    ]

    return RecipeDetail(
        recipe_id=recipe["recipe_id"],
        name=recipe["name"],
        servings=recipe["servings"],
        cooking_time=recipe["cooking_time"],
        instructions=recipe["instructions"],
        ingredients=ingredients_detail,
        sources=sources,
    )
