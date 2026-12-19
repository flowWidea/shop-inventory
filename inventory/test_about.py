from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Business, Membership


class AboutTests(TestCase):
    def test_about_page_for_visitors_owners_and_staff(self):
        self.assertContains(self.client.get(reverse("about")), "Sustainable Development Goal 8")
        owner = User.objects.create_user("owner")
        shop = Business.objects.create(owner=owner, name="Shop")
        staff = User.objects.create_user("sam")
        Membership.objects.create(user=staff, business=shop)
        for user in (owner, staff):
            self.client.force_login(user)
            self.assertEqual(self.client.get(reverse("about")).status_code, 200)