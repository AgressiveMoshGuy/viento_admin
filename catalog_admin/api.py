from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, urlparse, urlunparse

import requests
from django.conf import settings

from .errors import KIND_CONNECTION, KIND_HTTP, KIND_TIMEOUT, ApiFailure, explain


class GoAPIError(Exception):
    """Ошибка обращения к Go API.

    str(exc) остаётся техническим текстом для логов. Менеджеру показывают explain().
    """

    def __init__(self, message: str, *, kind: str = KIND_HTTP, status: int | None = None, detail: str = ""):
        super().__init__(message)
        self.failure = ApiFailure(kind=kind, status=status, detail=detail)

    def explain(self, action: str, not_found: str | None = None) -> str:
        return explain(action, self.failure, not_found)


def _connection_error(exc: requests.RequestException) -> GoAPIError:
    kind = KIND_TIMEOUT if isinstance(exc, requests.Timeout) else KIND_CONNECTION
    return GoAPIError(f"Ошибка соединения с Go API: {exc}", kind=kind, detail=str(exc))


_tokens: dict[str, str] = {}  # живут в памяти процесса


@dataclass
class GoCatalogApiClient:
    timeout_seconds: int = 10

    @property
    def base_url(self) -> str:
        return settings.GO_API_BASE_URL

    def _fallback_base_url(self) -> str | None:
        """
        "api" host is resolvable only inside docker-compose network.
        For local runserver we fallback to localhost automatically.
        """
        parsed = urlparse(self.base_url)
        if parsed.hostname != "api":
            return None
        fallback = parsed._replace(netloc="localhost:8080")
        return urlunparse(fallback).rstrip("/")

    def _send(self, method: str, path: str, **kwargs: Any) -> requests.Response:
        kwargs["timeout"] = self.timeout_seconds
        try:
            return requests.request(method=method, url=f"{self.base_url}{path}", **kwargs)
        except requests.RequestException as exc:
            fallback_base_url = self._fallback_base_url()
            if not fallback_base_url:
                raise _connection_error(exc) from exc
            try:
                return requests.request(method=method, url=f"{fallback_base_url}{path}", **kwargs)
            except requests.RequestException:
                raise _connection_error(exc) from exc

    def _new_token(self) -> str:
        """Обновляет токен, а если не вышло, входит заново. Токены и пароль в лог не попадают."""
        response = None
        if _tokens.get("refresh"):
            response = self._send("POST", "/auth/refresh", json={"refreshToken": _tokens["refresh"]})
        if response is None or response.status_code != 200:
            credentials = (settings.GO_API_USERNAME.encode(), settings.GO_API_PASSWORD.encode())
            response = self._send("POST", "/auth/token", auth=credentials)
        if response.status_code != 200:
            _tokens.clear()
            raise GoAPIError(f"Go API не выдал токен: {response.status_code}", status=response.status_code)
        pair = response.json()
        _tokens.update(access=pair["accessToken"], refresh=pair["refreshToken"])
        return pair["accessToken"]

    def _send_as_admin(self, method: str, path: str, **kwargs: Any) -> requests.Response:
        can_login = bool(settings.GO_API_USERNAME and settings.GO_API_PASSWORD)
        token = (_tokens.get("access") or self._new_token()) if can_login else settings.GO_API_TOKEN
        response = self._send(method, path, headers={"Authorization": f"Bearer {token}"}, **kwargs)
        if response.status_code == 401 and can_login:
            headers = {"Authorization": f"Bearer {self._new_token()}"}
            response = self._send(method, path, headers=headers, **kwargs)
        return response

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        send = self._send_as_admin if path.startswith("/admin/") else self._send
        response = send(method, path, **kwargs)
        if response.status_code >= 400:
            body = ""
            try:
                data = response.json()
                if isinstance(data, dict):
                    body = data.get("error") or data.get("message") or str(data)
                else:
                    body = str(data)
            except ValueError:
                body = response.text
            raise GoAPIError(
                f"Go API вернул {response.status_code}: {body}",
                status=response.status_code,
                detail=str(body),
            )

        if response.status_code == 204:
            return None
        if not response.text:
            return None
        return response.json()

    def search_items(self, query: str, limit: int = 20, offset: int = 0) -> dict[str, Any]:
        params = {"q": query, "limit": limit, "offset": offset}
        return self._request("GET", "/catalog/search", params=params)

    def list_items(self, limit: int = 20, offset: int = 0) -> dict[str, Any]:
        params = {"limit": limit, "offset": offset}
        return self._request("GET", "/catalog/list", params=params)

    def get_catalog_tree(self) -> dict[str, Any]:
        return self._request("GET", "/catalog/tree")

    def get_filter_descriptions(self) -> dict[str, Any]:
        return self._request("GET", "/catalog/filter-descriptions")

    def get_item_details(self, sku: str) -> dict[str, Any]:
        return self._request("GET", f"/catalog/items/{quote(sku, safe='')}")

    def add_item(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/admin/items", json=payload)

    def edit_item(self, sku: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", f"/admin/items/edit/{quote(sku, safe='')}", json=payload)

    def delete_item(self, sku: str) -> None:
        self._request("POST", f"/admin/items/delete/{quote(sku, safe='')}")
