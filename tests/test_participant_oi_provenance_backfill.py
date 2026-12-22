import datetime as dt
import unittest
from unittest.mock import Mock

from participant_oi_provenance_backfill import (
    audit_archive,
    compare_index_futures,
    parse_nse_participant_csv,
)

CSV = """Client Type,Future Index Long,Future Index Short,Future Stock Long
FII,100,80,10
DII,110,90,11
PRO,120,100,12
CLIENT,130,110,13
"""


class ParticipantOIProvenanceBackfillTests(unittest.TestCase):
    def setUp(self):
        self.records = [{
            "date": "2026-12-15",
            "participants": {
                "FII": {"future_index_long": 100, "future_index_short": 80},
                "DII": {"future_index_long": 110, "future_index_short": 90},
                "PRO": {"future_index_long": 120, "future_index_short": 100},
                "CLIENT": {"future_index_long": 130, "future_index_short": 110},
            },
        }]

    def test_parse_requires_all_four_participants_and_integer_values(self):
        parsed = parse_nse_participant_csv(CSV.encode())
        self.assertEqual(parsed["FII"]["future_index_long"], 100)
        with self.assertRaises(ValueError):
            parse_nse_participant_csv(CSV.replace("CLIENT,130,110,13\n", "").encode())
        with self.assertRaises(ValueError):
            parse_nse_participant_csv(CSV.replace("FII,100,80,10", "FII,,80,10").encode())

    def test_exact_match_adds_hash_provenance_without_changing_values(self):
        response = Mock(status_code=200, content=CSV.encode())
        getter = Mock(return_value=response)
        archive = {"records": self.records}
        result = audit_archive(
            archive, getter=getter, pause_seconds=0,
            now=dt.datetime(2026, 12, 16, tzinfo=dt.timezone.utc),
            start_date="2026-12-15", end_date="2026-12-15",
        )
        record = result["records"][0]
        self.assertEqual(record["provenance_status"], "sha256_verified")
        self.assertEqual(record["verification_status"], "participant_values_match")
        self.assertEqual(len(record["source_sha256"]), 64)
        self.assertEqual(record["participants"]["FII"]["future_index_long"], 100)
        self.assertEqual(result["provenance_backfill"]["remaining_legacy_unverified"], 0)

    def test_mismatch_is_marked_and_archived_values_are_not_overwritten(self):
        changed = CSV.replace("FII,100,80,10", "FII,101,80,10")
        response = Mock(status_code=200, content=changed.encode())
        result = audit_archive(
            {"records": self.records}, getter=Mock(return_value=response),
            pause_seconds=0, start_date="2026-12-15", end_date="2026-12-15",
        )
        record = result["records"][0]
        self.assertEqual(record["provenance_status"], "mismatch")
        self.assertEqual(record["participants"]["FII"]["future_index_long"], 100)
        self.assertIn("FII.future_index_long", record["verification_mismatch_fields"])

    def test_only_latest_session_is_checked_once_per_run(self):
        records = [
            {"date": f"2026-12-{day:02d}", "provenance_status": "legacy_unverified",
             "participants": self.records[0]["participants"]}
            for day in range(1, 6)
        ]
        calls = []
        def getter(url, **kwargs):
            calls.append(url)
            return Mock(status_code=200, content=CSV.encode())
        result = audit_archive(
            {"records": records}, max_requests=99, getter=getter, pause_seconds=0,
            start_date="2026-12-01", end_date="2026-12-05",
        )
        self.assertEqual(len(calls), 5)
        self.assertEqual(result["provenance_backfill"]["checked_this_run"], 5)
        self.assertEqual(result["provenance_backfill"]["remaining_legacy_unverified"], 0)
        self.assertIn("01122026", calls[0])
        self.assertIn("05122026", calls[-1])

    def test_pending_older_record_is_checked_even_when_latest_is_verified(self):
        records = [
            {"date": "2026-12-14", "provenance_status": "legacy_unverified",
             "participants": self.records[0]["participants"]},
            {"date": "2026-12-15", "provenance_status": "sha256_verified",
             "participants": self.records[0]["participants"]},
        ]
        getter = Mock(return_value=Mock(status_code=200, content=CSV.encode()))
        result = audit_archive(
            {"records": records}, getter=getter, pause_seconds=0,
            start_date="2026-12-14", end_date="2026-12-15",
        )
        self.assertEqual(result["provenance_backfill"]["checked_this_run"], 1)
        self.assertIn("14122026", getter.call_args.args[0])
        self.assertEqual(result["records"][0]["provenance_status"], "sha256_verified")
        self.assertEqual(result["records"][1]["provenance_status"], "sha256_verified")

    def test_source_unavailable_records_are_retried_before_older_legacy(self):
        records = [
            {"date": "2026-12-10", "provenance_status": "legacy_unverified",
             "participants": self.records[0]["participants"]},
            {"date": "2026-12-15", "provenance_status": "source_unavailable",
             "participants": self.records[0]["participants"]},
        ]
        calls = []
        def getter(url, **kwargs):
            calls.append(url)
            return Mock(status_code=200, content=CSV.encode())
        result = audit_archive(
            {"records": records}, getter=getter, pause_seconds=0,
            start_date="2026-12-10", end_date="2026-12-15",
        )
        self.assertEqual(len(calls), 2)
        self.assertIn("10122026", calls[0])
        self.assertIn("15122026", calls[1])
        self.assertEqual(result["records"][1]["provenance_status"], "sha256_verified")

    def test_unavailable_source_is_not_marked_verified(self):
        response = Mock(status_code=404, content=b"")
        result = audit_archive(
            {"records": self.records}, getter=Mock(return_value=response),
            pause_seconds=0, start_date="2026-12-15", end_date="2026-12-15",
        )
        self.assertEqual(result["records"][0]["provenance_status"], "source_unavailable")
        self.assertEqual(result["records"][0]["verification_status"], "not_verified")


    def test_only_records_inside_explicit_mmi_window_are_checked(self):
        records = [
            {"date": "2026-12-09", "provenance_status": "legacy_unverified",
             "participants": self.records[0]["participants"]},
            {"date": "2026-12-10", "provenance_status": "legacy_unverified",
             "participants": self.records[0]["participants"]},
            {"date": "2026-12-11", "provenance_status": "legacy_unverified",
             "participants": self.records[0]["participants"]},
        ]
        calls = []
        def getter(url, **kwargs):
            calls.append(url)
            return Mock(status_code=200, content=CSV.encode())
        result = audit_archive(
            {"records": records}, max_requests=15, getter=getter, pause_seconds=0,
            start_date="2026-12-10", end_date="2026-12-10",
        )
        self.assertEqual(len(calls), 1)
        self.assertEqual(result["records"][0]["provenance_status"], "legacy_unverified")
        self.assertEqual(result["records"][1]["provenance_status"], "sha256_verified")
        self.assertEqual(result["records"][2]["provenance_status"], "legacy_unverified")
        self.assertEqual(result["provenance_backfill"]["verification_scope"], "current_mmi_window_only")

    def test_missing_mmi_window_fails_closed(self):
        with self.assertRaises(ValueError):
            audit_archive({"records": self.records}, getter=Mock(), pause_seconds=0)

if __name__ == "__main__":
    unittest.main()
