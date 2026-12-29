import re
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .forecasting import reorder_plan
from .models import Business, Membership, Product
from .recommend import cover_days
from .services import receive_stock

CSS = Path(__file__).parent / "static" / "inventory" / "smartstock.css"


class UiTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner")
        self.shop = Business.objects.create(owner=self.owner, name="Kriti Kirana")
        self.rice = Product.objects.create(business=self.shop, name="Rice")
        receive_stock(self.rice, Decimal("20"), Decimal("80"))
        self.client.force_login(self.owner)

    def staff_client(self):
        sam = User.objects.create_user("sam")
        Membership.objects.create(user=sam, business=self.shop)
        self.client.force_login(sam)

    def nav(self, response):
        return re.search(r'<nav class="nav-bar".*?</nav>', response.content.decode(), re.S).group(0)

    def test_poster_is_on_the_home_page(self):
        page = self.client.get(reverse("product_list"))
        self.assertContains(page, 'class="poster"')
        self.assertContains(page, "Smarter Inventory.")
        self.assertContains(page, "SDG 8")

    def test_background_is_beige_and_blue_is_unchanged(self):
        css = CSS.read_text()
        self.assertIn("--ss-beige:#F4ECDD", css)
        self.assertIn(".ss-bg{background:linear-gradient(180deg,#F8F2E6", css)
        self.assertIn("--ss-royal", css)  # the blue palette is still defined

    def test_navigation_has_few_groups_and_every_link_works(self):
        page = self.client.get(reverse("product_list"))
        nav = self.nav(page)
        self.assertEqual(nav.count('class="more"'), 3)  # Stock, Purchasing, Insights
        links = set(re.findall(r'href="([^"]+)"', nav))
        self.assertGreaterEqual(len(links), 14)
        for link in links:
            self.assertEqual(self.client.get(link, follow=True).status_code, 200, link)
        self.staff_client()
        staff_nav = self.nav(self.client.get(reverse("product_list")))
        self.assertEqual(staff_nav.count('class="more"'), 1)
        self.assertNotIn("Purchasing", staff_nav)
        for link in set(re.findall(r'href="([^"]+)"', staff_nav)):
            self.assertEqual(self.client.get(link, follow=True).status_code, 200, link)

    def test_home_page_has_no_clutter_buttons(self):
        html = self.client.get(reverse("product_list")).content.decode()
        main = html.split("<main", 1)[1].split("</main>", 1)[0]
        self.assertEqual(main.count("<button"), 0)  # the floating back-to-top arrow is outside <main>
        for gone in ("Compare product", "data-step", "Grid view", "Customer service"):
            self.assertNotIn(gone, html)
        self.assertIn(f"?product={self.rice.pk}", html)  # one Sell link per product
        self.assertNotIn("Import CSV", html)

    def test_sell_link_preselects_the_product(self):
        page = self.client.get(reverse("sale_new"), {"product": self.rice.pk})
        self.assertContains(page, f'<option value="{self.rice.pk}" selected>')
        other = User.objects.create_user("other")
        Business.objects.create(owner=other, name="Other")
        self.client.force_login(other)
        self.assertNotContains(self.client.get(reverse("sale_new"), {"product": self.rice.pk}),
                               f'<option value="{self.rice.pk}"')
        self.assertEqual(self.client.get(reverse("sale_new"), {"product": "x"}).status_code, 200)

    def test_dashboard_period_changes_without_a_button(self):
        page = self.client.get(reverse("dashboard")).content.decode()
        self.assertIn('onchange="this.form.submit()"', page)

    def test_food_guide_explains_the_approach_for_everyone(self):
        for who in ("owner", "staff"):
            if who == "staff":
                self.staff_client()
            page = self.client.get(reverse("food_management"))
            self.assertEqual(page.status_code, 200)
            for text in ("first in, first out", "Daily monitoring", "Spoilage tracking", "shelf life"):
                self.assertContains(page, text, msg_prefix=who)
        self.assertContains(self.client.get(reverse("product_list")), "How we manage food stock")


class PerishableFoodTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("owner")
        self.shop = Business.objects.create(owner=self.user, name="Shop")
        self.today = timezone.localdate()

    def test_shelf_life_sets_the_use_by_date(self):
        spinach = Product.objects.create(business=self.shop, name="Spinach", shelf_life_days=3)
        batch = receive_stock(spinach, Decimal("10"), Decimal("20"))
        self.assertEqual(batch.expiry_date, self.today + timedelta(days=3))
        real = self.today + timedelta(days=2)
        self.assertEqual(receive_stock(spinach, Decimal("5"), Decimal("20"), expiry_date=real).expiry_date, real)

    def test_food_without_expiry_stays_undated_and_sells_oldest_first(self):
        rice = Product.objects.create(business=self.shop, name="Rice")
        first = receive_stock(rice, Decimal("10"), Decimal("80"))
        second = receive_stock(rice, Decimal("10"), Decimal("82"))
        self.assertIsNone(first.expiry_date)
        from .sales_service import create_sale
        create_sale(self.shop, self.user, [(rice, Decimal("4"), Decimal("100"))])
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual((first.quantity, second.quantity), (6, 10))  # the older batch went first

    def test_orders_for_short_life_food_cover_fewer_days(self):
        spinach = Product(shelf_life_days=3)
        rice = Product()
        self.assertEqual((cover_days(spinach), cover_days(rice), cover_days(Product(shelf_life_days=30))), (3, 14, 14))
        short = reorder_plan([10] * 28, 3, 0, cover_days=3)["order"]
        long = reorder_plan([10] * 28, 3, 0)["order"]
        self.assertEqual((short, long), (60, 170))

    def test_shelf_life_field_is_on_the_product_form(self):
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("product_add")), "Shelf life in days")
        self.client.post(reverse("product_add"), {"name": "Tomato", "unit": "kg", "reorder_level": "5",
                                                  "shelf_life_days": "4"})
        self.assertEqual(Product.objects.get(name="Tomato").shelf_life_days, 4)