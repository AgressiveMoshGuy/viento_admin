"""Сверяет запросы админки с api_contract.json: это выдержка из openapi.yaml каталога (make contract)."""

import json
from pathlib import Path
from typing import Any, NamedTuple
from unittest.mock import Mock, patch

from django.test import SimpleTestCase, override_settings

from . import api
from .api import GoCatalogApiClient
from .forms import ItemForm
from .test_item_form import make_form

CONTRACT = Path(__file__).with_name("api_contract.json")
FULL = {
    "name": "Новый",
    "sku": "NEW-1",
    "category_id": 2,
    "price": "57,84",
    "status": "draft",
    "description": "Текст",
    "filters": '{"diameter": 125}',
    "color": "white",
    "weight": "1.5",
    "height": "1",
    "width": "2",
    "length": "3",
    "slug": "novyj",
    "seo_title": "Заголовок",
    "seo_description": "Описание",
}
OLD = {"name": "Старый", "sku": "OLD-1", "category_id": 1, "price": 100, "status": "published", "filters": {"diameter": 100}}


class Call(NamedTuple):
    method: str
    path: str
    query: set[str]
    body: dict[str, Any]


def payload(item=None):
    form = make_form(FULL, item)
    assert form.is_valid(), form.errors
    return form.payload()


# Аргументы для каждого метода клиента. Новый метод без строки здесь роняет test_every_client_method_is_checked.
METHODS = {
    "search_items": lambda: ("fan",),
    "list_items": lambda: (),
    "get_catalog_tree": lambda: (),
    "get_filter_descriptions": lambda: (),
    "get_item_details": lambda: ("{sku}",),
    "add_item": lambda: (payload(),),
    "edit_item": lambda: ("{sku}", payload(OLD)),
    "delete_item": lambda: ("{sku}",),
}


def client_calls() -> list[Call]:
    """Все запросы, которые умеет слать клиент, вместе со входом и обновлением ключа."""
    tokens = {"accessToken": "a", "refreshToken": "r"}
    with (
        override_settings(GO_API_BASE_URL="http://go", GO_API_USERNAME="u", GO_API_PASSWORD="p"),
        patch.dict(api._tokens, clear=True),
        patch("catalog_admin.api.quote", side_effect=lambda value, safe: value),
        patch("catalog_admin.api.requests.request") as request,
    ):
        request.return_value = Mock(status_code=200, text="{}", json=lambda: tokens)
        client = GoCatalogApiClient()
        client._new_token()
        client._new_token()
        for name, args in METHODS.items():
            getattr(client, name)(*args())
        return [
            Call(
                call.kwargs["method"],
                call.kwargs["url"].removeprefix("http://go"),
                set(call.kwargs.get("params") or ()),
                call.kwargs.get("json") or {},
            )
            for call in request.call_args_list
        ]


def mismatches(call: Call, contract: dict[str, Any]) -> list[str]:
    name = f"{call.method} {call.path}"
    if name not in contract:
        return [f"{name}: такой ручки нет"]
    entry = contract[name]
    fields = entry.get("fields", {})
    return [
        *(f"{name}: неизвестный параметр {key}" for key in sorted(call.query - set(entry["query"]))),
        *(f"{name}: неизвестное поле {key}" for key in sorted(set(call.body) - set(fields))),
        *(f"{name}: нет обязательного поля {key}" for key in sorted(set(entry.get("required", ())) - set(call.body))),
    ]


class ApiContractTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.contract = json.loads(CONTRACT.read_text(encoding="utf-8"))

    def test_every_client_method_is_checked(self):
        public = {name for name, value in vars(GoCatalogApiClient).items() if callable(value) and not name.startswith("_")}
        self.assertEqual(public, set(METHODS))

    def test_requests_match_the_contract(self):
        self.assertEqual([problem for call in client_calls() for problem in mismatches(call, self.contract)], [])

    def test_form_fills_every_field_it_has(self):
        self.assertEqual(set(payload()), set(ItemForm.base_fields))
        self.assertEqual(set(payload(OLD)), set(ItemForm.base_fields))

    def test_choices_are_known_to_the_api(self):
        for name in ("POST /admin/items", "POST /admin/items/edit/{sku}"):
            for field in ("status", "color"):
                choices = {value for value, _ in ItemForm.base_fields[field].choices if value}
                self.assertLessEqual(choices, set(self.contract[name]["fields"][field]))

    def test_wrong_requests_are_caught(self):
        self.assertTrue(mismatches(Call("PUT", "/admin/items/edit/{sku}", set(), {}), self.contract))
        self.assertTrue(mismatches(Call("POST", "/admin/items/edit/{sku}", set(), {"title": "x"}), self.contract))
        self.assertTrue(mismatches(Call("GET", "/catalog/list", {"page"}, {}), self.contract))
        self.assertTrue(mismatches(Call("POST", "/admin/items", set(), {"name": "x"}), self.contract))
