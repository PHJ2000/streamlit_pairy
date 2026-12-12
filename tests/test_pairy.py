"""실제 급여나 개인 정보 없이 재현하는 페어리 검사."""

import csv
import io
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from build import build
from pairy.cli import main
from pairy.demo import example
from pairy.inputs import (
    InputError,
    case_counts,
    decision_year,
    family_view,
    salary_rows,
)
from pairy.reports import case_csv, docket_report, page, salary_csv, salary_report
from pairy.stats import Filters, compare_jobs, percentile, popular, search_cases, spread

PAY = "work_year,experience_level,job_title,salary_in_usd\n"
CASES = "case_number,SOC_TITLE,case_status,visa_class,decision_date\n"


def entry(name="Engineer", level="SE", year=2024, n=10):
    return "".join(f"{year},{level},{name},{1000 + i}\n" for i in range(n))


def parse(text):
    return salary_rows((PAY + text).encode())


def read(text):
    return case_counts((CASES + text).encode())


def csvrows(raw):
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))


class Inputs(unittest.TestCase):
    def test_headers(self):
        for data in (
            b"",
            b"bad",
            b"\xff",
            b"a\0b",
            b"job_title,job title\n",
            b'"one\n',
            b"a" * 65537,
            b"," * 904,
            (PAY + "bad").encode(),
            (PAY + "2021,SE,,30").encode(),
        ):
            with self.subTest(length=len(data)), self.assertRaises(InputError):
                salary_rows(data)

    def test_ceiling(self):
        with patch("pairy.inputs.LIMIT", 20), self.assertRaises(InputError):
            parse(entry())
        with patch("pairy.inputs.LIMIT_ROWS", 3), self.assertRaises(InputError):
            parse(entry())

    def test_quarantine_avoids_personal_information(self):
        data = parse(
            '2000,EX,NN,"10,123.45"\n2022,EN,NN,0\n2024,SA,PrivateName,30\n2020,SE,_,-1\n0000,SE,X,5\nno\n1980,MI,NN,994.009'
        )
        self.assertEqual(
            (data.quality.total, data.quality.dropped, len(data.quality.issues)),
            (7, 6, 5),
        )
        self.assertNotIn("PrivateName", repr(data))
        self.assertEqual(data.rows[0].usd, Decimal("10123.45"))

    def test_duplicate_not_from_unneeded_columns(self):
        data = salary_rows(
            (
                PAY.rstrip()
                + ",ignored\n2020,EN,Ba_sic,10.0,private1\n2020,en,Ba sic,10.00,private2"
            ).encode()
        )
        self.assertEqual(data.quality.repeated, 1)
        self.assertNotIn("private", repr(data))

    def test_family_alignment_and_multiplicity(self):
        rows = parse(entry("A") + entry("B") + entry("A"))
        fam = parse(entry("X") * 3)
        result = family_view(rows, fam)
        self.assertEqual(sum(r.duplicate for r in result.rows), 10)
        self.assertEqual(result.quality.repeated, 10)
        for bad in [
            parse(entry("Y")),
            parse(entry("X") * 2 + entry("Y")),
            parse(entry("Y", year=2025) * 3),
        ]:
            with self.assertRaises(InputError):
                family_view(rows, bad)

    def test_demo_survives_import(self):
        self.assertTrue(salary_rows(example("pay")).quality.synthetic)
        self.assertTrue(case_counts(example("lca")).quality.synthetic)


class Comparisons(unittest.TestCase):
    def test_percentile_and_spread(self):
        v = [Decimal(i) for i in [6, 5, 3, 1, 2, 4]]
        s = spread(v)
        self.assertEqual(
            (s.low, s.median, s.high, s.average),
            tuple(map(Decimal, ("2.25", "3.5", "4.75", "3.5"))),
        )
        self.assertEqual(percentile([1, 2, 2, 3], 2), 50)
        self.assertIsNone(spread(v[:4], 1))

    def test_level_and_year_rules(self):
        data = parse(
            entry("A")
            + entry("A", "EN", 2021)
            + entry("A", "SE", 2021, n=3)
            + entry("B", n=4)
        )
        f = Filters(level="SE")
        self.assertEqual(popular(data, f), ["A", "B"])
        a, b = compare_jobs(data, f, ["A", "B"], Decimal(1004))
        self.assertEqual(a.current.n, 13)
        self.assertEqual(a.levels["EN"].n, 10)
        self.assertIsNone(a.annual[2021])
        self.assertIsNone(b.current)
        self.assertIsNone(b.marker)
        self.assertEqual(
            {r["직무"] for r in csvrows(salary_csv([a, b], "가상", f))}, {"A"}
        )

    def test_salary_filter_fields(self):
        data = salary_rows(
            (
                PAY.rstrip()
                + ",company_location,company_size,remote_ratio,employment_type\n"
                + "2020,EX,Lead,1000,gb,L,100,FT\n" * 6
                + "2020,EX,Lead,2000,GB,L,0,FT\n" * 6
            ).encode()
        )
        chosen = compare_jobs(
            data, Filters(2020, 2020, "EX", "GB", "100", "FT", "L", False, 5), ["Lead"]
        )[0]
        self.assertEqual(chosen.current.n, 6)
        self.assertEqual(chosen.current.median, 1000)
        self.assertIsNone(chosen.unique)

    def test_exclusion(self):
        data = parse(entry() * 3)
        a = compare_jobs(data, Filters(), ["Engineer"])[0]
        b = compare_jobs(data, Filters(unique=True), ["Engineer"])[0]
        self.assertEqual(a.unique, b.current)
        self.assertEqual((a.current.n, a.repeated, b.current.n), (30, 20, 10))

    def test_limits(self):
        for args in [{"first": 2050, "last": 2024}, {"minimum": 4}, {"minimum": 1001}]:
            with self.assertRaises(InputError):
                Filters(**args)
        for jobs in [[], list("abcdef"), ["a", "a"]]:
            with self.assertRaises(InputError):
                compare_jobs(parse(entry()), Filters(), jobs)
        with self.assertRaises(InputError):
            compare_jobs(parse(entry()), Filters(), ["Engineer"], Decimal("NaN"))

    def test_safe_export_without_marker(self):
        title = "=<img src=x onerror=alert(1)>"
        data = parse(entry(title))
        f = Filters()
        jobs = compare_jobs(data, f, [title], Decimal(1234567))
        doc = page(salary_report(jobs, "<private>", f, data.quality))
        self.assertNotIn("<img", doc)
        self.assertIn("&lt;img", doc)
        self.assertNotIn("1234567", doc)
        self.assertNotIn("비교액 위치", doc)
        self.assertIn("비교액 위치", salary_report(jobs, "가상", f, data.quality, True))
        self.assertEqual(csvrows(salary_csv(jobs, "가상", f))[0]["직무"], "'" + title)


class LCA(unittest.TestCase):
    def test_arithmetic_dates(self):
        self.assertEqual(decision_year("02/29/2024"), "2024")
        self.assertEqual(decision_year("2022-12-30T14:00:00"), "2022")
        with self.assertRaises(InputError):
            decision_year("2/29/2023")

    def test_distinct_applications_and_status(self):
        data = read(
            "secret,Developer,Certified,h-1b,2024-03-20\n" * 3
            + ",Developer,Certified Withdrawn,H-1B,3/20/2024\n" * 4
            + ",Developer,Pending,H-1B,2024-03-20\n"
            + ",Developer,Withdrawn,E-3,2021-03-20\n" * 6
            + ",Other,Denied,E-3,2020-04-30\n"
        )
        self.assertEqual((data.no_key, data.quality.repeated), (12, 2))
        self.assertNotIn("secret", repr(data))
        items = search_cases(data, "VELO", "H-1B", "2024", 5)
        self.assertEqual(len(items), 1)
        row = items[0]
        self.assertEqual(
            (
                row.total,
                row.counts["CERTIFIED"],
                row.counts["CERTIFIED-WITHDRAWN"],
                row.counts["OTHER"],
            ),
            (6, 1, 4, 1),
        )
        self.assertEqual(search_cases(data, minimum=5)[0].total, 12)
        self.assertNotIn(
            "secret", docket_report(items, "raw", "", "", 5, data.quality, data.no_key)
        )

    def test_conflicting_cases(self):
        with self.assertRaises(InputError):
            read("X,Dev,Certified,,\nX,Dev,Denied,,\n")
        with self.assertRaises(InputError):
            case_counts(b"case_status,x\nCertified,y")

    def test_alias_minimum_sanitization(self):
        data = case_counts(
            (
                "SOC_NAME,CASE_STATUS\n" + "@Tester,Denied\n" * 6 + "Z,Other\n" * 4
            ).encode()
        )
        items = search_cases(data, minimum=5)
        csv = csvrows(case_csv(items, "가상", "", "", 5))
        self.assertEqual(len(csv), 1)
        self.assertEqual(csv[0]["직종"], "'@Tester")
        self.assertEqual(csv[0]["DENIED"], "6")

    def test_pages(self):
        data = case_counts(example("lca"))
        items = search_cases(data)
        body = docket_report(items, "가상", "", "", 10, data.quality, 0, 1, 2)
        self.assertIn(items[2].name, body)
        self.assertNotIn(items[0].name, body)
        self.assertIn("1,800건", body)


class Shipping(unittest.TestCase):
    def call(self, args):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return main(args)

    def test_no_overwrites(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "result"
            args = ["salary", "--output", str(path)]
            self.assertEqual(self.call(args + ["--job", "no such role"]), 2)
            self.assertFalse(path.exists())
            self.assertEqual(self.call(args), 0)
            self.assertTrue((path / "index.html").is_file())
            (path / "summary.csv").write_bytes(b"mine")
            self.assertEqual(self.call(args), 2)
            self.assertEqual((path / "summary.csv").read_bytes(), b"mine")

    def test_cli_lca(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "out"
            source = Path(d) / "input.csv"
            source.write_bytes(example("lca"))
            self.assertEqual(
                self.call(
                    [
                        "lca",
                        "--input",
                        str(source),
                        "--output",
                        str(path),
                        "--visa",
                        "H-1B",
                        "--search",
                        "eng",
                    ]
                ),
                0,
            )
            self.assertTrue(
                all(
                    "Engineer" in r["직종"]
                    for r in csvrows((path / "summary.csv").read_bytes())
                )
            )

    def test_bundles_only_configured_files(self):
        with tempfile.TemporaryDirectory() as d:
            pyz, app = build(Path(d))
            for path in [pyz, app]:
                with ZipFile(path) as z:
                    self.assertIsNone(z.testzip())
                    self.assertTrue(
                        all(
                            n == "pairy/"
                            or n.endswith(
                                (".py", ".css", ".txt", ".in", ".md", ".toml")
                            )
                            for n in z.namelist()
                        )
                    )
                    self.assertNotIn("finall.py", z.namelist())
            for mode in ("salary", "lca"):
                subprocess.run(
                    [sys.executable, "-I", str(pyz), mode, "--output", mode],
                    cwd=d,
                    capture_output=True,
                    check=True,
                )
                self.assertIn(
                    "가상 예시",
                    (Path(d) / mode / "index.html").read_text(encoding="utf8"),
                )


if __name__ == "__main__":
    unittest.main()
