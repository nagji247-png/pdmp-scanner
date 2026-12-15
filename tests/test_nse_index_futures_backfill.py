import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import nse_index_futures_backfill as backfill


class NSEIndexFuturesBackfillTests(unittest.TestCase):
    def _run(self, spot_dates, existing_dates=()):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        spot_path = root / "spot.json"
        archive_path = root / "futures.json"
        spot_path.write_text(json.dumps({"records": [{"date": d} for d in spot_dates]}), encoding="utf-8")
        archive_path.write_text(json.dumps({"version": 1, "records": [{"date": d} for d in existing_dates]}), encoding="utf-8")
        fetched = []

        def fake_fetch(day, session=None):
            fetched.append(day)
            return b"zip-payload", "https://nse.example/bhavcopy"

        def fake_append(archive, day, url, payload, rows):
            archive["records"].append({
                "date": day, "contracts": rows, "research_only": True,
                "score_eligible": False,
            })
            return True

        output = io.StringIO()
        with mock.patch.object(backfill, "fetch_official_bhavcopy", side_effect=fake_fetch), \
             mock.patch.object(backfill, "parse_udiff_zip", return_value=[{"symbol": "NIFTY"}]), \
             mock.patch.object(backfill, "append_session", side_effect=fake_append), \
             mock.patch.object(backfill, "write_archive", side_effect=lambda path, data: Path(path).write_text(json.dumps(data), encoding="utf-8")), \
             mock.patch("sys.argv", ["nse_index_futures_backfill.py", "--sessions", str(len(spot_dates)), "--archive", str(archive_path), "--spot-archive", str(spot_path), "--delay", "0"]), \
             contextlib.redirect_stdout(output):
            backfill.main()
        return fetched, json.loads(output.getvalue()), json.loads(archive_path.read_text(encoding="utf-8"))

    def test_only_missing_spot_sessions_are_fetched_and_new_rows_stay_research_only(self):
        fetched, result, archive = self._run(
            ["2026-12-08", "2026-12-09", "2026-12-10"],
            ["2026-12-09"],
        )
        self.assertEqual(fetched, ["2026-12-08", "2026-12-10"])
        self.assertEqual(result["newly_captured"], 2)
        self.assertEqual(result["already_archived"], 1)
        for row in archive["records"]:
            if row["date"] in fetched:
                self.assertTrue(row["research_only"])
                self.assertFalse(row["score_eligible"])

    def test_no_download_when_all_requested_sessions_are_archived(self):
        dates = ["2026-12-09", "2026-12-10"]
        fetched, result, _ = self._run(dates, dates)
        self.assertEqual(fetched, [])
        self.assertEqual(result["newly_captured"], 0)
        self.assertEqual(result["already_archived"], 2)


if __name__ == "__main__":
    unittest.main()
