from unittest.mock import patch

import requests
from django.test import SimpleTestCase, override_settings

from . import api
from .api import GoAPIError, GoCatalogApiClient


def answer(status, body=None):
    response = requests.Response()
    response.status_code = status
    response._content = requests.compat.json.dumps(body or {}).encode()
    return response


def pair(name):
    return answer(200, {"accessToken": name, "refreshToken": f"{name}-refresh"})


@override_settings(GO_API_BASE_URL="http://go/api", GO_API_TOKEN="ready", GO_API_USERNAME="admin", GO_API_PASSWORD="пароль")
class TokenTests(SimpleTestCase):
    def setUp(self):
        api._tokens.clear()
        self.addCleanup(api._tokens.clear)

    def edit(self, *answers):
        """Правит товар и возвращает список запросов: путь и токен."""
        with patch("catalog_admin.api.requests.request", side_effect=answers) as request:
            try:
                GoCatalogApiClient().edit_item("A", {"price": 1})
            finally:
                self.sent = [
                    (call.kwargs["url"].removeprefix("http://go/api"), call.kwargs.get("headers", {}).get("Authorization"))
                    for call in request.call_args_list
                ]

    def test_logs_in_once_and_reuses_token(self):
        self.edit(pair("one"), answer(200))
        self.assertEqual(self.sent, [("/auth/token", None), ("/admin/items/edit/A", "Bearer one")])
        self.edit(answer(200))
        self.assertEqual(self.sent, [("/admin/items/edit/A", "Bearer one")])

    def test_expired_token_is_refreshed_and_request_repeated(self):
        api._tokens.update(access="old", refresh="r")
        self.edit(answer(401), pair("new"), answer(200))
        self.assertEqual([path for path, _ in self.sent], ["/admin/items/edit/A", "/auth/refresh", "/admin/items/edit/A"])
        self.assertEqual(self.sent[-1][1], "Bearer new")

    def test_expired_refresh_token_leads_to_new_login(self):
        api._tokens.update(access="old", refresh="r")
        self.edit(answer(401), answer(401), pair("new"), answer(200))
        self.assertEqual(self.sent[2:], [("/auth/token", None), ("/admin/items/edit/A", "Bearer new")])

    def test_wrong_password_is_reported_without_secrets(self):
        with self.assertRaises(GoAPIError) as caught:
            self.edit(answer(401))
        self.assertEqual(caught.exception.failure.status, 401)
        self.assertNotIn("пароль", str(caught.exception))

    def test_second_401_is_not_repeated_forever(self):
        with self.assertRaises(GoAPIError):
            self.edit(pair("one"), answer(401), pair("two"), answer(401))
        self.assertEqual(len(self.sent), 4)

    def test_api_down(self):
        with self.assertRaises(GoAPIError) as caught:
            self.edit(requests.ConnectionError("refused"))
        self.assertEqual(caught.exception.failure.kind, "connection")

    @override_settings(GO_API_USERNAME="", GO_API_PASSWORD="")
    def test_ready_token_is_used_without_login(self):
        self.edit(answer(200))
        self.assertEqual(self.sent, [("/admin/items/edit/A", "Bearer ready")])

    def test_public_requests_do_not_need_token(self):
        with patch("catalog_admin.api.requests.request", side_effect=[answer(200)]) as request:
            GoCatalogApiClient().get_catalog_tree()
        self.assertNotIn("headers", request.call_args.kwargs)
