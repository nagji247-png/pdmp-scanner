import csv
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

import bse_sensex_futures_archive as archive


class BSESensexFuturesArchiveTests(unittest.TestCase):
    def csv_payload(self, rows=None):
        rows = rows or [
            ["2026-12-11", "FO", "BSE", "IDF", "SENSEX", "2026-12-29", "250000", "12000", "84650"],
            ["2026-12-11", "FO", "BSE", "IDF", "SENSEX", "2027-01-28", "45000", "-500", "85000"],
            ["2026-12-11", "FO", "BSE", "STF", "RELIANCE", "2026-12-29", "1000", "50", "1400"],
        ]
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["BizDt", "Sgmt", "Src", "FinInstrmTp", "TckrSymb", "XpryDt",
                         "OpnIntrst", "ChngInOpnIntrst", "ClsPric"])
        writer.writerows(rows)
        return output.getvalue().encode()

    def test_parser_keeps_only_bse_sensex_index_futures(self):
        rows = archive.parse_bse_udiff_csv(self.csv_payload(), "2026-12-11")
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["symbol"], "SENSEX")
        self.assertEqual(rows[0]["open_interest"], 250000)
        self.assertEqual(rows[0]["change_in_oi"], 12000)

    def test_parser_fails_closed_for_wrong_date_or_missing_sensex(self):
        with self.assertRaisesRegex(ValueError, "BizDt mismatch"):
            archive.parse_bse_udiff_csv(self.csv_payload([
                ["2026-12-10", "FO", "BSE", "IDF", "SENSEX", "2026-12-29", "100", "10", "80000"]
            ]), "2026-12-11")
        with self.assertRaisesRegex(ValueError, "no BSE SENSEX IDF rows"):
            archive.parse_bse_udiff_csv(self.csv_payload([
                ["2026-12-11", "FO", "BSE", "STF", "RELIANCE", "2026-12-29", "100", "10", "80000"]
            ]), "2026-12-11")

    def test_fetch_uses_official_bse_bhavcopy_and_one_request(self):
        session = Mock()
        response = Mock(status_code=200, content=self.csv_payload(), url="https://www.bseindia.com/test.csv")
        session.get.return_value = response
        payload, url = archive.fetch_bhavcopy("2026-12-11", session=session)
        self.assertEqual(payload, response.content)
        self.assertEqual(session.get.call_count, 1)
        self.assertIn("BhavCopy_BSE_FO_0_0_0_20261211_F_0000.CSV", session.get.call_args.args[0])
        self.assertEqual(url, response.url)

    def test_archive_replaces_same_session_atomically(self):
        payload = self.csv_payload()
        rows = archive.parse_bse_udiff_csv(payload, "2026-12-11")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bse_sensex_futures_archive.json"
            archive.append_record(path, "2026-12-11", "https://bse.test/file.csv", payload, rows)
            data = archive.append_record(path, "2026-12-11", "https://bse.test/file.csv", payload, rows)
            self.assertEqual(len(data["records"]), 1)
            self.assertFalse(data["records"][0]["score_eligible"])
            self.assertTrue(data["records"][0]["research_only"])


if __name__ == "__main__":
    unittest.main()
