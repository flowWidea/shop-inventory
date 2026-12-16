from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Business


class SignUpTests(TestCase):
    def data(self, **changes):
        values = {
            "username": "gita",
            "shop_name": "Gita Hardware",
            "phone": "9800000000",
            "password1": "Lakeside-shop-482",
            "password2": "Lakeside-shop-482",
        }
        values.update(changes)
        return values

    def test_signup_creates_user_and_shop_and_logs_in(self):
        response = self.client.post(reverse("signup"), self.data(), follow=True)
        self.assertContains(response, "Gita Hardware")
        user = User.objects.get(username="gita")
        self.assertEqual(user.business.name, "Gita Hardware")
        self.assertFalse(user.is_staff)
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_bad_phone_creates_nothing(self):
        self.client.post(reverse("signup"), self.data(phone="123"))
        self.assertEqual(User.objects.count(), 0)
        self.assertEqual(Business.objects.count(), 0)

    def test_password_mismatch_creates_nothing(self):
        self.client.post(reverse("signup"), self.data(password2="different-999"))
        self.assertEqual(User.objects.count(), 0)

    def test_login_page_links_to_signup(self):
        response = self.client.get(reverse("login"))
        self.assertContains(response, reverse("signup"))