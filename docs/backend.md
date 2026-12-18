# AI Kitchen · API

Сервер на FastAPI: принимает фото, возвращает продукты, подбирает рецепты с
исключениями и лимитом, отдаёт карточку рецепта. Интерфейс AI Kitchen получает
данные только через этот API.

## Запуск

1. Открыть терминал в корне проекта.
2. Установить зависимости: `python -m pip install -r requirements.txt`.
3. Запустить сервер: `python -m uvicorn main:app --reload`.
4. Открыть `http://127.0.0.1:8000/docs`.

Если порт занят: `--port 8001`, затем открыть `http://127.0.0.1:8001/docs` и
передать этот адрес интерфейсу через `AI_KITCHEN_API_URL`.

## Маршруты

- `GET /api/v1/ping` — проверка сервера.
- `GET /api/v1/products` — справочник продуктов: `product_id`, `name`, `synonyms`.
- `POST /api/v1/recognize` — multipart-поле `file`; возвращает `{"products": [...]}`.
- `POST /api/v1/recipes/search` — `available_products`, `excluded_products`,
  `purchase_limit`; возвращает список подходящих рецептов.
- `GET /api/v1/recipes/{recipe_id}` — карточка рецепта.

## Проверка в Swagger

- `GET /api/v1/products` → 14 продуктов.
- `POST /api/v1/recognize` → Try it out → выбрать изображение → Execute → 200 и
  список ID. Файл `.txt` → 400.
- `POST /api/v1/recipes/search` → Try it out → вставить:

  ```json
  {
    "available_products": ["P01", "P02", "P03", "P04"],
    "excluded_products": [],
    "purchase_limit": 0
  }
  ```

  Ожидаемый результат: R01, R02.

  С `excluded_products: ["P02"]` и `purchase_limit: 3`:
  R02, R04, R09, R03, R06, R07.

- `GET /api/v1/recipes/R02` → карточка рецепта; неизвестный ID → 404.

## Формат поиска

Каждая строка `RecipeShort` содержит:

- `recipe_id`, `name`;
- `match_percentage`;
- `cooking_time`, `servings`, `ingredient_count`, `required_count`;
- `available_ingredients` — ID имеющихся обязательных продуктов;
- `missing_required_ingredients` — ID недостающих обязательных продуктов;
- `missing_products` — названия недостающих продуктов;
- `missing_count`.

## Формат карточки

`RecipeDetail` содержит `recipe_id`, `name`, `servings`, `cooking_time`,
`instructions`, ингредиенты с `product_id`, `name`, `quantity`, `unit`,
`required` и список `sources` с `title`, `url`.

## Примеры через curl

```sh
curl http://127.0.0.1:8000/api/v1/ping

curl http://127.0.0.1:8000/api/v1/products

curl -X POST -F "file=@QwenVLModule/photo.jpg;type=image/jpeg" \
  http://127.0.0.1:8000/api/v1/recognize

curl -X POST http://127.0.0.1:8000/api/v1/recipes/search \
  -H "Content-Type: application/json" \
  -d '{"available_products":["P01","P02","P03","P04"],"excluded_products":[],"purchase_limit":0}'

curl http://127.0.0.1:8000/api/v1/recipes/R02
```

## Распознавание

Для работы с фото нужен локальный Ollama с qwen2.5vl:7b. [Инструкция по настройке](../README.md#распознавание-фото).
При недоступности модели API возвращает 503. Поиск по ручному вводу остаётся доступен.
