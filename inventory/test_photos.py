import os
import shutil
import tempfile
from io import BytesIO
from pathlib import Path

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .models import Business, Membership, Product

MEDIA = tempfile.mkdtemp()


def picture(fmt="PNG", size=(1200, 900), name="shot.png"):
    out = BytesIO()
    Image.new("RGBA" if fmt == "PNG" else "RGB", size, (200, 30, 30, 128)[:4 if fmt == "PNG" else 3]).save(out, fmt)
    return SimpleUploadedFile(name, out.getvalue(), content_type=f"image/{fmt.lower()}")


@override_settings(MEDIA_ROOT=MEDIA)
class PhotoTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.user = User.objects.create_user("owner")
        self.shop = Business.objects.create(owner=self.user, name="Shop")
        self.client.force_login(self.user)

    def save(self, **extra):
        data = {"name": "Foundation", "unit": "pcs", "reorder_level": "5"}
        data.update(extra)
        return self.client.post(reverse("product_add"), data)

    def test_photo_is_resized_and_shown(self):
        self.save(image=picture())
        product = Product.objects.get()
        with Image.open(product.image.path) as stored:
            self.assertEqual((stored.format, max(stored.size)), ("JPEG", 600))
        self.assertContains(self.client.get(reverse("product_list")), product.image.url)

    def test_bad_files_are_rejected(self):
        noise = BytesIO()
        Image.frombytes("RGB", (1500, 1500), os.urandom(1500 * 1500 * 3)).save(noise, "PNG")
        for upload, text in [
            (SimpleUploadedFile("a.png", b"not an image", content_type="image/png"), "valid image"),
            (picture("GIF", (10, 10), "a.gif"), "JPEG, PNG or WebP"),
            (SimpleUploadedFile("big.png", noise.getvalue(), content_type="image/png"), "smaller than 5 MB"),
        ]:
            self.assertContains(self.save(image=upload), text)
        self.assertEqual(Product.objects.count(), 0)

    def test_replacing_and_clearing_delete_old_files(self):
        self.save(image=picture())
        product = Product.objects.get()
        first = Path(product.image.path)
        url = reverse("product_edit", args=[product.pk])
        base = {"name": "Foundation", "unit": "pcs", "reorder_level": "5"}
        self.client.post(url, dict(base, image=picture(name="b.png")))
        product.refresh_from_db()
        self.assertFalse(first.exists())
        second = Path(product.image.path)
        self.assertTrue(second.exists())
        self.client.post(url, dict(base, **{"image-clear": "on"}))
        product.refresh_from_db()
        self.assertFalse(product.image)
        self.assertFalse(second.exists())

    def test_product_without_photo_and_staff_cannot_upload(self):
        self.save()
        self.assertContains(self.client.get(reverse("product_list")), "bi-box-seam")
        sam = User.objects.create_user("sam")
        Membership.objects.create(user=sam, business=self.shop)
        self.client.force_login(sam)
        self.assertEqual(self.client.post(reverse("product_add"), {"name": "X"}).status_code, 403)