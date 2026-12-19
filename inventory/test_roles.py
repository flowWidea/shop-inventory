from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import AuditEntry, Business, Membership, Product, Supplier
from .services import receive_stock


class RoleTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner")
        self.shop = Business.objects.create(owner=self.owner, name="Shop")
        self.rice = Product.objects.create(business=self.shop, name="Rice")
        receive_stock(self.rice, Decimal("10"), Decimal("5"))
        self.staff = self.member("sam", "STAFF")
        self.manager = self.member("mia", "MANAGER")

    def member(self, name, role):
        user = User.objects.create_user(name)
        Membership.objects.create(user=user, business=self.shop, role=role)
        return user

    def status(self, user, name):
        self.client.force_login(user)
        return self.client.get(reverse(name)).status_code

    def test_permissions_per_role(self):
        for name in ["product_list", "sale_new", "receive_stock"]:
            self.assertEqual(self.status(self.staff, name), 200, name)
        for name in ["dashboard", "product_add", "supplier_add", "write_off",
                     "order_create", "suggestions", "team", "audit_log"]:
            self.assertEqual(self.status(self.staff, name), 403, name)
        self.assertEqual(self.status(self.manager, "dashboard"), 200)
        self.assertEqual(self.status(self.manager, "team"), 403)
        self.assertEqual(self.status(self.owner, "team"), 200)

    def test_staff_cannot_post_to_a_blocked_page(self):
        self.client.force_login(self.staff)
        self.client.post(reverse("supplier_add"), {"name": "X"})
        self.assertFalse(Supplier.objects.exists())

    def test_staff_sale_is_logged_under_their_name(self):
        self.client.force_login(self.staff)

        self.client.post(reverse("sale_new"), {
            "form-TOTAL_FORMS": "1",
            "form-INITIAL_FORMS": "0",
            "form-0-product": self.rice.pk,
            "form-0-quantity": "2",
            "form-0-unit_price": "9",
            "payment_method": "CASH",
        })

        entry = AuditEntry.objects.get(action__contains="Sold")
        self.assertEqual((entry.user, entry.business), (self.staff, self.shop))
        self.assertIn("Sold 2", entry.action)

    def test_owner_adds_and_disables_a_member(self):
        self.client.force_login(self.owner)
        self.client.post(reverse("team"), {
            "username": "new", "role": "STAFF",
            "password1": "Lakeside-shop-482", "password2": "Lakeside-shop-482"})
        member = Membership.objects.get(user__username="new")
        self.client.post(reverse("team"), {"member": member.pk})
        member.user.refresh_from_db()
        self.assertFalse(member.user.is_active)
        self.assertEqual(AuditEntry.objects.count(), 2)

    def test_owner_cannot_change_another_shops_member(self):
        other = User.objects.create_user("other")
        Business.objects.create(owner=other, name="Other")
        member = self.staff.membership
        self.client.force_login(other)
        response = self.client.post(reverse("team"), {"member": member.pk})
        self.assertEqual(response.status_code, 404)