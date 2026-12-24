from urllib.parse import quote

from .test_item_form import FakeApiTestCase


class AnySkuTests(FakeApiTestCase):
    def test_item_with_any_sku_is_listed_opened_and_edited(self):
        for sku in ("KP-10/2", "A B", "A?b=1", "A#1", "A&b", "A+1", "Решётка", "add", "edit", "card"):
            with self.subTest(sku=sku):
                self.fake.items[0]["sku"] = sku
                query = quote(sku, safe="")
                listing = self.client.get("/catalog/?limit=100&page=1&sort=name_asc&refresh=1")
                for path, end in (("items/card/?sku=", "&amp;back="), ("items/edit/?sku=", '"'), ("items/add/?copy_from=", '"')):
                    self.assertContains(listing, f'href="/catalog/{path}{query}{end}')
                self.assertEqual(self.client.get(f"/catalog/items/card/?sku={query}").context["item"]["sku"], sku)
                self.assertIn("form", self.client.get(f"/catalog/items/edit/?sku={query}").context)

    def test_old_card_address_still_works(self):
        self.assertRedirects(self.client.get("/catalog/items/SKU-1/"), "/catalog/items/card/?sku=SKU-1")

    def test_card_without_sku_returns_to_list(self):
        self.assertRedirects(self.client.get("/catalog/items/card/"), "/catalog/")
