"""Русские подписи значений, которые API отдаёт латиницей. Временно: до списка фильтров с подписями (BACK-034)."""

from __future__ import annotations

from typing import Any

COLORS = {
    "white": "Белый",
    "black": "Чёрный",
    "silver": "Серебристый",
    "gold": "Золотой",
    "red": "Красный",
    "grey": "Серый",
    "ivory": "Слоновая кость",
    "chrome": "Хром",
    "brown": "Коричневый",
    "cream": "Кремовый",
}
STATUSES = {"published": "Опубликован", "draft": "Черновик", "archived": "Снят с публикации"}

_VALUES = {
    **COLORS,
    "gray": "Серый",
    "plastic": "Пластик",
    "pvc": "ПВХ",
    "metal": "Металл",
    "steel": "Сталь",
    "stainless_steel": "Нержавеющая сталь",
    "aluminum": "Алюминий",
    "glass": "Стекло",
    "zinc": "Цинк",
    "left": "Левое",
    "right": "Правое",
    "push": "Нажимной",
    "chain": "С цепочкой",
    "true": "Да",
    "false": "Нет",
}


def value_label(value: Any) -> Any:
    """True и «True» это «Да», «white» это «Белый». Незнакомое значение остаётся как есть."""
    if isinstance(value, (bool, str)):
        return _VALUES.get(str(value).strip().lower(), value)
    return value
