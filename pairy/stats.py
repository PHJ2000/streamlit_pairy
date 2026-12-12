"""비교 가능한 관측 집단과 최소 표본을 공유하는 기술 통계."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal
from statistics import mean

from .inputs import CASES, LEVELS, Cases, InputError, SalaryFile

MINIMUM = 5


@dataclass(frozen=True)
class Filters:
    first: int = 1900
    last: int = 2099
    level: str = ""
    country: str = ""
    remote: str = ""
    contract: str = ""
    size: str = ""
    unique: bool = False
    minimum: int = 10

    def __post_init__(self):
        if self.first > self.last or not 1900 <= self.first <= self.last <= 2099:
            raise InputError("연도 범위를 확인하세요.")
        if not MINIMUM <= self.minimum <= 1000:
            raise InputError("최소 표본은 5~1,000 사이입니다.")


@dataclass(frozen=True)
class Spread:
    n: int
    median: Decimal
    low: Decimal
    high: Decimal
    average: Decimal


def quartile(sorted_values, step):
    index, rem = divmod((len(sorted_values) - 1) * step, 4)
    lo = sorted_values[index]
    return lo if not rem else lo + (sorted_values[index + 1] - lo) * rem / 4


def spread(values, minimum=MINIMUM):
    if len(values) < max(minimum, MINIMUM):
        return None
    raw = sorted(values)
    return Spread(
        len(raw), quartile(raw, 2), quartile(raw, 1), quartile(raw, 3), mean(raw)
    )


def samples(data: SalaryFile, filters: Filters, *, all_levels=False):
    return [
        r
        for r in data.rows
        if (
            filters.first <= r.year <= filters.last
            and (not filters.unique or not r.duplicate)
            and (not filters.level or all_levels or r.level == filters.level)
            and (not filters.country or r.country == filters.country)
            and (not filters.contract or r.contract == filters.contract)
            and (not filters.size or r.size == filters.size)
            and (not filters.remote or r.remote == filters.remote)
        )
    ]


def popular(data, filters):
    return [k for k, _ in Counter(r.job for r in samples(data, filters)).most_common()]


@dataclass
class Job:
    name: str
    current: Spread | None
    repeated: int
    unique: Spread | None
    annual: dict[int, Spread | None]
    levels: dict[str, Spread | None]
    marker: Decimal | None


def percentile(values, value):
    if not values:
        return None
    below = sum(n < value for n in values)
    tied = sum(n == value for n in values)
    return (Decimal(below) + Decimal(tied) / 2) * 100 / len(values)


def compare_jobs(
    data: SalaryFile, filters: Filters, choices, marker: Decimal | None = None
):
    if len(choices) != len(set(choices)) or not 1 <= len(choices) <= 5:
        raise InputError("서로 다른 직무를 1~5개 선택하세요.")
    if marker is not None and (
        not marker.is_finite() or not 0 < marker <= 1_000_000_000
    ):
        raise InputError("비교 금액을 확인하세요.")
    chosen = set(choices)
    raw = defaultdict(list)
    levels = defaultdict(lambda: defaultdict(list))
    for record in samples(data, filters, all_levels=True):
        if record.job not in chosen:
            continue
        levels[record.job][record.level].append(record.usd)
        if not filters.level or record.level == filters.level:
            raw[record.job].append(record)
    result = []
    for name in choices:
        records = raw[name]
        by_year = defaultdict(list)
        for r in records:
            by_year[r.year].append(r.usd)
        values = [r.usd for r in records]
        summary = spread(values, filters.minimum)
        reduced = [r.usd for r in records if not r.duplicate]
        result.append(
            Job(
                name,
                summary,
                len(records) - len(reduced),
                spread(reduced, filters.minimum),
                {
                    year: spread(salaries, filters.minimum)
                    for year, salaries in sorted(by_year.items())
                },
                {
                    key: spread(levels[name][key], filters.minimum)
                    for key in [*LEVELS, "미제공"]
                    if key in levels[name]
                },
                percentile(values, marker) if marker is not None and summary else None,
            )
        )
    return result


@dataclass(frozen=True)
class Docket:
    name: str
    total: int
    counts: dict[str, int]


def search_cases(data: Cases, term="", visa="", year="", minimum=10):
    if not MINIMUM <= minimum <= 1000:
        raise InputError("최소 건수를 확인하세요.")
    groups = defaultdict(Counter)
    for (name, category, y, status), n in data.counts.items():
        if (visa and category != visa) or (year and year != y):
            continue
        if term.strip().casefold() not in name.casefold():
            continue
        groups[name][status] += n
    return sorted(
        [
            Docket(name, sum(c.values()), {key: c[key] for key in CASES})
            for name, c in groups.items()
            if sum(c.values()) >= minimum
        ],
        key=lambda r: (-r.total, r.name),
    )
