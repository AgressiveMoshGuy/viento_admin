import json
from unittest.mock import Mock, patch

from django.test import SimpleTestCase, override_settings

from .api import GoAPIError, GoCatalogApiClient
from .test_item_form import FakeApiTestCase, make_form
from .templatetags.catalog_admin_extras import rubles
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
        self.fake.items[1].update(filters={"diameter": 100, "timer": True}, description="Осевой\nтихий", weight=0.5, color="white", status="published")
        self.fake.get_catalog_tree = lambda: {
            "categories": [{"id": 1, "name": "Вентиляторы", "children": [{"id": 7, "name": "Осевые"}]}]
        }

    def save(self, **changes):
        """Отправляет форму так, как это делает браузер: все поля с текущими значениями плюс изменения."""
        form = self.client.get(EDIT).context["form"]
        data = {name: form[name].value() for name in form.fields}
        data = {name: "" if value is None else value for name, value in data.items()}
        return self.client.post(EDIT, {**data, **changes})

    def test_links_lead_to_edit_by_sku(self):
        for page in ("/catalog/?limit=100&page=1&sort=name_asc", "/catalog/items/card/?sku=SKU-2"):
            with self.subTest(page=page):
                self.assertContains(self.client.get(page), EDIT)

    def test_form_shows_current_values(self):
        response = self.client.get(EDIT)
        for text in ('value="Вентилятор 2"', 'value="20,00"', "Осевой\nтихий", "&quot;timer&quot;: true"):
            self.assertContains(response, text)
        self.assertContains(response, '<option value="1" selected>Вентиляторы</option>', html=True)
        self.assertContains(response, '<option value="7">Вентиляторы / Осевые</option>', html=True)

    def test_sends_only_changed_fields(self):
        response = self.save(name="Новое", price="57,84", category_id=7)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.fake.edits, [("SKU-2", {"name": "Новое", "price": 5784, "category_id": 7})])

    def test_nothing_changed_is_not_sent(self):
        self.assertRedirects(self.save(), "/catalog/")
        self.assertEqual(self.fake.edits, [])

    def test_added_spec_keeps_the_others(self):
        filters = {"diameter": 100, "timer": True, "airflow": 130}
        self.save(filters=json.dumps(filters))
        self.assertEqual(self.fake.edits, [("SKU-2", {"filters": filters})])

    def test_specs_are_prefilled_beyond_three_thousand_items(self):
        self.fake.items = make_items(3020)
        self.assertContains(self.client.get("/catalog/items/edit/?sku=SKU-3020"), "&quot;diameter&quot;: 125")

    def test_specs_and_seo_can_be_cleared(self):
        self.fake.items[1].update(slug="viento", seo_title="Заголовок")
        self.save(filters="", slug="", seo_title="")
        self.assertEqual(self.fake.edits, [("SKU-2", {"filters": {}, "slug": "", "seo_title": ""})])

    def test_clearing_what_api_cannot_clear_is_explained(self):
        for name in ("sku", "description", "color", "weight"):
            with self.subTest(name=name):
                self.assertContains(self.save(**{name: ""}), "Стереть это поле пока нельзя")
        self.assertEqual(self.fake.edits, [])

    def test_item_without_price_can_be_saved(self):
        self.fake.items[1].update(price=0, weight=0)
        self.save(name="Новое", price="", weight="")
        self.assertEqual(self.fake.edits, [("SKU-2", {"name": "Новое"})])

    def test_category_missing_from_tree_is_kept(self):
        self.fake.items[1]["category_id"] = 99
        self.save(name="Новое")
        self.assertEqual(self.fake.edits, [("SKU-2", {"name": "Новое"})])

    def test_api_error_is_shown_at_the_field_and_input_is_kept(self):
        cases = (
            (409, "slug already exists", "slug"),
            (409, "item already exists", "sku"),
            (422, "category 5 not found", "category_id"),
            (400, "Key: 'UpdateItemRequest.SeoTitle' Error:Field validation for 'SeoTitle' failed on the 'max' tag", "seo_title"),
        )
        for status, detail, field in cases:
            with self.subTest(field=field):
                with patch.object(self.fake, "edit_item", side_effect=GoAPIError(detail, status=status, detail=detail)):
                    response = self.save(name="Моё название", slug="new")
                self.assertEqual(list(response.context["form"].errors), [field])
                self.assertContains(response, 'value="Моё название"')

    def test_repeated_sku_cannot_be_edited(self):
        self.fake.items[0]["sku"] = self.fake.items[2]["sku"] = "0"
        for response in (self.client.get("/catalog/items/edit/?sku=0"), self.client.post("/catalog/items/edit/?sku=0", {"price": 5})):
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
    def price(self, text):
        form = make_form({"name": "A", "category_id": 1, "status": "published", "price": text})
        return form.payload()["price"] if form.is_valid() else None

    def test_rubles_become_kopecks(self):
        for text, kopecks in (("57,84", 5784), ("57.84", 5784), ("2 858", 285800), ("0,29", 29), ("1.1", 110), ("21474836,47", 2147483647)):
            with self.subTest(text=text):
                self.assertEqual(self.price(text), kopecks)

    def test_wrong_price_is_rejected(self):
        for text in ("0", "-1", "", "1,234", "много", "21474836,48"):
            with self.subTest(text=text):
                self.assertIsNone(self.price(text))

    def test_price_is_shown_in_rubles(self):
        self.assertEqual([rubles(value) for value in (5784, 285800, 5, 0, None)], ["57,84\xa0₽", "2\xa0858\xa0₽", "0,05\xa0₽", "—", "—"])
