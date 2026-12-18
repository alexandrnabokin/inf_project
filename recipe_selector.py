"""Независимый модуль подбора рецептов REC-02 (Python 3.10+)."""
import json
from pathlib import Path
from fractions import Fraction
import warnings


class UnknownExcludedProducts(ValueError):
    """Подбор остановлен до уточнения исключений."""
    def __init__(self, names):
        self.names = names
        super().__init__('Уточните исключённые продукты: ' + ', '.join(names))


def normalize(text):
    return ' '.join(text.casefold().split())


class RecipeSelector:
    def __init__(self, catalog, products):
        self.index = {}
        ids = set()
        for p in products:
            pid = p['product_id']
            if pid in ids:
                raise ValueError(f'Повторный product_id: {pid}')
            ids.add(pid)
            for name in [pid, p['name'], *p['synonyms']]:
                key = normalize(name)
                if key in self.index and self.index[key] != pid:
                    raise ValueError(f'Неоднозначное название: {name}')
                self.index[key] = pid
        groups = {}
        for r in catalog['recipes']:
            rid = r['recipe_id']
            if rid in groups:
                raise ValueError(f'Повторный recipe_id: {rid}')
            time = r['cooking_time']
            if type(time) is not int or time <= 0:
                raise ValueError(f'Некорректное cooking_time: {rid}')
            groups[rid] = (time, set(), set())
        for i in catalog['recipe_ingredients']:
            rid, pid = i['recipe_id'], i['product_id']
            if rid not in groups or pid not in ids:
                raise ValueError(f'Некорректная ссылка: {rid}/{pid}')
            if type(i['required']) is not bool:
                raise ValueError('required должен быть Boolean')
            _, all_ids, required = groups[rid]
            all_ids.add(pid)
            if i['required']:
                required.add(pid)
        for rid, (_, _, required) in groups.items():
            if not required:
                raise ValueError(f'Нет обязательных ингредиентов: {rid}')
        self.groups = groups

    @classmethod
    def from_files(cls, recipes_path, products_path):
        catalog = json.loads(Path(recipes_path).read_text(encoding='utf-8-sig'))
        products = json.loads(Path(products_path).read_text(encoding='utf-8-sig'))
        return cls(catalog, products['products'] if isinstance(products, dict) else products)

    def resolve(self, names):
        known, unknown = set(), []
        if isinstance(names, str):
            raise TypeError('Ожидается список продуктов, а не строка')
        for name in names:
            pid = self.index.get(normalize(name))
            if pid is None:
                unknown.append(name)
            else:
                known.add(pid)
        return known, list(dict.fromkeys(unknown))

    def search(self, available_products, excluded_products, purchase_limit):
        if not (purchase_limit == 'unlimited' or
                type(purchase_limit) is int and purchase_limit in (0, 1, 2, 3)):
            raise ValueError('purchase_limit: 0, 1, 2, 3 или unlimited')
        excluded, unknown_excluded = self.resolve(excluded_products)
        if unknown_excluded:
            raise UnknownExcludedProducts(unknown_excluded)
        available, unknown_available = self.resolve(available_products)
        if unknown_available:
            warnings.warn('Неопознанные продукты; уточните: ' + ', '.join(unknown_available), UserWarning, stacklevel=2)
        available -= excluded
        results = []
        for rid, (time, all_ids, required) in self.groups.items():
            if all_ids & excluded:
                continue
            present = required & available
            missing = required - available
            count = len(missing)
            if purchase_limit != 'unlimited' and count > purchase_limit:
                continue
            ratio = Fraction(len(present), len(required))
            row = dict(recipe_id=rid, available_ingredients=sorted(present),
                       missing_required_ingredients=sorted(missing), missing_count=count,
                       match_percent=round(float(ratio * 100), 1), cooking_time=time)
            results.append(((-ratio, count, time, rid), row))
        results.sort(key=lambda item: item[0])
        return [row for _, row in results]
