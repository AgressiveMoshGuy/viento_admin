import re
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from .test_items_list import FakeClient

SECTIONS = ("find", "card", "add", "edit", "errors", "limits")


class HelpPageTests(TestCase):
    def test_requires_login(self):
        response = self.client.get("/catalog/help/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login/", response["Location"])

    def test_staff_sees_help_page(self):
        user = get_user_model().objects.create_superuser(username="tester")
        self.client.force_login(user)
        response = self.client.get("/catalog/help/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Как работать с каталогом")
        for section in SECTIONS:
            with self.subTest(section=section):
                self.assertContains(response, f'id="{section}"')

    def test_nav_has_help_link_on_other_pages(self):
        user = get_user_model().objects.create_superuser(username="tester")
        self.client.force_login(user)
        # форма добавления не обращается к Go API, поэтому подходит для проверки меню
        response = self.client.get("/catalog/items/add/")
        self.assertContains(response, 'href="/catalog/help/"')


class MenuTests(TestCase):
    def test_every_menu_item_opens(self):
        self.client.force_login(get_user_model().objects.create_superuser(username="tester"))
        html = self.client.get("/catalog/help/").content.decode()
        menu = html[html.index('class="catalog-nav"') : html.index("</nav>", html.index('class="catalog-nav"'))]
        links = re.findall(r'href="([^"]+)"', menu)
        self.assertEqual(links, ["/catalog/", "/catalog/items/add/", "/catalog/quality/", "/catalog/help/"])
        with patch("catalog_admin.views._client", return_value=FakeClient()):
            for link in links:
                with self.subTest(link=link):
                    self.assertEqual(self.client.get(link).status_code, 200)
