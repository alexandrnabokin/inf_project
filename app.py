"""AI Kitchen: пятиэкранный интерфейс подбора рецептов на Streamlit."""
from __future__ import annotations

import hashlib
import html
import os
from io import BytesIO
from urllib.parse import urlsplit

import streamlit as st
from PIL import Image

from catalog import ApiError, CatalogRepository

MAX_UPLOAD_BYTES = 10 * 1024 * 1024

LIMIT_OPTIONS: tuple[int | str, ...] = (0, 1, 2, 3, "unlimited")
LIMIT_LABELS: dict[int | str, str] = {
    0: "0 продуктов",
    1: "1 продукт",
    2: "2 продукта",
    3: "3 продукта",
    "unlimited": "Без ограничений",
}

SCREENS: dict[str, tuple[int, str]] = {
    "photo": (1, "Фото"),
    "products": (2, "Продукты"),
    "settings": (3, "Ограничения"),
    "results": (4, "Результаты"),
    "recipe": (5, "Рецепт"),
}

CSS = """
<style>
:root {
    --ink: #27322D;
    --muted: #6E7772;
    --green: #357354;
    --green-dark: #285B42;
    --line: #DDE1DA;
    --card: #FFFFFF;
}

.stApp {
    background: #F3F1EC;
}

header[data-testid="stHeader"] {
    display: none;
}

.block-container {
    max-width: 720px;
    padding-top: 2rem;
    padding-bottom: 4rem;
}

h1 {
    color: var(--ink) !important;
    font-size: 2rem !important;
    font-weight: 750 !important;
    letter-spacing: -0.02em;
    line-height: 1.18 !important;
    padding-bottom: 0.15rem;
}

h2, h3 {
    color: var(--ink) !important;
    letter-spacing: -0.01em;
}

.brand {
    color: #2D4739;
    font-size: 1.05rem;
    font-weight: 750;
    letter-spacing: 0.01em;
    margin-bottom: 0.1rem;
}

.brand-mark {
    display: inline-block;
    width: 9px;
    height: 9px;
    border-radius: 50%;
    background: var(--green);
    margin-right: 9px;
    vertical-align: 1px;
}

.lead {
    color: var(--muted);
    font-size: 1rem;
    line-height: 1.55;
    margin-top: -0.35rem;
    margin-bottom: 1.1rem;
}

.note {
    background: #F7F3E8;
    border-left: 3px solid #B7A15E;
    border-radius: 4px;
    color: #5F5844;
    font-size: 0.9rem;
    line-height: 1.45;
    margin: 0.55rem 0 0.9rem;
    padding: 0.7rem 0.85rem;
}

.note-success {
    background: #EEF5EF;
    border-left-color: #5C8F6E;
    color: #365542;
}

.match-head {
    align-items: baseline;
    color: var(--muted);
    display: flex;
    font-size: 0.86rem;
    justify-content: space-between;
    margin-top: 0.65rem;
}

.match-value {
    color: var(--ink);
    font-weight: 700;
}

.match-track {
    background: #E1E5DE;
    border-radius: 4px;
    height: 6px;
    margin-top: 0.35rem;
    margin-bottom: 0.45rem;
    overflow: hidden;
}

.match-fill {
    background: var(--green);
    height: 100%;
}

.product-line {
    color: var(--ink);
    font-size: 0.94rem;
    line-height: 1.5;
    margin: 0.35rem 0 0.35rem;
}

.product-line .label {
    color: var(--muted);
}

.ingredients-table {
    border-collapse: collapse;
    font-size: 0.94rem;
    margin: 0.25rem 0 0.75rem;
    width: 100%;
}

.ingredients-table th {
    border-bottom: 1px solid var(--line);
    color: var(--muted);
    font-size: 0.78rem;
    font-weight: 600;
    letter-spacing: 0.03em;
    padding: 0 0.5rem 0.45rem 0;
    text-align: left;
    text-transform: uppercase;
}

.ingredients-table td {
    border-bottom: 1px solid #E8EBE5;
    padding: 0.55rem 0.5rem 0.55rem 0;
    vertical-align: top;
}

.ingredients-table td:last-child,
.ingredients-table th:last-child {
    padding-right: 0;
    white-space: nowrap;
}

.ingredients-table .amount {
    color: var(--muted);
    white-space: nowrap;
}

.ing-status-ok {
    color: var(--green);
    font-weight: 600;
}

.ing-status-buy {
    color: #9A4C32;
    font-weight: 600;
}

.ing-status-optional {
    color: var(--muted);
}

.steps {
    margin-top: 0.3rem;
    padding-left: 1.25rem;
}

.steps li {
    line-height: 1.55;
    margin-bottom: 0.5rem;
}

.source-link {
    color: var(--green) !important;
    display: block;
    font-weight: 600;
    line-height: 1.5;
    margin-bottom: 0.25rem;
    text-decoration: none !important;
}

.source-link:hover {
    text-decoration: underline !important;
}

div[data-testid="stImage"] img {
    display: block;
    margin: 0 auto;
    max-height: 360px;
    max-width: 100%;
    width: auto !important;
}

div.stButton > button {
    border-radius: 10px;
    font-weight: 600;
}

div.stButton > button[kind="primary"] {
    background: var(--green);
    border-color: var(--green);
}

div.stButton > button[kind="primary"]:hover {
    background: var(--green-dark);
    border-color: var(--green-dark);
}

@media (max-width: 640px) {
    .block-container {
        padding-left: 1rem;
        padding-right: 1rem;
        padding-top: 1.15rem;
    }

    h1 {
        font-size: 1.7rem !important;
    }
}
</style>
"""


def api_base_url() -> str:
    value = os.environ.get("AI_KITCHEN_API_URL", "http://127.0.0.1:8000")
    return value.strip().rstrip("/") or "http://127.0.0.1:8000"


def get_repository() -> CatalogRepository:
    base_url = api_base_url()
    repository = st.session_state.get("repository")
    if repository is None or repository.base_url != base_url:
        repository = CatalogRepository(base_url)
        st.session_state.repository = repository
    return repository


def init_state() -> None:
    defaults = {
        "screen": "photo",
        "repository": None,
        "photo_bytes": None,
        "photo_name": "",
        "photo_mime": "image/jpeg",
        "photo_hash": "",
        "recognized_photo_hash": "",
        "products_prepared": False,
        "available_ids": [],
        "unknown_available": [],
        "excluded_ids": [],
        "purchase_limit": 1,
        "recognition_notice": "",
        "search_results": None,
        "search_error": None,
        "search_loading": False,
        "search_params": None,
        "selected_recipe_id": None,
        "selected_result": None,
        "selected_recipe": None,
        "recipe_loading": False,
        "recipe_error": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = list(value) if isinstance(value, list) else value

    if st.session_state.screen not in SCREENS:
        st.session_state.screen = "photo"
    if st.session_state.purchase_limit not in LIMIT_OPTIONS:
        st.session_state.purchase_limit = 1


def go_to(screen: str) -> None:
    st.session_state.screen = screen
    st.rerun()


def invalidate_search() -> None:
    st.session_state.search_results = None
    st.session_state.search_error = None
    st.session_state.search_loading = False
    st.session_state.search_params = None
    st.session_state.selected_recipe_id = None
    st.session_state.selected_result = None
    st.session_state.selected_recipe = None
    st.session_state.recipe_loading = False
    st.session_state.recipe_error = None


def clear_search() -> None:
    invalidate_search()


def sync_available_widget() -> None:
    st.session_state.available_ids = list(st.session_state.available_widget)
    st.session_state.recognition_notice = ""
    invalidate_search()


def sync_excluded_widget() -> None:
    st.session_state.excluded_ids = list(st.session_state.excluded_widget)
    invalidate_search()


def sync_limit_widget() -> None:
    st.session_state.purchase_limit = st.session_state.purchase_limit_widget
    invalidate_search()


def plural(number: int, one: str, few: str, many: str) -> str:
    value = abs(int(number)) % 100
    if 11 <= value <= 19:
        return many
    last = value % 10
    if last == 1:
        return one
    if 2 <= last <= 4:
        return few
    return many


def format_percent(value: float) -> str:
    number = round(float(value), 1)
    if number.is_integer():
        return f"{int(number)}%"
    return f"{number:.1f}".replace(".", ",") + "%"


def names_text(
    repo: CatalogRepository,
    product_ids: list[str] | tuple[str, ...] | set[str],
    empty: str = "—",
) -> str:
    names = sorted(
        {repo.product_name(product_id) for product_id in product_ids},
        key=str.casefold,
    )
    if not names:
        return empty
    return ", ".join(html.escape(name) for name in names)


def render_header(screen: str) -> None:
    step, label = SCREENS[screen]
    st.markdown(
        '<div class="brand"><span class="brand-mark"></span>AI Kitchen</div>',
        unsafe_allow_html=True,
    )
    st.caption(f"Шаг {step} из 5 · {label}")
    st.divider()


def is_supported_image(file_bytes: bytes) -> bool:
    try:
        with Image.open(BytesIO(file_bytes)) as image:
            image.verify()
    except Exception:  # noqa: BLE001 - любая ошибка чтения файла должна быть показана пользователю
        return False
    return True


def render_match(percent: float) -> None:
    clamped = max(0.0, min(100.0, float(percent)))
    st.markdown(
        f'<div class="match-head"><span>Совпадение</span>'
        f'<span class="match-value">{format_percent(clamped)}</span></div>'
        f'<div class="match-track"><div class="match-fill" '
        f'style="width:{clamped:.1f}%"></div></div>',
        unsafe_allow_html=True,
    )


def apply_recognition(
    repo: CatalogRepository, product_ids: tuple[str, ...]
) -> None:
    known_ids = set(repo.product_ids)
    unique_ids = list(dict.fromkeys(product_ids))
    st.session_state.available_ids = [
        product_id for product_id in unique_ids if product_id in known_ids
    ]
    st.session_state.unknown_available = [
        product_id for product_id in unique_ids if product_id not in known_ids
    ]
    st.session_state.products_prepared = True
    st.session_state.recognized_photo_hash = st.session_state.photo_hash
    st.session_state.recognition_notice = (
        ""
        if st.session_state.available_ids
        else "Сервер не распознал продукты. Добавьте их вручную."
    )
    clear_search()


def recognize_with_api(repo: CatalogRepository) -> bool:
    if st.session_state.photo_bytes is None:
        st.error("Сначала загрузите фотографию.")
        return False

    try:
        with st.spinner("Распознаём продукты..."):
            product_ids = repo.recognize(
                st.session_state.photo_bytes,
                st.session_state.photo_name,
                st.session_state.photo_mime,
            )
    except ApiError as exc:
        st.error(f"Не удалось распознать продукты: {exc}")
        return False

    apply_recognition(repo, product_ids)
    return True


def mark_products_prepared() -> None:
    st.session_state.products_prepared = True
    if st.session_state.photo_bytes is not None:
        st.session_state.recognized_photo_hash = st.session_state.photo_hash


def render_photo_screen(repo: CatalogRepository) -> None:
    st.title("Подбор рецептов")
    st.markdown(
        '<p class="lead">Загрузите фотографию продуктов или выберите продукты '
        'вручную. Перед поиском список можно проверить и изменить.</p>',
        unsafe_allow_html=True,
    )

    uploaded_file = st.file_uploader(
        "Фотография холодильника или продуктов",
        type=["jpg", "jpeg", "png"],
        help="JPG, JPEG или PNG размером до 10 МБ.",
        key="photo_uploader",
    )

    if uploaded_file is not None:
        file_bytes = uploaded_file.getvalue()
        file_hash = hashlib.sha256(file_bytes).hexdigest()
        if len(file_bytes) > MAX_UPLOAD_BYTES:
            st.error("Файл больше 10 МБ. Выберите изображение меньшего размера.")
        elif file_hash != st.session_state.photo_hash:
            if not is_supported_image(file_bytes):
                st.error(
                    "Не удалось открыть изображение. Загрузите файл "
                    "JPG, JPEG или PNG."
                )
            else:
                st.session_state.photo_bytes = file_bytes
                st.session_state.photo_name = uploaded_file.name
                st.session_state.photo_mime = uploaded_file.type or "image/jpeg"
                st.session_state.photo_hash = file_hash

    photo_exists = st.session_state.photo_bytes is not None
    if photo_exists:
        st.image(
            st.session_state.photo_bytes,
            caption=st.session_state.photo_name,
            width="stretch",
        )
        if uploaded_file is None:
            st.caption("Фото сохранено в текущей сессии.")

    prepared = st.session_state.products_prepared
    new_photo = (
        photo_exists
        and st.session_state.photo_hash != st.session_state.recognized_photo_hash
    )

    if prepared:
        if new_photo:
            st.caption(
                "Новое фото ещё не обработано. Текущий список продуктов сохранён."
            )
            if st.button(
                "Продолжить с текущим списком",
                key="photo_continue",
                type="primary",
                width="stretch",
            ):
                go_to("products")
            st.caption(
                "Новое фото заменит текущий список продуктов результатом распознавания."
            )
            recognize_new_clicked = st.button(
                "Распознать новое фото",
                key="photo_recognize_new",
                width="stretch",
            )
            if recognize_new_clicked and recognize_with_api(repo):
                go_to("products")
        else:
            if st.button(
                "Продолжить к продуктам",
                key="photo_continue",
                type="primary",
                width="stretch",
            ):
                go_to("products")
        return

    if photo_exists:
        recognize_clicked = st.button(
            "Распознать продукты",
            key="photo_recognize",
            type="primary",
            width="stretch",
        )
        if recognize_clicked and recognize_with_api(repo):
            go_to("products")
        if st.button(
            "Ввести продукты вручную",
            key="photo_manual",
            width="stretch",
        ):
            mark_products_prepared()
            go_to("products")
    else:
        if st.button(
            "Ввести продукты вручную",
            key="photo_manual",
            type="primary",
            width="stretch",
        ):
            mark_products_prepared()
            go_to("products")


def render_products_screen(repo: CatalogRepository) -> None:
    st.title("Продукты")
    st.markdown(
        '<p class="lead">Проверьте список и отметьте продукты, которые есть '
        'в наличии. Это список, по которому будет выполняться подбор.</p>',
        unsafe_allow_html=True,
    )

    if st.session_state.recognition_notice:
        st.info(st.session_state.recognition_notice)

    if st.session_state.unknown_available:
        unknown = ", ".join(
            html.escape(str(name)) for name in st.session_state.unknown_available
        )
        st.warning(
            f"Не удалось сопоставить со справочником: {unknown}. "
            "Эти позиции не участвуют в подборе."
        )

    options = list(repo.product_ids)
    allowed = set(options)
    cleaned = [
        product_id
        for product_id in st.session_state.available_ids
        if product_id in allowed
    ]
    if cleaned != st.session_state.available_ids:
        st.session_state.available_ids = cleaned
    st.session_state.available_widget = list(st.session_state.available_ids)

    st.multiselect(
        "Что есть в наличии",
        options=options,
        key="available_widget",
        format_func=repo.product_name,
        placeholder="Выберите продукты из справочника",
        help="Можно выбрать несколько продуктов. Синонимы из каталога "
        "относятся к одной позиции.",
        on_change=sync_available_widget,
        select_all=False,
        filter_mode="contains",
    )

    count = len(st.session_state.available_ids)
    st.caption(
        f"Выбрано: {count} из {len(options)}. В списке только продукты "
        "из справочника."
    )

    back_column, next_column = st.columns([1, 2])
    with back_column:
        if st.button("К фото", key="products_back", width="stretch"):
            go_to("photo")
    with next_column:
        if st.button(
            "К ограничениям",
            key="products_next",
            type="primary",
            width="stretch",
        ):
            go_to("settings")


def render_settings_screen(repo: CatalogRepository) -> None:
    st.title("Ограничения")
    st.markdown(
        '<p class="lead">Укажите, сколько продуктов готовы докупить и какие '
        'продукты нужно исключить.</p>',
        unsafe_allow_html=True,
    )

    options = list(repo.product_ids)
    allowed = set(options)
    cleaned_excluded = [
        product_id
        for product_id in st.session_state.excluded_ids
        if product_id in allowed
    ]
    if cleaned_excluded != st.session_state.excluded_ids:
        st.session_state.excluded_ids = cleaned_excluded
    st.session_state.purchase_limit_widget = st.session_state.purchase_limit
    st.session_state.excluded_widget = list(st.session_state.excluded_ids)

    st.radio(
        "Сколько продуктов готовы докупить?",
        options=LIMIT_OPTIONS,
        key="purchase_limit_widget",
        format_func=lambda value: LIMIT_LABELS[value],
        horizontal=True,
        help="Учитываются только отсутствующие обязательные продукты.",
        on_change=sync_limit_widget,
    )

    st.multiselect(
        "Какие продукты исключить?",
        options=options,
        key="excluded_widget",
        format_func=repo.product_name,
        placeholder="Продукты, которые не должны попасть в рецепты",
        help="Рецепт исключается, даже если продукт необязательный или "
        "уже есть в наличии.",
        on_change=sync_excluded_widget,
        select_all=False,
        filter_mode="contains",
    )

    available = set(st.session_state.available_ids)
    excluded = set(st.session_state.excluded_ids)
    overlap = sorted(
        available & excluded,
        key=lambda product_id: repo.product_name(product_id).casefold(),
    )
    if overlap:
        st.caption(
            "Исключение имеет приоритет: "
            f"{names_text(repo, overlap)} не будет учитываться как имеющийся продукт."
        )

    back_column, search_column = st.columns([1, 2])
    with back_column:
        if st.button("К продуктам", key="settings_back", width="stretch"):
            go_to("products")
    with search_column:
        if st.button(
            "Подобрать рецепты",
            key="settings_search",
            type="primary",
            width="stretch",
        ):
            st.session_state.search_params = {
                "available": list(st.session_state.available_ids),
                "excluded": list(st.session_state.excluded_ids),
                "purchase_limit": st.session_state.purchase_limit,
            }
            st.session_state.search_results = None
            st.session_state.search_error = None
            st.session_state.search_loading = True
            st.session_state.selected_recipe_id = None
            st.session_state.selected_result = None
            st.session_state.selected_recipe = None
            st.session_state.recipe_loading = False
            st.session_state.recipe_error = None
            st.session_state.screen = "results"
            st.rerun()


def run_search(repo: CatalogRepository) -> None:
    params = st.session_state.search_params
    if not params:
        st.session_state.search_error = (
            "Не удалось получить параметры подбора. Вернитесь к ограничениям "
            "и повторите поиск."
        )
        st.session_state.search_loading = False
        return

    try:
        results = repo.search(
            params["available"],
            params["excluded"],
            params["purchase_limit"],
        )
    except ApiError as exc:
        st.session_state.search_error = f"Не удалось выполнить подбор: {exc}"
        st.session_state.search_results = None
    except Exception:  # noqa: BLE001 - интерфейс должен показать ошибку, а не упасть
        st.session_state.search_error = (
            "Не удалось выполнить подбор рецептов. Повторите попытку."
        )
        st.session_state.search_results = None
    else:
        st.session_state.search_results = tuple(results)
        st.session_state.search_error = None
    finally:
        st.session_state.search_loading = False


def render_search_actions() -> None:
    st.caption("Вернитесь к ограничениям или измените список продуктов.")
    left, right = st.columns(2)
    with left:
        if st.button("Изменить ограничения", key="results_to_settings", width="stretch"):
            go_to("settings")
    with right:
        if st.button("Изменить продукты", key="results_to_products", width="stretch"):
            go_to("products")


def render_results_screen(repo: CatalogRepository) -> None:
    st.title("Подходящие рецепты")

    if st.session_state.search_loading:
        st.caption("Выполняется поиск по каталогу.")
        with st.spinner("Подбираем рецепты..."):
            run_search(repo)
        st.rerun()
        return

    if st.session_state.search_error:
        st.error(st.session_state.search_error)
        render_search_actions()
        return

    results = st.session_state.search_results
    if results is None:
        st.info("Подбор ещё не запускался.")
        render_search_actions()
        return

    params = st.session_state.search_params
    if params:
        limit_label = LIMIT_LABELS[params["purchase_limit"]]
        excluded_names = names_text(repo, params["excluded"], empty="нет")
        st.caption(
            f"Лимит докупки: {limit_label}. Исключено: {excluded_names}. "
            f"Продуктов в наличии: {len(params['available'])}."
        )

    if not results:
        st.warning(
            "Подходящих рецептов не найдено. Увеличьте лимит докупки или "
            "измените список продуктов и исключений."
        )
        render_search_actions()
        return

    count = len(results)
    st.caption(
        f"Найдено: {count} {plural(count, 'рецепт', 'рецепта', 'рецептов')}."
    )

    for result in results:
        with st.container(border=True):
            st.subheader(result.name)
            st.caption(
                f"{result.cooking_time} мин · {result.servings} "
                f"{plural(result.servings, 'порция', 'порции', 'порций')} · "
                f"ингредиентов: {result.ingredient_count}"
            )
            render_match(result.match_percent)

            present_names = names_text(
                repo, result.available_ingredient_ids, empty="нет"
            )
            missing_names = names_text(
                repo, result.missing_required_ingredient_ids, empty="ничего"
            )
            missing_label = (
                f"Докупить ({result.missing_count}):"
                if result.missing_count
                else "Докупить:"
            )
            st.markdown(
                f'<p class="product-line"><span class="label">Есть:</span> '
                f"{present_names}</p>"
                f'<p class="product-line"><span class="label">{missing_label}</span> '
                f"{missing_names}</p>",
                unsafe_allow_html=True,
            )

            if st.button(
                "Открыть рецепт",
                key=f"open_recipe_{result.recipe_id}",
                width="stretch",
            ):
                st.session_state.selected_recipe_id = result.recipe_id
                st.session_state.selected_result = result
                st.session_state.selected_recipe = None
                st.session_state.recipe_error = None
                st.session_state.recipe_loading = True
                go_to("recipe")

    st.markdown("<div style='height: 0.5rem'></div>", unsafe_allow_html=True)
    render_search_actions()


def render_recipe_screen(repo: CatalogRepository) -> None:
    recipe_id = st.session_state.selected_recipe_id
    result = st.session_state.selected_result

    if not recipe_id:
        st.error("Рецепт не выбран. Вернитесь к результатам подбора.")
        render_search_actions()
        return

    if result is None or result.recipe_id != recipe_id:
        search_results = st.session_state.search_results or ()
        result = next(
            (item for item in search_results if item.recipe_id == recipe_id),
            None,
        )

    if result is None:
        st.error(
            "Нет данных о совпадении для этого рецепта. Откройте его "
            "из результатов поиска."
        )
        render_search_actions()
        return

    if st.session_state.recipe_loading:
        with st.spinner("Загружаем рецепт..."):
            try:
                st.session_state.selected_recipe = repo.get_recipe(recipe_id)
            except ApiError as exc:
                st.session_state.recipe_error = str(exc)
                st.session_state.selected_recipe = None
            finally:
                st.session_state.recipe_loading = False
        st.rerun()
        return

    recipe = st.session_state.selected_recipe

    if st.session_state.recipe_error:
        if st.button("К результатам", key="recipe_top_back"):
            go_to("results")
        st.error(
            f"Не удалось загрузить рецепт: {st.session_state.recipe_error}"
        )
        if st.button("Повторить загрузку", key="recipe_retry"):
            st.session_state.recipe_loading = True
            st.session_state.recipe_error = None
            st.rerun()
        render_search_actions()
        return

    if recipe is None:
        st.session_state.recipe_loading = True
        st.rerun()
        return

    if st.button("К результатам", key="recipe_top_back"):
        go_to("results")

    st.title(recipe.name)
    st.caption(
        f"{recipe.cooking_time} мин · {recipe.servings} "
        f"{plural(recipe.servings, 'порция', 'порции', 'порций')} · "
        f"ингредиентов: {recipe.ingredient_count}"
    )
    render_match(result.match_percent)

    available_required = set(result.available_ingredient_ids)
    missing_required = set(result.missing_required_ingredient_ids)
    params = st.session_state.search_params or {}
    available_optional_scope = set(
        params.get("available", st.session_state.available_ids)
    ) - set(params.get("excluded", st.session_state.excluded_ids))

    st.subheader("Состав")
    if missing_required:
        to_buy = [
            f"{html.escape(ingredient.name)} — {html.escape(ingredient.quantity_text)}"
            for ingredient in recipe.ingredients
            if ingredient.required and ingredient.product_id in missing_required
        ]
        st.markdown(
            f'<div class="note">Докупить: {"; ".join(to_buy)}</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            '<div class="note note-success">Все обязательные продукты есть.</div>',
            unsafe_allow_html=True,
        )

    rows: list[str] = []
    for ingredient in recipe.ingredients:
        if ingredient.required:
            if ingredient.product_id in available_required:
                status = "Есть"
                status_class = "ing-status-ok"
            else:
                status = "Нужно купить"
                status_class = "ing-status-buy"
        elif ingredient.product_id in available_optional_scope:
            status = "Необязательный, есть"
            status_class = "ing-status-optional"
        else:
            status = "Необязательный"
            status_class = "ing-status-optional"

        rows.append(
            "<tr>"
            f"<td>{html.escape(ingredient.name)}</td>"
            f'<td class="amount">{html.escape(ingredient.quantity_text)}</td>'
            f'<td class="{status_class}">{status}</td>'
            "</tr>"
        )

    st.markdown(
        '<table class="ingredients-table">'
        "<thead><tr><th>Продукт</th><th>Количество</th><th>Наличие</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody>"
        "</table>",
        unsafe_allow_html=True,
    )
    st.caption(
        "Необязательные продукты не влияют на процент совпадения "
        "и количество продуктов для докупки."
    )

    st.subheader("Приготовление")
    steps = "".join(
        f"<li>{html.escape(step)}</li>" for step in recipe.instructions
    )
    if steps:
        st.markdown(f'<ol class="steps">{steps}</ol>', unsafe_allow_html=True)
    else:
        st.info("Шаги приготовления не указаны.")

    if recipe.sources:
        st.subheader("Источники")
        for source in recipe.sources:
            title = html.escape(source.title or source.url)
            parts = urlsplit(source.url)
            if parts.scheme in {"http", "https"} and parts.netloc:
                safe_url = html.escape(source.url, quote=True)
                st.markdown(
                    f'<a class="source-link" href="{safe_url}" target="_blank" '
                    f'rel="noopener noreferrer">{title}</a>',
                    unsafe_allow_html=True,
                )
            else:
                st.write(source.title or source.url)

    st.markdown("<div style='height: 0.5rem'></div>", unsafe_allow_html=True)
    left, right = st.columns(2)
    with left:
        if st.button("К результатам", key="recipe_back_bottom", width="stretch"):
            go_to("results")
    with right:
        if st.button(
            "Изменить ограничения",
            key="recipe_to_settings",
            width="stretch",
        ):
            go_to("settings")


def main() -> None:
    st.set_page_config(
        page_title="AI Kitchen",
        layout="centered",
        initial_sidebar_state="collapsed",
    )
    st.markdown(CSS, unsafe_allow_html=True)
    init_state()

    try:
        if st.session_state.get("repository") is None:
            with st.spinner("Подключаемся к API..."):
                repo = get_repository()
        else:
            repo = get_repository()
    except ApiError as exc:
        st.markdown(
            '<div class="brand"><span class="brand-mark"></span>AI Kitchen</div>',
            unsafe_allow_html=True,
        )
        st.error(f"Не удалось загрузить данные с сервера: {exc}")
        st.caption(f"Адрес API: {api_base_url()}")
        with st.expander("Технические детали"):
            st.code(f"{type(exc).__name__}: {exc}")
        if st.button("Повторить подключение", key="startup_retry"):
            st.session_state.repository = None
            st.rerun()
        st.stop()

    render_header(st.session_state.screen)

    if st.session_state.screen == "photo":
        render_photo_screen(repo)
    elif st.session_state.screen == "products":
        render_products_screen(repo)
    elif st.session_state.screen == "settings":
        render_settings_screen(repo)
    elif st.session_state.screen == "results":
        render_results_screen(repo)
    else:
        render_recipe_screen(repo)


main()
