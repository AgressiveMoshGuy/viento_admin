from django.db import models


class Item(models.Model):
    """Таблицы нет: товары живут в Go API. Модель нужна для прав и журнала действий."""

    class Meta:
        managed = False
        default_permissions = ()
        permissions = [("view_catalog", "Смотреть каталог"), ("change_catalog", "Менять каталог")]
        verbose_name = "товар"
        verbose_name_plural = "товары"
