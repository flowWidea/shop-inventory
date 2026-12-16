from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse

from .models import Business, Product


class ProductListTests(TestCase):
    def setUp(self):
        self.ram = User.objects.create_user("ram", password="test-pass-123")
        self.sita = User.objects.create_user("sita", password="test-pass-123")
        self.ram_shop = Business.objects.create(owner=self.ram, name="Ram Kirana")
        sita_shop = Business.objects.create(owner=self.sita, name="Sita Pharmacy")
        Product.objects.create(business=self.ram_shop, name="Rice")
        Product.objects.create(business=sita_shop, name="Paracetamol")

    def test_login_is_required(self):
        response = self.client.get(reverse("product_list"))
        self.assertRedirects(response, "/login/?next=/")

    def test_owner_sees_only_own_products(self):
        self.client.force_login(self.ram)
        response = self.client.get(reverse("product_list"))
        self.assertContains(response, "Rice")
        self.assertNotContains(response, "Paracetamol")

    def test_user_without_shop_gets_message(self):
        self.client.force_login(User.objects.create_user("hari"))
        response = self.client.get(reverse("product_list"))
        self.assertContains(response, "No shop is linked")

    def test_duplicate_product_name_is_rejected(self):
        with self.assertRaises(IntegrityError):
            Product.objects.create(business=self.ram_shop, name="Rice")

    def test_negative_reorder_level_is_invalid(self):
        product = Product(business=self.ram_shop, name="Oil", reorder_level=-1)
        with self.assertRaises(ValidationError):
            product.full_clean()
