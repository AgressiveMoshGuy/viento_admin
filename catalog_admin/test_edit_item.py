import json
from unittest.mock import Mock, patch

from django.test import SimpleTestCase, override_settings

from .api import GoCatalogApiClient
from .forms import AddItemForm, EditItemForm
from .test_item_form import FakeApiTestCase
from .test_items_list import make_items

EDIT = "/catalog/items/edit/?sku=SKU-2"


@override_settings(GO_API_BASE_URL="http://go/api", GO_API_TOKEN="")
class ApiPathTests(SimpleTestCase):
    def requested_url(self, call):
        with patch("catalog_admin.api.requests.request") as request:
            request.return_value = Mock(status_code=200, text="{}", json=lambda: {})
            call(GoCatalogApiClient())
        return request.call_args.kwargs["url"]

    def test_edit_goes_to_sku(self):
        url = self.requested_url(lambda client: client.edit_item("4627117123581", {"price": 1}))
        self.assertEqual(url, "http://go/api/admin/items/edit/4627117123581")

    def test_sku_is_encoded(self):
        for sku, encoded in (("KP-10/2", "KP-10%2F2"), ("A B?#", "A%20B%3F%23"), ("ы", "%D1%8B")):
            with self.subTest(sku=sku):
                self.assertEqual(
                    self.requested_url(lambda client: client.get_item_details(sku)),
                    f"http://go/api/catalog/items/{encoded}",
                )
                self.assertEqual(
                    self.requested_url(lambda client: client.edit_item(sku, {})),
                    f"http://go/api/admin/items/edit/{encoded}",
                )


class EditItemTests(FakeApiTestCase):
    def setUp(self):
        super().setUp()
        self.fake.items[1]["filters"] = {"diameter": 100, "timer": True}

    def test_links_lead_to_edit_by_sku(self):
        for page in ("/catalog/?limit=100&page=1&sort=name_asc", "/catalog/items/card/?sku=SKU-2"):
            with self.subTest(page=page):
                self.assertContains(self.client.get(page), EDIT)

    def test_saves_name_price_and_category_by_sku(self):
        response = self.client.post(EDIT, {"name": "Новое", "price": 500, "category_id": 7, "filters": json.dumps({"diameter": 100, "timer": True})})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.fake.edits, [("SKU-2", {"name": "Новое", "price": 500, "category_id": 7})])

    def test_added_spec_keeps_the_others(self):
        self.assertContains(self.client.get(EDIT), "&quot;timer&quot;: true")
        filters = {"diameter": 100, "timer": True, "airflow": 130}
        self.client.post(EDIT, {"filters": json.dumps(filters)})
        self.assertEqual(self.fake.edits, [("SKU-2", {"filters": filters})])

    def test_specs_are_prefilled_beyond_three_thousand_items(self):
        self.fake.items = make_items(3020)
        self.assertContains(self.client.get("/catalog/items/edit/?sku=SKU-3020"), "&quot;diameter&quot;: 125")

    def test_all_specs_can_be_removed(self):
        self.client.post(EDIT, {"filters": ""})
        self.assertEqual(self.fake.edits, [("SKU-2", {"filters": {}})])

    def test_nothing_changed_is_not_sent(self):
        response = self.client.post(EDIT, {"filters": json.dumps({"diameter": 100, "timer": True})})
        self.assertContains(response, "Нужно изменить хотя бы одно поле.")
        self.assertEqual(self.fake.edits, [])

    def test_repeated_sku_cannot_be_edited(self):
        self.fake.items[0]["sku"] = self.fake.items[2]["sku"] = "0"
        for method in (self.client.get, self.client.post):
            response = method("/catalog/items/edit/?sku=0", {"price": 5} if method == self.client.post else None)
            self.assertContains(response, "стоит у нескольких товаров (2)")
            self.assertNotContains(response, "catalog-entity-form")
        self.assertEqual(self.fake.edits, [])

    def test_no_form_when_item_is_not_loaded(self):
        response = self.client.get("/catalog/items/edit/?sku=nope")
        self.assertContains(response, "Товара с артикулом «nope» нет в каталоге.")
        self.assertNotContains(response, "catalog-entity-form")

    def test_without_sku_returns_to_list(self):
        self.assertRedirects(self.client.get("/catalog/items/edit/"), "/catalog/")


class PriceTests(SimpleTestCase):
    def test_zero_price_is_rejected(self):
        for form in (AddItemForm({"name": "A", "category_id": 1, "price": 0}), EditItemForm({"price": 0})):
            with self.subTest(form=type(form).__name__):
                self.assertIn("price", form.errors)
