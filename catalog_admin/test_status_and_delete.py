from unittest.mock import patch
from urllib.parse import quote

from django.contrib.admin.models import CHANGE, DELETION, LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission

from .api import GoAPIError
from .test_item_form import FakeApiTestCase

STATUS = "/catalog/items/status/"
BACK = "q=%D0%92%D0%B5%D0%BD%D1%82&status=draft&page=2"
DELETE = f"/catalog/items/delete/?sku=SKU-2&back={quote(BACK, safe='')}"
CARD = "/catalog/items/card/?sku=SKU-2"


class StatusAndDeleteTestCase(FakeApiTestCase):
    def setUp(self):
        super().setUp()
        for item, status in zip(self.fake.items, ("published", "archived", "draft")):
            item["status"] = status

    def set_status(self, sku="SKU-1", status="archived", back=BACK):
        return self.client.post(STATUS, {"sku": sku, "status": status, "back": back})


class StatusTests(StatusAndDeleteTestCase):
    def test_archive_and_return_go_back_to_the_same_list(self):
        self.assertRedirects(self.set_status(), f"/catalog/?{BACK}", fetch_redirect_response=False)
        self.set_status("SKU-2", "published")
        self.assertEqual(self.fake.edits, [("SKU-1", {"status": "archived"}), ("SKU-2", {"status": "published"})])
        self.assertEqual(set(LogEntry.objects.values_list("object_id", "action_flag")), {("SKU-1", CHANGE), ("SKU-2", CHANGE)})

    def test_back_cannot_lead_to_another_site(self):
        for back in ("//evil.example", "https://evil.example/\r\nX: 1"):
            self.assertTrue(self.set_status(back=back).url.startswith("/catalog/?"))

    def test_only_post_and_known_status(self):
        self.assertEqual(self.client.get(STATUS).status_code, 405)
        self.assertEqual(self.set_status(status="bogus").status_code, 400)
        self.assertEqual(self.fake.edits, [])

    def test_repeated_sku_is_not_touched(self):
        self.fake.items[1]["sku"] = "SKU-1"
        self.assertContains(self.client.post(STATUS, {"sku": "SKU-1", "status": "archived"}, follow=True), "у нескольких товаров (2)")
        self.assertEqual(self.fake.edits, [])

    def test_api_error_is_explained_and_not_logged(self):
        with patch.object(self.fake, "edit_item", side_effect=GoAPIError("x", status=500)):
            self.assertEqual(self.set_status().status_code, 302)
        self.assertEqual(LogEntry.objects.count(), 0)

    def test_list_shows_status_and_matching_button(self):
        response = self.client.get("/catalog/")
        self.assertContains(response, 'catalog-status--draft">Черновик')
        self.assertContains(response, 'catalog-status--archived">Снят с публикации')
        self.assertContains(response, "Снять с публикации</button>", count=1)
        self.assertContains(response, "Вернуть в публикацию</button>", count=1)

    def test_list_filters_by_status_and_keeps_it_in_links(self):
        response = self.client.get("/catalog/?status=draft&limit=1")
        self.assertEqual([item["sku"] for item in response.context["items"]], ["SKU-3"])
        self.assertContains(response, "Статус: Черновик")
        self.assertIn("status=draft", response.context["back"])

    def test_quality_counts_drafts(self):
        response = self.client.get("/catalog/quality/")
        self.assertEqual(response.context["summary"]["drafts"], 1)
        self.assertContains(response, "status=draft")


class DeleteTests(StatusAndDeleteTestCase):
    def test_get_asks_and_deletes_nothing(self):
        response = self.client.get(DELETE)
        for text in ("Вентилятор 2", "SKU-2", "Восстановить товар будет нельзя"):
            self.assertContains(response, text)
        self.assertEqual(self.fake.deletes, [])

    def test_post_deletes_logs_and_goes_back(self):
        self.assertRedirects(self.client.post(DELETE), f"/catalog/?{BACK}", fetch_redirect_response=False)
        self.assertEqual(self.fake.deletes, ["SKU-2"])
        entry = LogEntry.objects.get()
        self.assertEqual((entry.action_flag, entry.object_id, entry.object_repr), (DELETION, "SKU-2", "Вентилятор 2"))

    def test_sku_repeated_after_page_was_opened_is_not_deleted(self):
        self.client.get(DELETE)
        self.fake.items[0]["sku"] = "SKU-2"
        self.client.post(DELETE)
        self.assertEqual((self.fake.deletes, LogEntry.objects.count()), ([], 0))

    def test_card_hides_actions_for_repeated_sku(self):
        self.assertContains(self.client.get(CARD), "/catalog/items/delete/?sku=SKU-2")
        self.fake.items[0]["sku"] = "SKU-2"
        response = self.client.get("/catalog/?refresh=1") and self.client.get(CARD)
        self.assertNotContains(response, "/catalog/items/delete/")

    def test_viewer_can_do_neither(self):
        user = get_user_model().objects.create_user("viewer", is_staff=True)
        user.user_permissions.set(Permission.objects.filter(codename="view_catalog"))
        self.client.force_login(user)
        self.assertEqual((self.client.post(DELETE).status_code, self.set_status().status_code), (403, 403))
        self.assertNotContains(self.client.get("/catalog/"), STATUS)
        self.assertNotContains(self.client.get(CARD), "/catalog/items/delete/")
        self.assertEqual((self.fake.deletes, self.fake.edits), ([], []))
