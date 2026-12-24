import json
import re
from decimal import Decimal
from typing import Any

from django import forms

from .errors import describe_json_error
from .quality import CHECKS


class JSONTextareaField(forms.CharField):
    def to_python(self, value):
        raw = super().to_python(value)
        if raw in ("", None):
            return {}
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise forms.ValidationError(
                f'Свойства записаны неверно. {describe_json_error(exc)} Пример: {{"diameter": 100}}'
            ) from exc
        if not isinstance(parsed, dict):
            raise forms.ValidationError(
                'Свойства должны быть объектом в фигурных скобках, например {"diameter": 100}.'
            )
        return parsed


class ItemSearchForm(forms.Form):
    q = forms.CharField(
        label="Поиск",
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "Название, штрихкод или артикул", "autocomplete": "off"}),
    )
    category_id = forms.IntegerField(label="Категория ID", required=False, min_value=1)
    issue = forms.ChoiceField(
        label="Проблема",
        required=False,
        choices=[("", "")] + [(check.key, check.label) for check in CHECKS],
    )
    filter_key = forms.CharField(label="Ключ фильтра", required=False)
    filter_value = forms.CharField(label="Значение фильтра", required=False)
    filter_min = forms.FloatField(label="Минимум фильтра", required=False)
    filter_max = forms.FloatField(label="Максимум фильтра", required=False)
    filters_json = forms.CharField(label="Выбранные фильтры", required=False)
    sort = forms.ChoiceField(
        label="Сортировка",
        required=False,
        choices=[
            ("name_asc", "Название ↑"),
            ("name_desc", "Название ↓"),
            ("price_asc", "Цена ↑"),
            ("price_desc", "Цена ↓"),
        ],
        initial="name_asc",
    )
    page = forms.IntegerField(label="Страница", min_value=1, initial=1)
    limit = forms.IntegerField(label="Лимит", min_value=1, max_value=100, initial=100)


COLORS = (
    ("white", "Белый"),
    ("black", "Чёрный"),
    ("silver", "Серебристый"),
    ("gold", "Золотой"),
    ("red", "Красный"),
    ("grey", "Серый"),
    ("ivory", "Слоновая кость"),
    ("chrome", "Хром"),
    ("brown", "Коричневый"),
    ("cream", "Кремовый"),
)
STATUSES = (("published", "Опубликован"), ("draft", "Черновик"), ("archived", "Снят с публикации"))
MAX_INT = 2147483647  # столько вмещает целое поле в API


def _plain(value: Any) -> Any:
    """Значение для сравнения: без пробелов по краям и без разницы между «нет» и «пусто»."""
    if isinstance(value, str):
        value = value.replace("\r\n", "\n").strip()
    return None if value == "" else value


class PriceField(forms.DecimalField):
    """Цена в рублях: «57,84», «57.84» и «2 858»."""

    def to_python(self, value):
        if isinstance(value, str):
            value = re.sub(r"\s", "", value).replace(",", ".")
        return super().to_python(value)


class ItemForm(forms.Form):
    """Одна форма для создания и правки. При правке item это текущая карточка товара."""

    name = forms.CharField(label="Название", max_length=255)
    sku = forms.CharField(label="Артикул (SKU)", max_length=128, required=False)
    category_id = forms.TypedChoiceField(label="Категория", coerce=int)
    price = PriceField(
        label="Цена, ₽",
        min_value=Decimal("0.01"),
        max_value=Decimal(MAX_INT) / 100,
        decimal_places=2,
        widget=forms.TextInput(attrs={"inputmode": "decimal", "placeholder": "57,84"}),
    )
    status = forms.ChoiceField(label="Статус", choices=STATUSES, initial="published")
    description = forms.CharField(label="Описание", required=False, widget=forms.Textarea)
    filters = JSONTextareaField(
        label="Свойства",
        required=False,
        widget=forms.Textarea(attrs={"rows": 6, "placeholder": '{"diameter": 100, "airflow": 130}'}),
        help_text='Характеристики в фигурных скобках, например {"diameter": 100}. Если свойств нет, оставьте пустым.',
    )
    color = forms.ChoiceField(label="Цвет", required=False, choices=(("", "Не указан"), *COLORS))
    weight = forms.FloatField(label="Вес", required=False, min_value=0)
    height = forms.IntegerField(label="Высота", required=False, min_value=0, max_value=MAX_INT)
    width = forms.IntegerField(label="Ширина", required=False, min_value=0, max_value=MAX_INT)
    length = forms.IntegerField(label="Длина", required=False, min_value=0, max_value=MAX_INT)
    slug = forms.RegexField(
        label="Адрес страницы",
        regex=r"^[a-z0-9]+(-[a-z0-9]+)*$",
        max_length=128,
        required=False,
        help_text="Строчные латинские буквы, цифры и дефисы, например viento-100s.",
        error_messages={"invalid": "Только строчные латинские буквы, цифры и дефисы между ними."},
    )
    seo_title = forms.CharField(label="Заголовок для поисковиков", max_length=255, required=False)
    seo_description = forms.CharField(
        label="Описание для поисковиков", max_length=5000, required=False, widget=forms.Textarea(attrs={"rows": 4})
    )

    # Пустое значение API понимает как «не менять» (или не принимает), поэтому стереть можно только эти поля.
    CLEARABLE = ("filters", "slug", "seo_title", "seo_description")

    def __init__(self, data=None, *, categories: list[tuple[int, str]], used_skus=(), item: dict[str, Any] | None = None, initial=None):
        self.item = item
        self.used_skus = used_skus
        super().__init__(data, initial=item_initial(item) if item else initial)
        category_id = self.initial.get("category_id")
        if category_id and category_id not in dict(categories):
            categories = [(category_id, f"Категория №{category_id}"), *categories]
        self.fields["category_id"].choices = [("", "Выберите категорию"), *categories]
        if item and not item.get("price"):
            self.fields["price"].required = False

    def clean_sku(self) -> str:
        # API пока принимает два товара с одним артикулом, а править такие товары потом нельзя.
        sku = self.cleaned_data["sku"]
        if sku in self.used_skus and not (self.item and self.item.get("sku") == sku):
            raise forms.ValidationError("Товар с таким артикулом (SKU) уже есть.")
        return sku

    def clean_price(self) -> int | None:
        price = self.cleaned_data["price"]
        return None if price is None else int(price * 100)

    def clean(self):
        for name in self.fields:
            if (
                self.item
                and name not in self.CLEARABLE
                and name in self.cleaned_data
                and _plain(self.cleaned_data[name]) is None
                and _plain(self.item.get(name))
            ):
                self.add_error(name, "Стереть это поле пока нельзя: сервер каталога этого не умеет. Впишите новое значение.")
        return self.cleaned_data

    def payload(self) -> dict[str, Any]:
        """Что отправить в API: при создании заполненные поля, при правке только изменённые."""
        item = self.item or {}
        result = {}
        for name, value in self.cleaned_data.items():
            before = item.get(name)
            if name == "filters":
                before = before or {}
                if value != before:
                    result[name] = value
            elif _plain(value) != _plain(before) and (value not in ("", None) or name in self.CLEARABLE):
                result[name] = value
        return result


def item_initial(item: dict[str, Any]) -> dict[str, Any]:
    """Значения карточки в том виде, в котором их показывает форма."""
    initial = {name: item[name] for name in ItemForm.base_fields if item.get(name) not in (None, "")}
    initial.pop("price", None)
    if item.get("price"):
        initial["price"] = f"{item['price'] // 100},{item['price'] % 100:02d}"
    initial["filters"] = json.dumps(item["filters"], ensure_ascii=False, indent=2) if item.get("filters") else ""
    return initial
