"""CSV를 필요한 항목만 남기는 레코드로 읽는다."""

from __future__ import annotations

import csv
import hashlib
import io
import re
import unicodedata
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import lru_cache

LIMIT = 128 * 1024 * 1024
LIMIT_ROWS = 600000
LEVELS = {"EN": "입문", "MI": "중급", "SE": "시니어", "EX": "임원"}
EMPLOYMENT = {"FT": "풀타임", "PT": "파트타임", "CT": "계약직", "FL": "프리랜스"}
MODES = {"0": "출근", "50": "혼합", "100": "원격"}
SIZE = {"S": "소규모", "M": "중규모", "L": "대규모"}
CASES = {
    "CERTIFIED": "인증",
    "CERTIFIED-WITHDRAWN": "인증 후 철회",
    "DENIED": "거부",
    "WITHDRAWN": "철회",
    "OTHER": "기타",
}
NO_VALUE = "미제공"


class InputError(ValueError):
    """화면에서 원본 행을 노출하지 않는 사용자 안내."""


@dataclass(slots=True, frozen=True)
class Salary:
    job: str
    year: int
    usd: Decimal
    level: str
    contract: str
    country: str
    remote: str
    size: str
    duplicate: bool


@dataclass(frozen=True)
class Quality:
    total: int
    dropped: int
    repeated: int
    issues: tuple[str, ...]
    synthetic: bool


@dataclass
class SalaryFile:
    rows: list[Salary]
    quality: Quality


@dataclass
class Cases:
    # (직종, 비자 분류, 결정 연도, 처리 상태)별 건수. 개별 식별자는 보관하지 않는다.
    counts: Counter
    quality: Quality
    no_key: int


def clean(s: str, required=True, limit=160):
    value = unicodedata.normalize("NFC", s.strip())
    if (
        (required and not value)
        or len(value) > limit
        or any(unicodedata.category(ch) in {"Cc", "Cf", "Cs"} for ch in value)
    ):
        raise InputError("필수 항목 또는 문자열 형식")
    return value


def header(s):
    return re.sub(r"[\s-]+", "_", s.strip().lower())


def table(
    raw: bytes, columns: tuple[str, ...], *, occupation=False
) -> Iterator[tuple[int, dict[str, str]]]:
    if len(raw) > LIMIT or not raw or b"\0" in raw:
        raise InputError("128 MiB 이하의 UTF-8 CSV 파일을 선택하세요.")
    with io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8-sig", newline="") as handle:

        def safe_lines():
            while line := handle.readline(65537):
                if len(line) > 65536 or line.count(",") > 900:
                    raise InputError("한 줄이 너무 깁니다. 필요한 열만 내보내세요.")
                yield line

        try:
            reader = csv.reader(safe_lines(), strict=True)
            keys = [header(s) for s in next(reader, [])]
            if len(set(keys)) != len(keys) or len(keys) > 300:
                raise InputError("열 이름이 중복되거나 300개를 넘습니다.")
            missing = [k for k in columns if k not in keys]
            if occupation and not {"soc_title", "soc_name"} & set(keys):
                missing.append("soc_title 또는 soc_name")
            if missing:
                raise InputError("필수 열을 확인하세요 · " + ", ".join(missing))
            for i, row in enumerate(reader, 1):
                if i > LIMIT_ROWS:
                    raise InputError(
                        "60만 행을 넘었습니다. 파일을 기간별로 나눠 주세요."
                    )
                if not row:
                    continue
                if len(row) != len(keys):
                    yield reader.line_num, {}
                    continue
                yield reader.line_num, dict(zip(keys, map(str.strip, row), strict=True))
        except UnicodeError as e:
            raise InputError("파일을 UTF-8 CSV로 저장하세요.") from e
        except csv.Error as e:
            raise InputError("CSV 인용 부호와 열 구분을 확인하세요.") from e


def code(value, allowed):
    value = value.upper()
    if not value:
        return NO_VALUE
    if value not in allowed:
        raise InputError("분류 코드 오류")
    return value


def fingerprint(*parts):
    raw = "\0".join(str(value) for value in parts)
    return hashlib.sha256(raw.encode()).digest()


def salary_rows(data: bytes) -> SalaryFile:
    records = []
    seen = set()
    jobs = set()
    issues = []
    total = dropped = repeated = 0
    synthetic = False
    for line, row in table(
        data, ("work_year", "job_title", "salary_in_usd", "experience_level")
    ):
        total += 1
        try:
            if not row:
                raise InputError("열 개수")
            if row.get("source_kind") == "pairy-demo":
                synthetic = True
            job = clean(row["job_title"]).replace("_", " ").strip()
            if not job:
                raise InputError("직무명 누락")
            year = row["work_year"]
            if not re.fullmatch(r"(?:19|20)\d{2}", year, re.ASCII):
                raise InputError("연도 형식")
            usd = row["salary_in_usd"]
            if not re.fullmatch(
                r"(?:\d{1,10}|\d{1,3}(?:,\d{3}){1,3})(?:\.\d{1,2})?", usd, re.ASCII
            ):
                raise InputError("USD 연봉 형식")
            price = Decimal(usd.replace(",", ""))
            if not 0 < price <= 1_000_000_000:
                raise InputError("USD 금액 범위")
            level = code(row["experience_level"], LEVELS)
            remote = code(row.get("remote_ratio", "").removesuffix(".0"), MODES)
            contract = code(row.get("employment_type", ""), EMPLOYMENT)
            country = (
                clean(row.get("company_location", ""), False, 50).upper() or NO_VALUE
            )
            size = code(row.get("company_size", ""), SIZE)
            # 원본의 표준 열만 사용하며 이름이나 이메일 등 임의 열은 무시한다.
            marker = fingerprint(
                job,
                year,
                level,
                contract,
                price.normalize(),
                country,
                remote,
                size,
                row.get("salary", ""),
                row.get("salary_currency", ""),
                row.get("employee_residence", ""),
            )
            duplicate = marker in seen
            if duplicate:
                repeated += 1
            seen.add(marker)
            records.append(
                Salary(
                    job,
                    int(year),
                    price,
                    level,
                    contract,
                    country,
                    remote,
                    size,
                    duplicate,
                )
            )
            jobs.add(job)
        except InputError as e:
            if len(issues) < 5:
                issues.append(f"{line}줄 · {e}")
            dropped += 1
        if len(jobs) > 5000:
            raise InputError("직무명 종류가 너무 많습니다. 직무명 열을 확인하세요.")
    if not records:
        raise InputError("분석할 연봉 기록이 없습니다. " + " / ".join(issues[:2]))
    return SalaryFile(
        records, Quality(total, dropped, repeated, tuple(issues), synthetic)
    )


@lru_cache(maxsize=1024)
def decision_year(value: str) -> str:
    if not value:
        return NO_VALUE
    day = value.split("T")[0].split(" ")[0]
    try:
        if re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", day):
            month, d, y = [int(x) for x in day.split("/")]
            return str(date(y, month, d).year)
        return str(date.fromisoformat(day).year)
    except ValueError as e:
        raise InputError("결정일 형식") from e


def case_counts(data: bytes) -> Cases:
    seen = {}
    counts = Counter()
    occupations = set()
    issues = []
    total = dropped = repeated = missing = 0
    synthetic = False
    for line, row in table(data, ("case_status",), occupation=True):
        total += 1
        try:
            if not row:
                raise InputError("열 개수")
            if row.get("source_kind") == "pairy-demo":
                synthetic = True
            name = clean(row.get("soc_title", "") or row.get("soc_name", ""), limit=240)
            group = clean(row.get("visa_class", ""), False, 70).upper() or NO_VALUE
            year = decision_year(row.get("decision_date", ""))
            status = clean(row["case_status"], limit=64).upper()
            status = re.sub(r"[-_\s]+", "-", status)
            if status not in CASES:
                status = "OTHER"
            key = (name, group, year, status)
            case_id = clean(row.get("case_number", ""), False, 100)
        except InputError as exc:
            dropped += 1
            if len(issues) < 5:
                issues.append(f"{line}줄 · {exc}")
            continue
        if case_id:
            digest = fingerprint(case_id)
            if digest in seen:
                if seen[digest] != key:
                    raise InputError(
                        f"{line}줄 · 한 신청 번호에 서로 다른 결정일 연도, 상태 또는 분류가 있습니다. 최종 기록만 남겨 주세요."
                    )
                repeated += 1
                continue
            seen[digest] = key
        else:
            missing += 1
        counts[key] += 1
        occupations.add(name)
        if len(occupations) > 10000 or len(counts) > 150000:
            raise InputError(
                "직종 또는 분류가 너무 많습니다. 공개 자료의 열 구성을 확인하세요."
            )
    if not counts:
        raise InputError("읽을 수 있는 신청 기록이 없습니다. " + " / ".join(issues[:2]))
    return Cases(
        counts, Quality(total, dropped, repeated, tuple(issues), synthetic), missing
    )


def read_path(path, reader):
    if path.stat().st_size > LIMIT:
        raise InputError("128 MiB 이하의 CSV를 사용하세요.")
    with path.open("rb") as f:
        return reader(f.read(LIMIT + 1))


def family_view(detail: SalaryFile, grouped: SalaryFile) -> SalaryFile:
    """저장소의 같은 순서인 두 파일을 합산 없이 직군명으로 투영한다."""
    from dataclasses import replace

    message = "직무 원본과 직군 파일의 행이 맞지 않습니다. 직무 원본만 사용하세요."
    if (
        detail.quality.dropped
        or grouped.quality.dropped
        or len(detail.rows) != len(grouped.rows)
    ):
        raise InputError(message)
    mapping = {}
    out = []
    for item, family in zip(detail.rows, grouped.rows, strict=True):
        if item != replace(family, job=item.job, duplicate=item.duplicate):
            raise InputError(message)
        if mapping.setdefault(item.job, family.job) != family.job:
            raise InputError(message)
        out.append(replace(item, job=family.job))
    return SalaryFile(out, detail.quality)
