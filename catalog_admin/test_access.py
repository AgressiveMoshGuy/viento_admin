from unittest.mock import patch

from django.contrib.admin.models import ADDITION, CHANGE, LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.test import TestCase

from .api import GoAPIError
from .login import MAX_FAILURES
from .test_edit_item import EDIT
from .test_item_form import NEW, FakeApiTestCase

LIST = "/catalog/"
CARD = "/catalog/items/card/?sku=SKU-2"
ADD = "/catalog/items/add/"
QUALITY = "/catalog/quality/"
CHANGED = {**NEW, "sku": "SKU-2", "name": "Другое", "price": "20", "filters": '{"diameter": 125}'}


class PermissionTests(FakeApiTestCase):
    def login(self, *codenames):
        user = get_user_model().objects.create_user("staff", is_staff=True)
        user.user_permissions.set(Permission.objects.filter(codename__in=codenames))
        self.client.force_login(user)

    def statuses(self, *paths):
        return [self.client.get(path).status_code for path in paths]

    def test_without_rights_catalog_is_closed(self):
        self.login()
        self.assertEqual(self.statuses(LIST, CARD, QUALITY, ADD, EDIT), [403] * 5)
        self.assertEqual(self.statuses("/catalog/help/"), [200])

    def test_viewer_sees_catalog_without_edit_links(self):
        self.login("view_catalog")
        self.assertEqual(self.statuses(LIST, CARD, QUALITY), [200] * 3)
        for path in (LIST, CARD):
            response = self.client.get(path)
            self.assertNotContains(response, "/items/edit/")
            self.assertNotContains(response, "/items/add/")

    def test_viewer_cannot_change_by_direct_request(self):
        self.login("view_catalog")
        self.assertContains(self.client.post(EDIT, CHANGED), "Нет прав", status_code=403)
        self.assertEqual(self.client.post(ADD, NEW).status_code, 403)
        self.assertEqual((self.fake.edits, self.fake.calls["add"], LogEntry.objects.count()), ([], 0, 0))

    def test_editor_can_change(self):
        self.login("change_catalog")
        self.assertContains(self.client.get(LIST), "/items/edit/")
        self.assertEqual(self.client.post(EDIT, CHANGED).status_code, 302)
        self.assertEqual(len(self.fake.edits), 1)


class LogTests(FakeApiTestCase):
    def test_change_and_creation_are_logged_with_author(self):
        self.client.post(EDIT, CHANGED)
        self.client.post(ADD, {**NEW, "sku": "NEW-1"})
        added, changed = LogEntry.objects.order_by("-pk")
        self.assertEqual((changed.user.username, changed.action_flag, changed.object_id), ("tester", CHANGE, "SKU-2"))
        self.assertIn("Название", changed.get_change_message())
        self.assertNotIn("Описание", changed.get_change_message())
        self.assertEqual((added.action_flag, added.object_id, added.object_repr), (ADDITION, "NEW-1", "Новый"))
        self.assertContains(self.client.get("/admin/logentry/"), "SKU-2")

    def test_failed_save_is_not_logged(self):
        with patch.object(self.fake, "edit_item", side_effect=GoAPIError("x", status=500)):
            self.client.post(EDIT, CHANGED)
        self.assertEqual(LogEntry.objects.count(), 0)


class LoginTests(TestCase):
    def setUp(self):
        cache.clear()
        get_user_model().objects.create_superuser("boss", password="right-pass-1")

    def login(self, password, username="boss"):
        return self.client.post("/login/", {"username": username, "password": password})

    def test_login_closes_after_repeated_failures(self):
        for _ in range(MAX_FAILURES):
            self.assertNotContains(self.login("wrong"), "Слишком много")
        self.assertContains(self.login("right-pass-1"), "Слишком много неверных попыток")
        cache.clear()
        self.assertEqual(self.login("right-pass-1").status_code, 302)

    def test_success_resets_counter(self):
        for _ in range(MAX_FAILURES - 1):
            self.login("wrong")
        self.assertEqual(self.login("right-pass-1").status_code, 302)
        self.client.logout()
        self.login("wrong")
        self.assertEqual(self.login("right-pass-1").status_code, 302)

    def test_weak_password_is_rejected(self):
        for password in ("1", "12345678901", "password"):
            with self.subTest(password=password), self.assertRaises(ValidationError):
                validate_password(password)
