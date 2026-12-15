import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import bse_sensex_futures_backfill as backfill


class BSESensexFuturesBackfillTests(unittest.TestCase):
    def write_json(self, path, value):
        path.write_text(json.dumps(value), encoding="utf-8")

    def test_fetches_only_missing_spot_dates_and_keeps_latest_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spot = root / "spot.json"
            archive = root / "futures.json"
            self.write_json(spot, {"records": [
                {"date": "2026-12-10"}, {"date": "2026-12-11"},
                {"date": "2026-12-14"},
            ]})
            self.write_json(archive, {"records": [{
                "date": "2026-12-10", "contracts": [],
                "research_only": True, "score_eligible": False
            }]})
            def fake_fetch(day):
                return b"payload-" + day.encode(), "https://bse.test/" + day
            contracts = [{
                "symbol": "SENSEX", "expiry": "2026-12-31",
                "open_interest": 1000, "change_in_oi": 10, "close": 85000,
            }]
            with patch("sys.argv", [
                "bse_sensex_futures_backfill.py", "--sessions", "3",
                "--spot-archive", str(spot), "--archive", str(archive), "--delay", "0",
            ]), patch.object(backfill, "fetch_bhavcopy", side_effect=fake_fetch) as fetch, \
                 patch.object(backfill, "parse_bse_udiff_csv", return_value=contracts), \
                 patch("sys.stdout"):
                backfill.main()
            self.assertEqual([call.args[0] for call in fetch.call_args_list],
                             ["2026-12-11", "2026-12-14"])
            saved = json.loads(archive.read_text(encoding="utf-8"))
            self.assertEqual([row["date"] for row in saved["records"]],
                             ["2026-12-10", "2026-12-11", "2026-12-14"])
            self.assertTrue(all(row["research_only"] for row in saved["records"]))

    def test_unavailable_old_date_is_reported_but_latest_must_exist(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spot = root / "spot.json"
            archive = root / "futures.json"
            self.write_json(spot, {"records": [
                {"date": "2026-12-10"}, {"date": "2026-12-11"}
            ]})
            self.write_json(archive, {"records": []})
            def fake_fetch(day):
                if day == "2026-12-10":
                    raise FileNotFoundError("not published")
                return b"latest", "https://bse.test/latest"
            contracts = [{
                "symbol": "SENSEX", "expiry": "2026-12-31",
                "open_interest": 1000, "change_in_oi": 10, "close": 85000,
            }]
            with patch("sys.argv", [
                "bse_sensex_futures_backfill.py", "--sessions", "2",
                "--spot-archive", str(spot), "--archive", str(archive), "--delay", "0",
            ]), patch.object(backfill, "fetch_bhavcopy", side_effect=fake_fetch), \
                 patch.object(backfill, "parse_bse_udiff_csv", return_value=contracts), \
                 patch("sys.stdout"):
                backfill.main()
            saved = json.loads(archive.read_text(encoding="utf-8"))
            self.assertEqual([row["date"] for row in saved["records"]], ["2026-12-11"])


if __name__ == "__main__":
    unittest.main()
