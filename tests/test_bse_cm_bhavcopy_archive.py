import csv
import io
import unittest
from unittest.mock import Mock

from bse_cm_bhavcopy_archive import parse_bse_cm_csv, fetch_official_bse_cm_bhavcopy


HEADERS = [
    "Sgmt", "Src", "FinInstrmTp", "FinInstrmId", "TckrSymb", "SctySrs",
    "ISIN", "TradDt", "BizDt", "OpnPric", "HghPric", "LwPric",
    "ClsPric", "PrvsClsgPric", "TtlTradgVol",
]


def payload(rows):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=HEADERS)
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def row(code="500001", symbol="ABC", isin="INE000A01001", close="105"):
    return {
        "Sgmt": "CM", "Src": "BSE", "FinInstrmTp": "STK",
        "FinInstrmId": code, "TckrSymb": symbol, "SctySrs": "A",
        "ISIN": isin, "TradDt": "2026-11-06", "BizDt": "2026-11-06",
        "OpnPric": "100", "HghPric": "110", "LwPric": "99",
        "ClsPric": close, "PrvsClsgPric": "100", "TtlTradgVol": "1000",
    }


class BseCashArchiveTests(unittest.TestCase):
    def test_current_day_is_not_requested_before_eod_publication(self):
        import bse_cm_bhavcopy_archive as cm
        morning = cm.dt.datetime(2026, 11, 17, 7, 30, tzinfo=cm.IST)
        evening = cm.dt.datetime(2026, 11, 17, 20, 0, tzinfo=cm.IST)
        self.assertEqual(cm.latest_completed_session_date(morning), cm.dt.date(2026, 11, 16))
        self.assertEqual(cm.latest_completed_session_date(evening), cm.dt.date(2026, 11, 17))

    def test_parses_bse_scrip_code_isin_and_cash_prices(self):
        rows = [row(str(500000 + i), f"SYM{i}", f"IN{i:09d}0") for i in range(500)]
        parsed = parse_bse_cm_csv(payload(rows), "2026-11-06")
        self.assertEqual(len(parsed), 500)
        self.assertEqual(parsed[0]["instrument_id"], "500000")
        self.assertEqual(parsed[0]["isin"], "IN0000000000")
        self.assertEqual(parsed[0]["close"], 105.0)
        self.assertEqual(parsed[0]["previous_close"], 100.0)

    def test_zero_previous_close_is_preserved_as_unavailable_not_fatal(self):
        rows = [row(str(500000 + i), f"SYM{i}", f"IN{i:09d}0") for i in range(500)]
        rows[0]["PrvsClsgPric"] = "0.00"
        parsed = parse_bse_cm_csv(payload(rows), "2026-11-06")
        self.assertIsNone(parsed[0]["previous_close"])

    def test_rejects_wrong_trade_date(self):
        bad = row()
        bad["TradDt"] = "2026-11-05"
        with self.assertRaisesRegex(ValueError, "trade date mismatch"):
            parse_bse_cm_csv(payload([bad] * 500), "2026-11-06")

    def test_rejects_duplicate_scrip_code(self):
        with self.assertRaisesRegex(ValueError, "duplicate BSE scrip code"):
            parse_bse_cm_csv(payload([row(), row()] + [row(str(500002 + i)) for i in range(498)]), "2026-11-06")

    def test_rejects_invalid_ohlc(self):
        bad = row()
        bad["LwPric"] = "111"
        with self.assertRaisesRegex(ValueError, "inconsistent BSE OHLC"):
            parse_bse_cm_csv(payload([bad] + [row(str(500002 + i)) for i in range(499)]), "2026-11-06")

    def test_rejects_wrong_schema(self):
        with self.assertRaisesRegex(ValueError, "missing columns"):
            parse_bse_cm_csv(b"Sgmt,Src\nCM,BSE\n", "2026-11-06")

    def test_download_makes_exactly_one_official_request(self):
        session = Mock()
        response = Mock(status_code=200, content=b"csv")
        session.get.return_value = response
        body, url = fetch_official_bse_cm_bhavcopy("2026-11-06", session=session)
        self.assertEqual(body, b"csv")
        self.assertEqual(
            url,
            "https://www.bseindia.com/download/BhavCopy/Equity/BhavCopy_BSE_CM_0_0_0_20261106_F_0000.CSV",
        )
        self.assertEqual(session.get.call_count, 1)

    def test_http_error_does_not_retry(self):
        session = Mock()
        session.get.return_value = Mock(status_code=404, content=b"")
        with self.assertRaisesRegex(RuntimeError, "HTTP 404"):
            fetch_official_bse_cm_bhavcopy("2026-11-06", session=session)
        self.assertEqual(session.get.call_count, 1)



    def test_bse_archive_keeps_all_sessions_beyond_260(self):
        from datetime import date, timedelta
        from bse_cm_bhavcopy_archive import append_session
        start = date(2020, 1, 1)
        archive = {"records": [
            {"date": (start + timedelta(days=i)).isoformat(), "sha256": f"legacy-{i}"}
            for i in range(260)
        ]}
        rows = parse_bse_cm_csv(payload([
            row(str(500000 + i), f"SYM{i}", f"IN{i:09d}0") for i in range(500)
        ]), "2026-11-06")
        self.assertTrue(append_session(
            archive, "2026-11-06", "https://bse.test/bhavcopy.csv",
            b"new bse bytes", rows, "2026-11-06T14:30:00Z"
        ))
        self.assertEqual(len(archive["records"]), 261)
        self.assertEqual(archive["records"][0]["date"], "2020-01-01")

if __name__ == "__main__":
    unittest.main()
