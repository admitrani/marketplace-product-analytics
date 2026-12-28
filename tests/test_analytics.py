from datetime import date
import unittest
import tempfile
from pathlib import Path

from demo import VIEWS, connect, export_csv


class AnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.con = connect()

    def tearDown(self):
        self.con.close()

    def test_marketplace_health_reconciles_to_paid_bookings(self):
        expected = self.con.execute(
            "SELECT COUNT(*), SUM(total_amount), SUM(fee_amount) FROM bookings WHERE status='paid'"
        ).fetchone()
        actual = self.con.execute(
            "SELECT SUM(paid_bookings), SUM(gmv), SUM(platform_revenue) FROM marketplace_health"
        ).fetchone()
        self.assertEqual(actual, expected)
        self.assertEqual(actual[0], 104)
        self.assertAlmostEqual(float(actual[1]), 9320)
        self.assertGreater(self.con.execute("SELECT COUNT(*) FROM bookings").fetchone()[0], actual[0])

    def test_take_rate_is_weighted_by_gmv(self):
        self.con.execute("INSERT INTO bookings VALUES (999, 1, 101, NULL, TIMESTAMP '2024-01-02', 'day_care', 'paid', 300, 90)")
        gmv, revenue, take_rate = self.con.execute(
            "SELECT gmv, platform_revenue, take_rate FROM marketplace_health WHERE month=DATE '2024-01-01' AND service_type='day_care'"
        ).fetchone()
        self.assertAlmostEqual(take_rate, float(revenue)/float(gmv))
        self.assertNotAlmostEqual(take_rate, 0.12)

    def test_funnel_counts_and_grain(self):
        rows = self.con.execute("SELECT stage_order,observations FROM booking_funnel ORDER BY 1").fetchall()
        self.assertEqual([r[0] for r in rows], list(range(1,11)))
        self.assertEqual(rows[5][1], self.con.execute("SELECT COUNT(*) FROM conversations").fetchone()[0])
        self.assertEqual(rows[7][1], self.con.execute("SELECT COUNT(DISTINCT conversation_id) FROM messages WHERE expresses_booking_intent").fetchone()[0])
        self.assertEqual(rows[-1][1], 104)

    def test_owner_retention_grain_and_snapshot(self):
        actual = self.con.execute("SELECT COUNT(*),SUM(paid_bookings),SUM(observed_lifetime_revenue) FROM owner_retention").fetchone()
        expected = self.con.execute("SELECT COUNT(DISTINCT owner_id),COUNT(*),SUM(fee_amount) FROM paid_bookings").fetchone()
        self.assertEqual(actual, expected)
        bad = self.con.execute("SELECT COUNT(*) FROM owner_retention WHERE days_to_second_booking < 0 OR (days_to_second_booking IS NULL) <> (paid_bookings=1) OR days_since_last_booking != date_diff('day',last_booking_date, DATE '2024-07-01')").fetchone()[0]
        self.assertEqual(bad, 0)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM owner_retention WHERE inactive_90d <> (days_since_last_booking>90)").fetchone()[0], 0)

    def test_cohort_month_zero_and_unobservable_periods(self):
        rows = self.con.execute("SELECT cohort_month,month_offset,cohort_size,active_buyers,retention_rate FROM owner_cohorts ORDER BY 1,2").fetchall()
        self.assertEqual(len(rows), 21)
        for m, offset, size, active, rate in rows:
            self.assertLessEqual(active, size)
            self.assertAlmostEqual(rate, active/size)
            self.assertLessEqual(m.month + offset, 6)
            if offset == 0:
                self.assertEqual(active, size)

    def test_forecast_horizon(self):
        actual = self.con.execute("SELECT month,bookings,gmv FROM monthly_forecast WHERE data_type='projection' ORDER BY month").fetchall()
        self.assertEqual([x[0] for x in actual], [date(2024,m,1) for m in range(7,13)])
        self.assertTrue(all(x[1] >= 0 and x[2] >= 0 for x in actual))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM monthly_forecast WHERE data_type='observed'").fetchone()[0], 6)
        monthly_gmv = [float(x[0]) for x in self.con.execute(
            "SELECT SUM(total_amount) FROM paid_bookings GROUP BY date_trunc('month',created_at) ORDER BY date_trunc('month',created_at)"
        ).fetchall()][-3:]
        mean_gmv = sum(monthly_gmv) / 3
        mean_growth = sum(b / a for a,b in zip(monthly_gmv, monthly_gmv[1:])) / 2
        for n, row in enumerate(actual, 1):
            self.assertAlmostEqual(row[2], round(mean_gmv * mean_growth ** n, 2), places=2)

    def test_csv_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            export_csv(self.con, Path(tmp))
            self.assertEqual({x.stem for x in Path(tmp).glob("*.csv")}, set(VIEWS))
            self.assertTrue(all(x.stat().st_size > 25 for x in Path(tmp).glob("*.csv")))


if __name__ == "__main__":
    unittest.main()
