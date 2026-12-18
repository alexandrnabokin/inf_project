
from pydantic import BaseModel, Field


class RecognizeResponse(BaseModel):
    products: list[str]


class ProductOut(BaseModel):
    product_id: str
    name: str
    synonyms: list[str] = Field(default_factory=list)


class SearchRequest(BaseModel):
    available_products: list[str]
    excluded_products: list[str] = Field(default_factory=list)
    # 0, 1, 2, 3 или "unlimited"
    purchase_limit: int | str = "unlimited"


class RecipeShort(BaseModel):
    recipe_id: str
    name: str
    match_percentage: float
    missing_products: list[str]
    available_ingredients: list[str]
    missing_required_ingredients: list[str]
    missing_count: int
    cooking_time: int
    servings: int
    ingredient_count: int
    required_count: int


class IngredientDetail(BaseModel):
    product_id: str
    name: str
    quantity: float
    unit: str
    required: bool


class RecipeSource(BaseModel):
    title: str
    url: str


class RecipeDetail(BaseModel):
    recipe_id: str
    name: str
    servings: int
    cooking_time: int
    instructions: list[str]
    ingredients: list[IngredientDetail]
    sources: list[RecipeSource] = Field(default_factory=list)
