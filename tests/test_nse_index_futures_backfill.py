import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import nse_index_futures_backfill as backfill


class NseIndexFuturesBackfillTests(unittest.TestCase):
    def write_json(self, path, value):
        path.write_text(json.dumps(value), encoding="utf-8")

    def test_only_missing_spot_sessions_are_downloaded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spot = root / "spot.json"
            archive = root / "futures.json"
            self.write_json(spot, {"records": [
                {"date": "2026-12-01"},
                {"date": "2026-12-02"},
                {"date": "2026-12-03"},
            ]})
            self.write_json(archive, {"version": 1, "records": [
                {"date": "2026-12-01", "sha256": "old", "contracts": []}
            ]})
            payload = b"test-payload"
            rows = [{
                "symbol": "NIFTY", "expiry": "2026-12-31",
                "open_interest": 100, "change_in_oi": 5, "close": 25000.0,
            }]
            with patch("sys.argv", [
                "nse_index_futures_backfill.py", "--sessions", "3",
                "--spot-archive", str(spot), "--archive", str(archive),
                "--delay", "0",
            ]), patch.object(backfill, "fetch_official_bhavcopy",
                             return_value=(payload, "https://nse.example/file")) as fetch, \
                 patch.object(backfill, "parse_udiff_zip", return_value=rows), \
                 patch("sys.stdout"):
                backfill.main()

            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(
                [call.args[0] for call in fetch.call_args_list],
                ["2026-12-02", "2026-12-03"],
            )
            saved = json.loads(archive.read_text(encoding="utf-8"))
            self.assertEqual(
                [row["date"] for row in saved["records"]],
                ["2026-12-01", "2026-12-02", "2026-12-03"],
            )
            self.assertTrue(all(row["research_only"] for row in saved["records"][1:]))
            self.assertTrue(all(row["score_eligible"] is False for row in saved["records"][1:]))

    def test_no_download_when_all_requested_sessions_are_archived(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spot = root / "spot.json"
            archive = root / "futures.json"
            dates = ["2026-12-01", "2026-12-02"]
            self.write_json(spot, {"records": [{"date": day} for day in dates]})
            self.write_json(archive, {
                "version": 1,
                "records": [{"date": day, "sha256": day, "contracts": []} for day in dates],
            })
            with patch("sys.argv", [
                "nse_index_futures_backfill.py", "--sessions", "2",
                "--spot-archive", str(spot), "--archive", str(archive),
            ]), patch.object(backfill, "fetch_official_bhavcopy") as fetch, \
                 patch("sys.stdout"):
                backfill.main()
            fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
