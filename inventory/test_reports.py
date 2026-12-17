from decimal import Decimal

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from .data_io import ImportErrors, import_products
from .models import Business, Membership, Product, Supplier
from .purchasing import create_order
from .services import receive_stock


class ReportAndImportTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner")
        self.shop = Business.objects.create(owner=self.owner, name="Shop")
        self.rice = Product.objects.create(business=self.shop, name="Rice", sku="R1")
        receive_stock(self.rice, Decimal("10"), Decimal("5"))
        self.client.force_login(self.owner)

    def test_every_report_opens_and_exports(self):
        Supplier.objects.create(business=self.shop, name="=cmd")
        for kind in ["valuation", "movement", "suppliers"]:
            url = reverse("report", args=[kind])
            self.assertEqual(self.client.get(url).status_code, 200)
            self.assertTrue(self.client.get(url, {"export": "pdf"}).content.startswith(b"%PDF"))
            self.assertEqual(self.client.get(url, {"export": "csv"}).status_code, 200)
        csv_text = self.client.get(
            reverse("report", args=["suppliers"]), {"export": "csv"}).content.decode()
        self.assertIn("'=cmd", csv_text)
        self.assertContains(self.client.get(reverse("reports")), "50.00")

    def test_import_adds_and_updates(self):
        data = b"name,sku,category,unit,reorder_level\nrice,,Grain,,30\nSalt,S1,Spice,pkt,5\n"
        self.assertEqual(import_products(self.shop, data), (1, 1))
        self.rice.refresh_from_db()
        self.assertEqual((self.rice.sku, self.rice.category), ("R1", "Grain"))

    def test_one_bad_line_saves_nothing(self):
        data = b"name,sku,unit,reorder_level\nSalt,S1,pkt,5\nOil,R1,l,2\nTea,,box,abc\n"
        with self.assertRaises(ImportErrors) as caught:
            import_products(self.shop, data)
        self.assertEqual(len(caught.exception.errors), 2)
        self.assertEqual(Product.objects.count(), 1)

    def test_bad_file_shows_a_message(self):
        upload = SimpleUploadedFile("x.csv", b"\xff\xfe\x00")
        response = self.client.post(reverse("import_products"), {"file": upload})
        self.assertContains(response, "not a UTF-8 CSV")

    def test_order_pdf_and_permissions(self):
        supplier = Supplier.objects.create(business=self.shop, name="Traders")
        order = create_order(self.shop, supplier, [(self.rice, Decimal("5"), Decimal("4"))])
        url = reverse("order_pdf", args=[order.pk])
        self.assertTrue(self.client.get(url).content.startswith(b"%PDF"))
        sam = User.objects.create_user("sam")
        Membership.objects.create(user=sam, business=self.shop)
        self.client.force_login(sam)
        for path in [url, reverse("reports"), reverse("import_products")]:
            self.assertEqual(self.client.get(path).status_code, 403, path)