"""Catalog regressions using SQLite and the complete booking service chain."""

import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from qixing.access import Authorizer
from qixing.booking import BookingService
from qixing.catalog import CatalogQuery
from qixing.domain import BookingState, BusinessError, Stay, day_bounds
from qixing.operations import FrontDeskService, HotelService
from qixing.reporting import ReportingService
from qixing.seed import seed
from qixing.storage import Database
from qixing.web import Application, Fields

DAY = date(2026, 12, 5)
BASE, _ = day_bounds(DAY.isoformat(), DAY.isoformat())


class CatalogBoundariesTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Database(Path(directory.name) / "catalog.db", lambda: BASE)
        self.db.initialize()
        seed(self.db, DAY)
        self.catalog = CatalogQuery(self.db)
        auth = Authorizer(self.db)
        self.guest, self.staff, self.admin = (auth.actor(i) for i in (1, 3, 4))
        self.stay = Stay(1, DAY, DAY + timedelta(days=2), 1, "测试顾客")

    def test_default_date_window_fits_the_calendar(self):
        last = date.max - timedelta(days=1)
        self.assertEqual(self.catalog.suggested_dates(last), (last, date.max))
        self.assertEqual(self.catalog.suggested_dates(date.max), (last, date.max))

    def test_quote_checks_current_sale_status(self):
        self.assertEqual(len(self.catalog.detail(self.stay)[1]), 2)
        second = self.stay.nights[1]
        service = HotelService(self.db)
        service.save_inventory(self.staff, 1, second, 3, 20_000, True)
        with self.assertRaisesRegex(BusinessError, "停售"):
            self.catalog.detail(self.stay)
        service.save_inventory(self.staff, 1, second, 0, 20_000, False)
        with self.assertRaisesRegex(BusinessError, "余量不足"):
            self.catalog.detail(self.stay)
        service.close(self.admin, 1, True, "测试停业")
        with self.assertRaisesRegex(BusinessError, "暂停"):
            self.catalog.detail(self.stay)

    def test_search_to_check_out_keeps_quote_allocation_and_audit_consistent(self):
        app = Application(self.db)
        _, results = app.search(
            Fields({"start": DAY.isoformat(), "end": self.stay.departure.isoformat()})
        )
        amount = next(row["total"] for row in results if row["id"] == self.stay.room_type)
        booking = BookingService(self.db)
        desk = FrontDeskService(self.db)
        reporting = ReportingService(self.db)
        ident = booking.submit(self.guest, "integration-order", self.stay).booking_id
        booking.confirm(self.staff, ident)
        room = desk.candidates(self.staff, ident)[0]
        desk.check_in(self.staff, ident, room["id"])
        desk.check_out(self.staff, ident)
        row, _, nights, assignments = reporting.detail(self.guest, ident)
        self.assertEqual((row["state"], row["total"]), (BookingState.COMPLETED, amount))
        self.assertEqual(sum(night["price"] for night in nights), amount)
        self.assertEqual(assignments[0]["number"], room["number"])
        self.assertIsNotNone(assignments[0]["ended"])
        events = reporting.audit(self.admin)
        self.assertEqual(
            {event["action"] for event in events},
            {"提交预订", "确认预订", "办理入住", "办理退房"},
        )
        checkout = next(event for event in events if event["action"] == "办理退房")
        self.assertEqual(
            json.loads(checkout["after_json"])["order"]["state"], BookingState.COMPLETED
        )
