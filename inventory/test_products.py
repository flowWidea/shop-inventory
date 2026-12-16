from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Business, Product
from .services import receive_stock


class ProductFormTests(TestCase):
    def setUp(self):
        user = User.objects.create_user("ram")
        self.shop = Business.objects.create(owner=user, name="Ram Kirana")
        other = Business.objects.create(
            owner=User.objects.create_user("sita"), name="Sita Pharmacy"
        )
        self.other_product = Product.objects.create(business=other, name="Syrup")
        self.client.force_login(user)

    def post(self, url, **changes):
        data = {"name": "Rice", "unit": "kg", "reorder_level": "20"}
        data.update(changes)
        return self.client.post(url, data)

    def test_add_product_to_own_shop(self):
        response = self.post(reverse("product_add"))
        self.assertRedirects(response, reverse("product_list"))
        self.assertEqual(Product.objects.get(name="Rice").business, self.shop)

    def test_duplicate_name_is_rejected_ignoring_case(self):
        self.post(reverse("product_add"))
        response = self.post(reverse("product_add"), name="rice")
        self.assertContains(response, "already have a product")
        self.assertEqual(self.shop.products.count(), 1)

    def test_edit_product(self):
        rice = Product.objects.create(business=self.shop, name="Rice")
        self.post(reverse("product_edit", args=[rice.pk]), reorder_level="35")
        rice.refresh_from_db()
        self.assertEqual(rice.reorder_level, Decimal("35"))

    def test_unit_is_locked_once_stock_exists(self):
        rice = Product.objects.create(business=self.shop, name="Rice", unit="kg")
        receive_stock(rice, Decimal("5"), Decimal("50"))
        self.post(reverse("product_edit", args=[rice.pk]), unit="pcs")
        rice.refresh_from_db()
        self.assertEqual(rice.unit, "kg")

    def test_cannot_edit_another_shops_product(self):
        url = reverse("product_edit", args=[self.other_product.pk])
        self.assertEqual(self.post(url).status_code, 404)