from django.test import SimpleTestCase

from .forms import AddItemForm, EditItemForm


class PriceTests(SimpleTestCase):
    def test_zero_price_is_rejected(self):
        for form in (AddItemForm({"name": "A", "category_id": 1, "price": 0}), EditItemForm({"price": 0})):
            with self.subTest(form=type(form).__name__):
                self.assertIn("price", form.errors)
