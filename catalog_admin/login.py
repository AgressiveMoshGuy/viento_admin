from django.contrib.admin.forms import AdminAuthenticationForm
from django.core.cache import cache
from django.core.exceptions import ValidationError

MAX_FAILURES = 5
LOCK_SECONDS = 300


class LoginForm(AdminAuthenticationForm):
    """После MAX_FAILURES неверных паролей подряд закрывает вход под этим именем на LOCK_SECONDS."""

    def clean(self):
        key = f"catalog_admin:login:{(self.data.get('username') or '').strip().lower().encode().hex()[:200]}"
        if cache.get(key, 0) >= MAX_FAILURES:
            raise ValidationError("Слишком много неверных попыток. Подождите 5 минут и попробуйте снова.", code="locked")
        try:
            cleaned = super().clean()
        except ValidationError:
            cache.add(key, 0, LOCK_SECONDS)
            cache.incr(key)
            raise
        if self.user_cache:
            cache.delete(key)
        return cleaned
