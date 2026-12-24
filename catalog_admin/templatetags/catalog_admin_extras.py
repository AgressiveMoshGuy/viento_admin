import json

from django import template


register = template.Library()


@register.filter
def pretty_json(value):
    try:
        return json.dumps(value, ensure_ascii=False, indent=2)
    except TypeError:
        return value


@register.filter
def get_item(mapping, key):
    if isinstance(mapping, dict):
        return mapping.get(key, "")
    return ""


@register.filter
def rubles(kopecks):
    """5784 -> «57,84 ₽», 285800 -> «2 858 ₽»."""
    if not isinstance(kopecks, int) or not kopecks:
        return "—"
    whole, rest = divmod(kopecks, 100)
    text = f"{whole:,}".replace(",", "\u00a0")
    return f"{text},{rest:02d}\u00a0₽" if rest else f"{text}\u00a0₽"
