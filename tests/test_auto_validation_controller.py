import datetime as dt
import unittest
from unittest.mock import patch

from auto_validation_controller import OBSERVED, build_score_component_progress, build_report, check_cloudflare_health, fetch_main_data, validate_google_trends, validate_snapshot_files

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 11, 30, 3, 30, tzinfo=UTC)

def run(name, minutes=5, conclusion="success", status="completed", event="schedule"):
    stamp = (NOW - dt.timedelta(minutes=minutes)).isoformat()
    return {"name": name, "created_at": stamp, "status": status,
            "conclusion": conclusion, "event": event,
            "html_url": "https://example.test/run"}

class AutoValidationControllerTests(unittest.TestCase):
    def test_empty_mcx_records_are_reported_incomplete_not_crash(self):
        checks = validate_snapshot_files(
            {"mcx_bhavcopy_archive.json": {"records": []}}, NOW
        )
        self.assertEqual(checks["mcx_bhavcopy_archive.json"]["status"], "INCOMPLETE")
        self.assertIsNone(checks["mcx_bhavcopy_archive.json"]["source_date"])
    def test_production_data_workflows_are_in_observed_inventory(self):
        expected = {
            "Refresh Daily Stock Buying Activity after OI Archive",
            "Refresh FPI fortnightly sector tilt",
            "Refresh independent sector analysis",
            "Official Index Constituent Roster Refresh",
            "Build TRINETRA company data",
            "MCX EOD Bhavcopy Archive",
        }
        self.assertTrue(expected.issubset(OBSERVED))
        self.assertTrue(all(OBSERVED[name] > 0 for name in expected))

    def test_ready_requires_fresh_scan_pages_and_data(self):
        runs = [run("PDMP Scan"), run("Verify Published Pages Data Freshness")]
        runs += [run("PDMP Scan Watchdog", minutes=m) for m in (5, 10, 15, 20, 25, 30, 35, 40)]
        report = build_report({"updated": (NOW - dt.timedelta(minutes=10)).isoformat(), "trends": {"ok": True, "stale": False, "as_of": (NOW - dt.timedelta(minutes=20)).isoformat(), "bull_score_pct": 45, "bear_score_pct": 35, "neutral_score_pct": 20, "crowd_terms": [{"now": 1, "avg": 1}]}}, runs, NOW)
        self.assertEqual(report["overall"], "READY_FOR_REVIEW")
        self.assertTrue(report["pipeline_checks_passed"])
        self.assertFalse(report["score_update_allowed"])
        self.assertFalse(report["production_score_changed"])

    def test_failed_pages_check_blocks_readiness(self):
        runs = [run("PDMP Scan"), run("Verify Published Pages Data Freshness", conclusion="failure")]
        report = build_report({"updated": (NOW - dt.timedelta(minutes=10)).isoformat(), "trends": {"ok": True, "stale": False, "as_of": (NOW - dt.timedelta(minutes=20)).isoformat(), "bull_score_pct": 45, "bear_score_pct": 35, "neutral_score_pct": 20, "crowd_terms": [{"now": 1, "avg": 1}]}}, runs, NOW)
        self.assertEqual(report["overall"], "BLOCKED")
        self.assertIn("Verify Published Pages Data Freshness", report["blockers"])

    def test_stale_data_blocks_readiness(self):
        runs = [run("PDMP Scan"), run("Verify Published Pages Data Freshness")]
        report = build_report({"updated": (NOW - dt.timedelta(minutes=46)).isoformat()}, runs, NOW)
        self.assertIn("data.json freshness", report["blockers"])

    def test_missing_required_workflow_blocks_readiness(self):
        report = build_report({"updated": NOW.isoformat()}, [run("PDMP Scan")], NOW)
        self.assertIn("Verify Published Pages Data Freshness", report["blockers"])

    def test_fetch_main_data_uses_live_main_snapshot_not_checkout_file(self):
        expected = {"updated": "2026-11-30T14:29:00Z"}
        with patch("auto_validation_controller.github_get", return_value=expected) as get:
            actual = fetch_main_data("nagji247-png/pdmp-scanner", "token")
        self.assertEqual(actual, expected)
        get.assert_called_once_with(
            "https://raw.githubusercontent.com/nagji247-png/pdmp-scanner/main/data.json",
            "token",
        )

    def test_cloudflare_missing_configuration_is_not_reported_healthy(self):
        status = check_cloudflare_health(None)
        self.assertEqual(status["status"], "NOT_CONFIGURED")
        self.assertEqual(status["kv"], "NOT_CHECKED")

    def test_pending_run_does_not_pass(self):
        runs = [run("PDMP Scan", status="in_progress"), run("Verify Published Pages Data Freshness")]
        report = build_report({"updated": NOW.isoformat()}, runs, NOW)
        self.assertEqual(report["overall"], "BLOCKED")

    def test_stale_data_requires_recent_recovery_watchdog(self):
        runs = [run("PDMP Scan"), run("Verify Published Pages Data Freshness")]
        report = build_report(
            {"updated": (NOW - dt.timedelta(minutes=60)).isoformat()}, runs, NOW
        )
        self.assertIn("PDMP Scan Watchdog", report["blockers"])
        self.assertTrue(report["checks"]["PDMP Scan Watchdog"]["required"])
        self.assertEqual(report["checks"]["PDMP Scan Watchdog"]["status"], "missing")

    def test_one_recent_watchdog_run_does_not_prove_recurring_schedule(self):
        runs = [run("PDMP Scan"), run("Verify Published Pages Data Freshness"),
                run("PDMP Scan Watchdog", minutes=5)]
        report = build_report({"updated": (NOW - dt.timedelta(minutes=60)).isoformat()}, runs, NOW)
        self.assertIn("PDMP Scan Watchdog", report["blockers"])
        self.assertFalse(report["checks"]["PDMP Scan Watchdog"]["cadence_passed"])

    def test_workflow_specific_watchdog_runs_are_used_when_provided(self):
        unrelated = [run("PDMP Scan"), run("Verify Published Pages Data Freshness")]
        dedicated = [run("PDMP Scan Watchdog", minutes=m) for m in (5, 10, 15, 20, 25, 30, 35, 40)]
        report = build_report(
            {"updated": (NOW - dt.timedelta(minutes=60)).isoformat()},
            unrelated,
            NOW,
            watchdog_runs=dedicated,
        )
        self.assertTrue(report["checks"]["PDMP Scan Watchdog"]["cadence_passed"])
        self.assertEqual(report["checks"]["PDMP Scan Watchdog"]["scheduled_successes_last_60m"], 8)

    def test_large_gap_between_scheduled_watchdog_runs_blocks_cadence(self):
        runs = [run("PDMP Scan"), run("Verify Published Pages Data Freshness")]
        runs += [run("PDMP Scan Watchdog", minutes=m) for m in (5, 10, 15, 20, 25, 30, 35, 55)]
        report = build_report({"updated": (NOW - dt.timedelta(minutes=60)).isoformat()}, runs, NOW)
        check = report["checks"]["PDMP Scan Watchdog"]
        self.assertEqual(check["scheduled_successes_last_60m"], 8)
        self.assertEqual(check["max_interval_gap_minutes"], 20.0)
        self.assertFalse(check["cadence_passed"])
        self.assertIn("PDMP Scan Watchdog", report["blockers"])

    def test_manual_watchdog_runs_do_not_count_as_cron_cadence(self):
        runs = [run("PDMP Scan"), run("Verify Published Pages Data Freshness")]
        runs += [run("PDMP Scan Watchdog", minutes=m, event="workflow_dispatch")
                 for m in (5, 10, 15, 20, 25, 30, 35, 40)]
        report = build_report({"updated": (NOW - dt.timedelta(minutes=60)).isoformat()}, runs, NOW)
        self.assertIn("PDMP Scan Watchdog", report["blockers"])
        self.assertEqual(report["checks"]["PDMP Scan Watchdog"]["scheduled_successes_last_60m"], 0)
    def test_recent_manual_run_cannot_mask_stale_scheduled_heartbeat(self):
        runs = [run("PDMP Scan"), run("Verify Published Pages Data Freshness")]
        runs += [run("PDMP Scan Watchdog", minutes=m) for m in (50, 55)]
        runs += [run("PDMP Scan Watchdog", minutes=1, event="workflow_dispatch")]
        report = build_report({"updated": NOW.isoformat()}, runs, NOW)
        check = report["checks"]["PDMP Scan Watchdog"]
        self.assertEqual(check["age_minutes"], 50.0)
        self.assertIn("PDMP Scan Watchdog", report["blockers"])

    def test_latest_failed_scheduled_run_blocks_heartbeat(self):
        runs = [run("PDMP Scan"), run("Verify Published Pages Data Freshness")]
        runs += [run("PDMP Scan Watchdog", minutes=m) for m in (5, 10, 15, 20, 25, 30, 35)]
        runs += [run("PDMP Scan Watchdog", minutes=1, conclusion="failure")]
        report = build_report({"updated": NOW.isoformat()}, runs, NOW)
        check = report["checks"]["PDMP Scan Watchdog"]
        self.assertEqual(check["conclusion"], "failure")
        self.assertIn("PDMP Scan Watchdog", report["blockers"])

    def test_fresh_data_still_requires_weekday_watchdog_heartbeat(self):
        runs = [run("PDMP Scan"), run("Verify Published Pages Data Freshness")]
        report = build_report({"updated": NOW.isoformat()}, runs, NOW)
        self.assertIn("PDMP Scan Watchdog", report["blockers"])
        self.assertTrue(report["checks"]["PDMP Scan Watchdog"]["required"])

    def test_recent_successful_watchdog_passes_weekday_heartbeat_gate(self):
        runs = [
            run("PDMP Scan"),
            run("Verify Published Pages Data Freshness"),
            *[run("PDMP Scan Watchdog", minutes=minute) for minute in (5, 10, 15, 20, 25, 30, 35, 40)],
        ]
        report = build_report(
            {"updated": (NOW - dt.timedelta(minutes=60)).isoformat()}, runs, NOW
        )
        self.assertNotIn("PDMP Scan Watchdog", report["blockers"])
        self.assertTrue(report["checks"]["PDMP Scan Watchdog"]["passed"])
        self.assertEqual(report["checks"]["PDMP Scan Watchdog"]["scheduled_successes_last_60m"], 8)


    def test_google_trends_requires_success_timestamp_scores_and_terms(self):
        good = {"trends": {"ok": True, "stale": False,
                "as_of": (NOW - dt.timedelta(minutes=30)).isoformat(),
                "bull_score_pct": 45, "bear_score_pct": 35,
                "neutral_score_pct": 20, "crowd_terms": [{"now": 5, "avg": 4}]}}
        self.assertEqual(validate_google_trends(good, NOW)["status"], "FRESH")
        self.assertEqual(validate_google_trends({"trends": {"ok": False}}, NOW)["status"], "INCOMPLETE")
        missing_scores = {"trends": {"ok": True, "stale": False,
                         "as_of": NOW.isoformat(), "crowd_terms": [{"now": 1}]}}
        self.assertEqual(validate_google_trends(missing_scores, NOW)["status"], "INCOMPLETE")

    def test_google_trends_stale_and_future_readings_are_not_accepted(self):
        stale = {"trends": {"ok": True, "stale": False,
                 "as_of": (NOW - dt.timedelta(minutes=151)).isoformat(),
                 "bull_score_pct": 45, "bear_score_pct": 35,
                 "neutral_score_pct": 20, "crowd_terms": [{"now": 5}]}}
        future = {"trends": {"ok": True, "stale": False,
                  "as_of": (NOW + dt.timedelta(minutes=10)).isoformat(),
                  "bull_score_pct": 45, "bear_score_pct": 35,
                  "neutral_score_pct": 20, "crowd_terms": [{"now": 5}]}}
        self.assertEqual(validate_google_trends(stale, NOW)["status"], "STALE")
        self.assertEqual(validate_google_trends(future, NOW)["status"], "INVALID")

    def test_missing_google_trends_blocks_readiness(self):
        runs = [run("PDMP Scan"), run("Verify Published Pages Data Freshness")]
        report = build_report({"updated": NOW.isoformat()}, runs, NOW)
        self.assertIn("Google Trends source data", report["blockers"])


    def test_daily_stock_activity_requires_cash_coverage_and_matching_oi_date(self):
        valid = {"as_of": "2026-11-30", "rows": [],
                 "universe": {"nse_eq_symbols_scanned": 2500},
                 "coverage_counts": {"cash_quote_valid_symbols": 2450},
                 "strong_diagnostics": {"current_fo_record_date": "2026-11-30"}}
        # The source date is later than the last completed session at this
        # pre-open test timestamp; provide the required official calendar.
        files = {
            "daily_stock_buying_activity.json": valid,
            "exchange_calendar.json": {"holidays": [], "special_sessions": {}},
        }
        checks = validate_snapshot_files(files, NOW)
        self.assertEqual(checks["daily_stock_buying_activity.json"]["status"], "FRESH")
        valid["strong_diagnostics"]["current_fo_record_date"] = "2026-11-27"
        checks = validate_snapshot_files(files, NOW)
        self.assertEqual(checks["daily_stock_buying_activity.json"]["status"], "INCOMPLETE")

    def test_daily_activity_stale_when_latest_nse_session_was_missed(self):
        now = dt.datetime(2026, 12, 2, 3, 40, tzinfo=UTC)  # 09:10 IST
        payload = {"as_of": "2026-11-30", "rows": [],
                   "universe": {"nse_eq_symbols_scanned": 2500},
                   "coverage_counts": {"cash_quote_valid_symbols": 2450},
                   "strong_diagnostics": {"current_fo_record_date": "2026-11-30"}}
        calendar = {"holidays": [], "special_sessions": {}}
        checks = validate_snapshot_files({
            "daily_stock_buying_activity.json": payload,
            "exchange_calendar.json": calendar,
        }, now)
        self.assertEqual(checks["daily_stock_buying_activity.json"]["status"], "STALE")
        self.assertEqual(
            checks["daily_stock_buying_activity.json"]["reason"],
            "source_date_behind_latest_completed_nse_session",
        )

    def test_daily_activity_expects_today_after_nse_eod_close(self):
        now = dt.datetime(2026, 12, 2, 13, 30, tzinfo=UTC)  # 19:00 IST
        payload = {"as_of": "2026-12-01", "rows": [],
                   "universe": {"nse_eq_symbols_scanned": 2500},
                   "coverage_counts": {"cash_quote_valid_symbols": 2450},
                   "strong_diagnostics": {"current_fo_record_date": "2026-12-01"}}
        calendar = {"holidays": [], "special_sessions": {}}
        checks = validate_snapshot_files({
            "daily_stock_buying_activity.json": payload,
            "exchange_calendar.json": calendar,
        }, now)
        self.assertEqual(checks["daily_stock_buying_activity.json"]["status"], "STALE")
        payload["as_of"] = "2026-12-02"
        payload["strong_diagnostics"]["current_fo_record_date"] = "2026-12-02"
        checks = validate_snapshot_files({
            "daily_stock_buying_activity.json": payload,
            "exchange_calendar.json": calendar,
        }, now)
        self.assertEqual(checks["daily_stock_buying_activity.json"]["status"], "FRESH")

    def test_daily_activity_respects_weekends_and_nse_holidays(self):
        now = dt.datetime(2026, 12, 28, 3, 40, tzinfo=UTC)  # Monday 09:10 IST
        payload = {"as_of": "2026-12-24", "rows": [],
                   "universe": {"nse_eq_symbols_scanned": 2500},
                   "coverage_counts": {"cash_quote_valid_symbols": 2450},
                   "strong_diagnostics": {"current_fo_record_date": "2026-12-24"}}
        calendar = {"holidays": [{"date": "2026-12-25", "name": "Christmas"}],
                    "special_sessions": {}}
        checks = validate_snapshot_files({
            "daily_stock_buying_activity.json": payload,
            "exchange_calendar.json": calendar,
        }, now)
        self.assertEqual(checks["daily_stock_buying_activity.json"]["status"], "FRESH")

    def test_snapshot_file_checks_validate_source_dates_and_real_coverage(self):
        files = {
            "fpi-sector-data.json": {"history": [{"end_date": "2026-11-15", "sectors": [{} for _ in range(22)]}]},
            "sector-analysis.json": {"expected_market_date": "2026-11-30", "companies": [
                {"ok": True, "date": "2026-11-30"} for _ in range(8)
            ]},
            "index_constituent_rosters.json": {
                "captured_at": "2026-11-30T03:00:00Z",
                "rosters": {
                    "NIFTY": {"members": [{} for _ in range(50)]},
                    "BANKNIFTY": {"members": [{} for _ in range(14)]},
                    "SENSEX": {"members": [{} for _ in range(30)]},
                },
            },
            "mcx_bhavcopy_archive.json": {"records": [
                {"date": "2026-11-26", "contract_count": 10},
                {"date": "2026-11-27", "contract_count": 11},
            ]},
        }
        checks = validate_snapshot_files(files, NOW)
        for filename in files:
            self.assertEqual(checks[filename]["status"], "FRESH", filename)
        self.assertEqual(checks["sector-analysis.json"]["valid_row_count"], 8)

    def test_snapshot_file_checks_reject_stale_and_incomplete_payloads(self):
        files = {
            "fpi-sector-data.json": {"history": [{"end_date": "2026-09-01", "sectors": [{} for _ in range(22)]}]},
            "sector-analysis.json": {"expected_market_date": "2026-11-30", "companies": [
                {"ok": True, "date": "2026-11-30"}, {"ok": False, "date": "2026-11-30"}
            ]},
            "index_constituent_rosters.json": {"captured_at": "2026-11-30T03:00:00Z", "rosters": {}},
            "mcx_bhavcopy_archive.json": {"records": [{"date": "2026-11-27", "contract_count": 0}]},
        }
        checks = validate_snapshot_files(files, NOW)
        self.assertEqual(checks["fpi-sector-data.json"]["status"], "STALE")
        self.assertEqual(checks["sector-analysis.json"]["status"], "INCOMPLETE")
        self.assertEqual(checks["index_constituent_rosters.json"]["status"], "INCOMPLETE")
        self.assertEqual(checks["mcx_bhavcopy_archive.json"]["status"], "INCOMPLETE")
        old_mcx = {"mcx_bhavcopy_archive.json": {"records": [{"date": "2026-11-26", "contract_count": 10}]}}
        self.assertEqual(validate_snapshot_files(old_mcx, NOW)["mcx_bhavcopy_archive.json"]["status"], "STALE")

    def test_missing_production_snapshots_block_readiness_when_snapshot_fetch_is_enabled(self):
        report = build_report(
            {"updated": NOW.isoformat()},
            [run("PDMP Scan"), run("Verify Published Pages Data Freshness")],
            NOW,
            snapshot_files={},
        )
        self.assertEqual(report["overall"], "BLOCKED")
        self.assertTrue(any(item.startswith("source snapshot:") for item in report["blockers"]))
        self.assertEqual(
            report["snapshot_file_checks"]["daily_stock_buying_activity.json"]["status"],
            "MISSING",
        )


    def test_external_cloudflare_heartbeat_replaces_missing_github_cron(self):
        runs = [run("PDMP Scan"), run("Verify Published Pages Data Freshness")]
        external = [run("TRINETRA External Watchdog Heartbeat Relay", minutes=m,
                        event="repository_dispatch") for m in (5, 10, 15, 20, 25, 30, 35, 40)]
        data = {
            "updated": (NOW - dt.timedelta(minutes=10)).isoformat(),
            "trends": {"ok": True, "stale": False,
                       "as_of": (NOW - dt.timedelta(minutes=20)).isoformat(),
                       "bull_score_pct": 45, "bear_score_pct": 35,
                       "neutral_score_pct": 20, "crowd_terms": [{"now": 1}]},
        }
        report = build_report(data, runs, NOW, watchdog_runs=[],
                              external_watchdog_runs=external)
        self.assertTrue(report["checks"]["External Watchdog Heartbeat"]["passed"])
        self.assertTrue(report["checks"]["PDMP Scan Watchdog"]["external_fallback_passed"])
        self.assertNotIn("PDMP Scan Watchdog", report["blockers"])

    def test_missing_external_heartbeat_does_not_mask_missing_github_cron(self):
        runs = [run("PDMP Scan"), run("Verify Published Pages Data Freshness")]
        data = {
            "updated": NOW.isoformat(),
            "trends": {"ok": True, "stale": False, "as_of": NOW.isoformat(),
                       "bull_score_pct": 45, "bear_score_pct": 35,
                       "neutral_score_pct": 20, "crowd_terms": [{"now": 1}]},
        }
        report = build_report(data, runs, NOW, watchdog_runs=[],
                              external_watchdog_runs=[])
        self.assertEqual(report["checks"]["External Watchdog Heartbeat"]["status"], "MISSING")
        self.assertIn("PDMP Scan Watchdog", report["blockers"])

    def test_manual_external_workflow_dispatches_do_not_count_as_heartbeat(self):
        external = [run("TRINETRA External Watchdog Heartbeat Relay", minutes=m,
                        event="workflow_dispatch") for m in (5, 10, 15, 20, 25, 30, 35, 40)]
        from auto_validation_controller import validate_external_watchdog_heartbeat
        result = validate_external_watchdog_heartbeat(external, NOW, True)
        self.assertFalse(result["passed"])
        self.assertEqual(result["successful_heartbeats_last_60m"], 0)

    def test_report_separates_component_data_availability_from_validation(self):
        data = {"instruments": {"NIFTY": {"component_breakdown": {
            "experimental_combined_final": {"exploratory_score": {
                "score": 1.5, "status": "exploratory",
                "component_evidence": {"eod_option_oi": {"score": 2.0, "source_date": "2026-11-30", "validation_status": "NOT_VALIDATED"}},
                "withheld_components": {"atm_ce_pe": "score missing"},
            }},
            "data_only_weight_validation": {"minimum_sessions": 60, "components": {
                "eod_option_oi": {"status": "VALIDATION_PENDING", "sample_sessions": 5, "reason": "60 samples required"},
            }},
        }}}}
        progress = build_score_component_progress(data)
        nifty = progress["indices"]["NIFTY"]
        self.assertEqual(nifty["available_count"], 1)
        self.assertEqual(nifty["components"]["eod_option_oi"]["data_status"], "AVAILABLE")
        self.assertEqual(nifty["components"]["eod_option_oi"]["validation_status"], "VALIDATION_PENDING")
        self.assertEqual(nifty["components"]["atm_ce_pe"]["data_status"], "MISSING_OR_INVALID")
        self.assertEqual(nifty["components"]["eod_option_oi"]["sample_sessions"], 5)

    def test_sector_watchlist_ignores_future_partial_candle_when_expected_session_exists(self):
        from sector_watchlist import completed_session_rows
        class FakeIndexValue:
            def __init__(self, value):
                self.value = dt.date.fromisoformat(value)
            def date(self):
                return self.value
            def __str__(self):
                return self.value.isoformat()
        class FakeFrame:
            def __init__(self, dates):
                self.index = [FakeIndexValue(x) for x in dates]
                self.empty = not bool(dates)
                self.iloc = self
            def __getitem__(self, key):
                if isinstance(key, slice):
                    return FakeFrame([str(x) for x in self.index[key]])
                raise KeyError(key)
            def __len__(self):
                return len(self.index)
        frame = FakeFrame(["2026-11-30", "2026-12-01", "2026-12-02"])
        selected, latest = completed_session_rows(frame, dt.date(2026, 12, 1))
        self.assertEqual(latest, dt.date(2026, 12, 1))
        self.assertEqual([str(x) for x in selected.index], ["2026-11-30", "2026-12-01"])

    def test_sector_watchlist_does_not_use_future_candle_when_expected_session_missing(self):
        from sector_watchlist import completed_session_rows
        class FakeIndexValue:
            def __init__(self, value):
                self.value = dt.date.fromisoformat(value)
            def date(self):
                return self.value
            def __str__(self):
                return self.value.isoformat()
        class FakeFrame:
            def __init__(self, dates):
                self.index = [FakeIndexValue(x) for x in dates]
                self.empty = not bool(dates)
                self.iloc = self
            def __getitem__(self, key):
                if isinstance(key, slice):
                    return FakeFrame([str(x) for x in self.index[key]])
                raise KeyError(key)
            def __len__(self):
                return len(self.index)
        frame = FakeFrame(["2026-11-30", "2026-12-02"])
        selected, latest = completed_session_rows(frame, dt.date(2026, 12, 1))
        self.assertEqual(latest, dt.date(2026, 11, 30))
        self.assertEqual([str(x) for x in selected.index], ["2026-11-30"])

    def test_sector_session_date_uses_exchange_holidays(self):
        from sector_watchlist import expected_nse_session
        calendar = {
            "holidays": [{"date": "2026-12-01", "name": "Test holiday"}],
            "special_sessions": {},
        }
        before_open = dt.datetime(2026, 12, 2, 9, 5)
        after_close = dt.datetime(2026, 12, 2, 16, 0)
        self.assertEqual(expected_nse_session(before_open, calendar), dt.date(2026, 11, 30))
        self.assertEqual(expected_nse_session(after_close, calendar), dt.date(2026, 12, 2))

    def test_sector_session_date_honors_special_trading_session(self):
        from sector_watchlist import expected_nse_session
        calendar = {
            "holidays": [{"date": "2026-11-08", "name": "Muhurat"}],
            "special_sessions": {"2026-11-08": {"regular_end": "15:40"}},
        }
        before_close = dt.datetime(2026, 11, 8, 15, 50)
        after_close = dt.datetime(2026, 11, 8, 16, 0)
        self.assertEqual(expected_nse_session(before_close, calendar), dt.date(2026, 11, 6))
        self.assertEqual(expected_nse_session(after_close, calendar), dt.date(2026, 11, 8))

if __name__ == "__main__":
    unittest.main()
