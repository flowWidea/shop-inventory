from django.test import TestCase

from config.celery import app

from .models import Notification, Product
from .tasks import check_all_alerts, check_shop_alerts
from .test_sales import make_shop


class AlertTaskTests(TestCase):
    def setUp(self):
        app.conf.task_always_eager = True  # run tasks here, no Redis needed
        self.addCleanup(setattr, app.conf, "task_always_eager", False)
        self.user, self.rice = make_shop()
        Product.objects.filter(pk=self.rice.pk).update(reorder_level=5)

    def test_shop_task_creates_notice_once(self):
        check_shop_alerts.delay(self.rice.business_id)
        check_shop_alerts.delay(self.rice.business_id)
        self.assertEqual(Notification.objects.filter(kind="low_stock").count(), 1)

    def test_all_shops_task_queues_every_shop(self):
        make_shop("sita")
        self.assertEqual(check_all_alerts.delay().get(), 2)

    def test_deleted_shop_is_ignored(self):
        self.assertEqual(check_shop_alerts.delay(999999).get(), "shop no longer exists")

    def test_beat_schedule_points_at_real_tasks(self):
        for entry in app.conf.beat_schedule.values():
            self.assertIn(entry["task"], app.tasks)