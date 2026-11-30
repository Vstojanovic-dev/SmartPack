from models import Item, Luggage


def analyze_luggage(luggage: Luggage, items: list[Item]) -> dict:
    weights_by_category: dict[str, int] = {}
    total_items_quantity = 0
    items_weight_g = 0
    heaviest_item = None

    for item in items:
        weight_g = item.weight_g
        total_items_quantity += item.quantity
        items_weight_g += weight_g
        weights_by_category[item.category] = weights_by_category.get(item.category, 0) + weight_g
        if heaviest_item is None or weight_g > heaviest_item["weight_g"]:
            heaviest_item = {"name": item.name, "quantity": item.quantity, "weight_g": weight_g}

    category_weights = [
        {"category": category, "weight_g": weight_g}
        for category, weight_g in weights_by_category.items()
    ]
    total_weight_g = luggage.empty_weight_g + items_weight_g
    margin_g = luggage.max_weight_g - total_weight_g
    return {
        "total_items_quantity": total_items_quantity,
        "items_weight_g": items_weight_g,
        "empty_luggage_weight_g": luggage.empty_weight_g,
        "total_weight_g": total_weight_g,
        "max_weight_g": luggage.max_weight_g,
        "remaining_weight_g": max(margin_g, 0),
        "overweight_g": max(-margin_g, 0),
        "utilization_percent": total_weight_g * 100 / luggage.max_weight_g,
        "is_overweight": margin_g < 0,
        "category_weights": category_weights,
        "heaviest_item": heaviest_item,
        "heaviest_category": max(category_weights, key=lambda row: row["weight_g"], default=None),
    }
