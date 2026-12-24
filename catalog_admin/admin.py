from django.contrib import admin
from django.contrib.admin.models import LogEntry
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.urls import path

from . import views
from .login import LoginForm

_original_get_urls = admin.site.get_urls
VIEW = "catalog_admin.view_catalog"
CHANGE = "catalog_admin.change_catalog"


def _page(view, *permissions):
    """Страница для тех, у кого есть хотя бы одно из прав."""

    def checked(request, *args, **kwargs):
        if not any(request.user.has_perm(permission) for permission in permissions):
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return admin.site.admin_view(checked)


def _get_urls():
    urls = _original_get_urls()
    custom_urls = [
        # Список товаров — корневой экран каталога
        path("catalog/", _page(views.items_list, VIEW, CHANGE), name="catalog_items"),
        # Старый URL редиректим на /catalog/
        path(
            "catalog/items/",
            admin.site.admin_view(lambda request: redirect("admin:catalog_items", permanent=False)),
            name="catalog_items_legacy",
        ),
        # Артикул передаётся в ?sku=, поэтому в нём могут быть «/» и любые другие символы
        path("catalog/items/add/", _page(views.add_item, CHANGE), name="catalog_add_item"),
        path("catalog/items/edit/", _page(views.edit_item, CHANGE), name="catalog_edit_item"),
        path("catalog/items/status/", _page(views.set_status, CHANGE), name="catalog_set_status"),
        path("catalog/items/delete/", _page(views.delete_item, CHANGE), name="catalog_delete_item"),
        path("catalog/items/card/", _page(views.item_details, VIEW, CHANGE), name="catalog_item_details"),
        # Старый адрес карточки
        path("catalog/items/<str:sku>/", _page(views.item_details_legacy, VIEW, CHANGE)),
        # Шпаргалка для менеджера
        path("catalog/help/", admin.site.admin_view(views.help_page), name="catalog_help"),
        path("catalog/quality/", _page(views.quality_dashboard, VIEW, CHANGE), name="catalog_quality"),
    ]
    return custom_urls + urls


admin.site.get_urls = _get_urls
admin.site.site_header = "Каталог Viento"
admin.site.site_title = "Каталог Viento"
admin.site.site_url = None  # сайт магазина живёт на другом домене
admin.site.index_title = "Управление каталогом"
admin.site.index_template = "admin/catalog_admin/custom_index.html"
admin.site.login_form = LoginForm


@admin.register(LogEntry)
class LogEntryAdmin(admin.ModelAdmin):
    list_display = ("action_time", "user", "action_flag", "object_id", "object_repr", "get_change_message")
    list_filter = ("action_flag", "user")
    search_fields = ("object_id", "object_repr")
    date_hierarchy = "action_time"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
