import json
from qwen_module import QwenVLModule

if __name__ == "__main__":
    with open("products.json", "r", encoding="utf-8-sig") as f:
        products = json.load(f)["products"]

    allowed_names = [p["name"] for p in products]

    module = QwenVLModule("config.json")
    raw = module.analyze_to_allowed_list("photo.jpg", allowed_names)

    print("=== ответ модели ===")
    print(raw)