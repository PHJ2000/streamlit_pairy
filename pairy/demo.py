"""설치 확인용 합성 자료. 실제 연봉이나 처리 추세를 반영하지 않는다."""

import csv
import io
import random


def example(kind):
    rng = random.Random(2200)
    buf = io.StringIO(newline="")
    out = csv.writer(buf)
    names = [
        "Systems Engineer",
        "Data Analyst",
        "Platform Engineer",
        "Research Scientist",
        "Data Engineer",
        "Product Designer",
    ]
    if kind == "pay":
        out.writerow(
            [
                "source_kind",
                "work_year",
                "experience_level",
                "employment_type",
                "job_title",
                "salary_in_usd",
                "remote_ratio",
                "company_location",
                "company_size",
            ]
        )
        for year in range(2022, 2026):
            for i, name in enumerate(names):
                for level, base in [
                    ("EN", 72000),
                    ("MI", 104000),
                    ("SE", 136000),
                    ("EX", 175000),
                ]:
                    for _ in range(36):
                        amount = (
                            int(
                                (
                                    base
                                    + rng.randint(-27000, 30000)
                                    + (year - 2022) * 1800
                                    + (i % 3) * 6100
                                )
                                / 100
                            )
                            * 100
                        )
                        row = [
                            "pairy-demo",
                            year,
                            level,
                            "FT",
                            name,
                            amount,
                            rng.choice((0, 50, 100)),
                            rng.choice(("US", "CA", "GB")),
                            rng.choice(("M", "L")),
                        ]
                        out.writerow(row)
                        if rng.random() < 0.12:
                            out.writerow(row)
    else:
        out.writerow(
            [
                "source_kind",
                "CASE_NUMBER",
                "SOC_TITLE",
                "DECISION_DATE",
                "VISA_CLASS",
                "CASE_STATUS",
            ]
        )
        for i in range(1800):
            status = rng.choice(
                [
                    "Certified",
                    "Certified",
                    "Certified",
                    "Certified-Withdrawn",
                    "Denied",
                    "Withdrawn",
                ]
            )
            out.writerow(
                [
                    "pairy-demo",
                    "EXAMPLE-" + str(i),
                    rng.choice(names),
                    f"202{rng.randint(2, 5)}-06-18",
                    rng.choice(["H-1B", "H-1B", "E-3 Australian"]),
                    status,
                ]
            )
    return buf.getvalue().encode("utf-8-sig")
