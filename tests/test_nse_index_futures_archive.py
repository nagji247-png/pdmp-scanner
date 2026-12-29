import csv
import datetime as dt
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock

import nse_index_futures_archive as archive


class NSEIndexFuturesArchiveTests(unittest.TestCase):
    def zip_payload(self, rows=None):
        rows = rows or [
            ["2026-11-27", "FO", "NSE", "IDF", "NIFTY", "2026-12-29", "100000", "1200", "26100"],
            ["2026-11-27", "FO", "NSE", "IDF", "BANKNIFTY", "2026-12-29", "50000", "-300", "59000"],
            ["2026-11-27", "FO", "NSE", "IDF", "NIFTY", "2027-01-28", "25000", "500", "26200"],
        ]
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["BizDt", "Sgmt", "Src", "FinInstrmTp", "TckrSymb", "XpryDt",
                         "OpnIntrst", "ChngInOpnIntrst", "ClsPric"])
        writer.writerows(rows)
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("BhavCopy.csv", output.getvalue())
        return buffer.getvalue()

    def test_parser_keeps_only_nse_index_futures_and_all_expiries(self):
        rows = archive.parse_udiff_zip(self.zip_payload(), "2026-11-27")
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["symbol"], "BANKNIFTY")
        self.assertEqual(rows[1]["expiry"], "2026-12-29")
        self.assertTrue(all(row["instrument_type"] == "IDF" for row in rows))

    def test_parser_fails_closed_for_bad_zip_missing_symbol_duplicate_and_bad_values(self):
        with self.assertRaisesRegex(ValueError, "valid ZIP"):
            archive.parse_udiff_zip(b"not a zip", "2026-11-27")
        with self.assertRaisesRegex(ValueError, "required index IDF symbols absent"):
            archive.parse_udiff_zip(self.zip_payload([
                ["2026-11-27", "FO", "NSE", "IDF", "NIFTY", "2026-12-29", "1", "1", "100"]
            ]), "2026-11-27")
        duplicate = [
            ["2026-11-27", "FO", "NSE", "IDF", "NIFTY", "2026-12-29", "1", "1", "100"],
            ["2026-11-27", "FO", "NSE", "IDF", "BANKNIFTY", "2026-12-29", "1", "1", "100"],
            ["2026-11-27", "FO", "NSE", "IDF", "NIFTY", "2026-12-29", "1", "1", "100"],
        ]
        with self.assertRaisesRegex(ValueError, "duplicate IDF"):
            archive.parse_udiff_zip(self.zip_payload(duplicate), "2026-11-27")
        invalid = [
            ["2026-11-27", "FO", "NSE", "IDF", "NIFTY", "2026-12-29", "bad", "1", "100"],
            ["2026-11-27", "FO", "NSE", "IDF", "BANKNIFTY", "2026-12-29", "1", "1", "100"],
        ]
        with self.assertRaisesRegex(ValueError, "invalid IDF"):
            archive.parse_udiff_zip(self.zip_payload(invalid), "2026-11-27")

    def test_parser_rejects_date_mismatch_and_non_index_instruments_are_ignored(self):
        rows = [
            ["2026-11-26", "FO", "NSE", "IDF", "NIFTY", "2026-12-29", "1", "1", "100"],
            ["2026-11-27", "FO", "NSE", "STF", "RELIANCE", "2026-12-29", "1", "1", "100"],
            ["2026-11-27", "FO", "NSE", "IDF", "BANKNIFTY", "2026-12-29", "1", "1", "100"],
        ]
        with self.assertRaisesRegex(ValueError, "BizDt mismatch"):
            archive.parse_udiff_zip(self.zip_payload(rows), "2026-11-27")

    def test_fetch_uses_official_udiff_url_and_single_request(self):
        session = Mock()
        response = Mock(status_code=200, content=self.zip_payload())
        session.get.return_value = response
        payload, url = archive.fetch_official_bhavcopy(dt.date(2026, 11, 27), session=session)
        self.assertEqual(payload, response.content)
        self.assertEqual(session.get.call_count, 1)
        self.assertIn("BhavCopy_NSE_FO_0_0_0_20261127_F_0000.csv.zip", url)

    def test_workflow_runs_after_option_oi_archive_and_skips_duplicate_session_requests(self):
        workflow = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "nse-index-futures-archive.yml"
        source = workflow.read_text(encoding="utf-8")
        self.assertIn('"NSE Index Option OI EOD Archive"', source)
        self.assertIn("workflow_run:", source)
        self.assertIn("steps.target.outputs.trade_date", source)
        self.assertIn("steps.freshness.outputs.capture == 'true'", source)
        self.assertIn("nse_index_futures_archive.py --date", source)
    def test_archive_idempotency_and_atomic_write(self):
        payload = self.zip_payload()
        rows = archive.parse_udiff_zip(payload, "2026-11-27")
        data = {"records": []}
        self.assertTrue(archive.append_session(data, "2026-11-27", "https://nse.test/file.zip",
                                               payload, rows, "2026-11-27T16:00:00Z"))
        self.assertFalse(archive.append_session(data, "2026-11-27", "https://nse.test/file.zip",
                                                payload, rows, "2026-11-27T16:01:00Z"))
        self.assertFalse(data["records"][0]["score_eligible"])
        with self.assertRaisesRegex(ValueError, "different NSE UDiFF snapshot"):
            archive.append_session(data, "2026-11-27", "https://nse.test/file.zip",
                                   b"different", rows)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "archive.json"
            archive.write_archive(path, data)
            self.assertEqual(json.loads(path.read_text())["records"][0]["contract_count"], 3)
            self.assertFalse(Path(str(path) + ".tmp").exists())

    def test_archive_retains_more_than_260_sessions(self):
        old_records = [
            {"date": (dt.date(2025, 1, 1) + dt.timedelta(days=i)).isoformat(),
             "sha256": f"old-{i}"}
            for i in range(260)
        ]
        data = {"records": old_records}
        payload = self.zip_payload()
        rows = archive.parse_udiff_zip(payload, "2026-11-27")
        archive.append_session(data, "2026-11-27", "https://nse.test/file.zip", payload, rows)
        self.assertEqual(len(data["records"]), 261)
        self.assertEqual(data["records"][0]["date"], old_records[0]["date"])
        self.assertEqual(data["records"][-1]["date"], "2026-11-27")

    def test_calendar_accepts_special_muhurat_session_even_when_listed_as_holiday(self):
        calendar = {
            "calendar_year": 2026,
            "holidays": [{"date": "2026-11-08", "name": "Diwali Laxmi Pujan"}],
            "special_sessions": {"2026-11-08": {"name": "Diwali Muhurat Trading"}},
        }
        self.assertTrue(archive.is_exchange_session(dt.date(2026, 11, 8), calendar))

    def test_calendar_rejects_regular_holiday_and_weekend(self):
        calendar = {
            "calendar_year": 2026,
            "holidays": [{"date": "2026-11-24", "name": "Guru Nanak Jayanti"}],
            "special_sessions": {},
        }
        self.assertFalse(archive.is_exchange_session(dt.date(2026, 11, 24), calendar))
        self.assertFalse(archive.is_exchange_session(dt.date(2026, 11, 28), calendar))

    def test_calendar_fails_closed_for_unknown_calendar_year(self):
        calendar = {"calendar_year": 2026, "holidays": [], "special_sessions": {}}
        self.assertFalse(archive.is_exchange_session(dt.date(2027, 1, 4), calendar))


if __name__ == "__main__":
    unittest.main()
