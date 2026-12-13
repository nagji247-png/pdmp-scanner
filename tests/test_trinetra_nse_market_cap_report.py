import datetime as dt
import io
import unittest
import zipfile
from unittest.mock import patch

import trinetra_data


class FakeResponse:
    def __init__(self, content):
        self.content = content

    def raise_for_status(self):
        return None


class FakeSession:
    def __init__(self, payload):
        self.payload = payload
        self.headers = {}
        self.urls = []

    def get(self, url, timeout):
        self.urls.append(url)
        return FakeResponse(self.payload)


class SequenceSession(FakeSession):
    def __init__(self, payloads):
        super().__init__(payloads)
        self.payloads = list(payloads)

    def get(self, url, timeout):
        self.urls.append(url)
        return FakeResponse(self.payloads.pop(0))


def make_pr_zip():
    csv_text = (
        "Trade Date,Symbol,Series,Security Name,Category,Last Trade Date,"
        "Face Value,Issue Size,Close Price,Paid up value,Market Cap(Rs.)\n"
        "11-Dec-2026,RELIANCE,EQ,Reliance Industries,Listed,11-Dec-2026,10,100,1500,100,2000000000000\n"
        "11-Dec-2026,ABC,BE,ABC Ltd,Listed,11-Dec-2026,10,100,100,100,9000000000\n"
        "11-Dec-2026,XYZ,BZ,XYZ Ltd,Listed,11-Dec-2026,10,100,100,100,7000000000\n"
        "11-Dec-2026,PERM_EQ,EQ,Permitted EQ Ltd,Permitted,11-Dec-2026,10,100,100,100,8000000000\n"
        "11-Dec-2026,PERM_BE,BE,Permitted BE Ltd,Permitted,11-Dec-2026,10,100,100,100,6000000000\n"
        "11-Dec-2026,TOTAL,BE,Total Ltd,Listed,11-Dec-2026,10,100,100,100,5000000000\n"
        "11-Dec-2026,TOTAL,,,,,,,,,512526738719470.80\n"
        "11-Dec-2026,BAD,EQ,Bad Cap Ltd,Listed,11-Dec-2026,10,100,100,100,NA\n"
    )
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("mcap11122026.csv", csv_text)
    return output.getvalue()


class NseMarketCapReportTests(unittest.TestCase):
    def test_reads_all_listed_series_excludes_permitted_and_footer_rows(self):
        session = FakeSession(make_pr_zip())
        with patch.object(trinetra_data.requests, "Session", return_value=session):
            result = trinetra_data.get_nse_market_caps(
                today=dt.date(2026, 12, 11), lookback_days=1
            )

        self.assertEqual(result["as_of"], "2026-12-11")
        self.assertEqual(result["source"], "NSE official PR MCAP report")
        self.assertEqual(result["market_caps"], {
            "RELIANCE": 2_000_000_000_000.0,
            "ABC": 9_000_000_000.0,
            "XYZ": 7_000_000_000.0,
            "TOTAL": 5_000_000_000.0,
        })
        self.assertEqual(result["permitted_symbols"], ["PERM_BE", "PERM_EQ"])
        self.assertTrue(session.urls[0].endswith("/PR111226.zip"))
        self.assertEqual(session.headers.get("Referer"), "https://www.nseindia.com/")

    def test_falls_back_to_archives_host_when_nsearchives_is_not_a_zip(self):
        session = SequenceSession([b"<html>temporary edge response</html>", b"<html>temporary edge response</html>", make_pr_zip()])
        with patch.object(trinetra_data.requests, "Session", return_value=session):
            result = trinetra_data.get_nse_market_caps(
                today=dt.date(2026, 12, 11), lookback_days=1
            )

        self.assertEqual(result["as_of"], "2026-12-11")
        self.assertIn("archives.nseindia.com", session.urls[2])
        self.assertEqual(result["market_caps"]["ABC"], 9_000_000_000.0)
        self.assertEqual(result["permitted_symbols"], ["PERM_BE", "PERM_EQ"])

    def test_returns_empty_result_when_zip_has_no_expected_mcap_member(self):
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as archive:
            archive.writestr("other.csv", "Symbol,Market Cap(Rs.)\nABC,100\n")
        session = FakeSession(output.getvalue())
        with patch.object(trinetra_data.requests, "Session", return_value=session):
            result = trinetra_data.get_nse_market_caps(
                today=dt.date(2026, 12, 11), lookback_days=1
            )
        self.assertEqual(result["market_caps"], {})
        self.assertEqual(result["permitted_symbols"], [])
        self.assertIsNone(result["as_of"])


if __name__ == "__main__":
    unittest.main()
