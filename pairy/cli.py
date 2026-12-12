"""인터넷 연결이나 Streamlit 없이 실행하는 페어리."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from . import VERSION
from .demo import example
from .inputs import InputError, case_counts, family_view, read_path, salary_rows
from .reports import case_csv, docket_report, page, salary_csv, salary_report
from .stats import Filters, compare_jobs, popular, search_cases


def parser():
    root = argparse.ArgumentParser(
        prog="pairy", description="페어리 · 로컬 직무 통계와 집계 보고서"
    )
    root.add_argument("--version", action="version", version=VERSION)
    sub = root.add_subparsers(dest="kind", required=True)
    pay = sub.add_parser("salary", help="USD 연봉 비교")
    case = sub.add_parser("lca", help="미국 노동조건신청 현황")
    for entry in (pay, case):
        entry.add_argument("--input", type=Path, help="UTF-8 CSV, 생략하면 가상 예시")
        entry.add_argument(
            "--output", type=Path, required=True, help="결과를 만들 새 폴더"
        )
        entry.add_argument(
            "--minimum", type=int, default=10, help="최소 표본 수, 5~1000"
        )
    pay.add_argument("--families", type=Path, help="원본 행과 일치하는 직군 CSV")
    pay.add_argument(
        "--job", action="append", help="직무 하나, 최대 5회. 미지정 시 표본 많은 3개"
    )
    pay.add_argument("--start", type=int, help="시작 연도")
    pay.add_argument("--end", type=int, help="끝 연도")
    pay.add_argument("--level", default="", help="경력 EN, MI, SE, EX")
    pay.add_argument("--country", default="", help="회사 소재지 코드")
    pay.add_argument("--remote", default="", help="근무 형태 0, 50, 100")
    pay.add_argument("--contract", default="", help="고용 형태 FT, PT, CT, FL")
    pay.add_argument("--size", default="", help="회사 규모 S, M, L")
    pay.add_argument("--unique", action="store_true", help="표준 열 반복 제외")
    case.add_argument("--search", default="", help="직종 이름 일부")
    case.add_argument("--visa", default="", help="신청 분류 예시 H-1B")
    case.add_argument("--year", default="", help="결정 연도")
    return root


def analyze(args):
    pay = args.kind == "salary"
    read = salary_rows if pay else case_counts
    data = (
        read_path(args.input, read)
        if args.input
        else read(example("pay" if pay else "lca"))
    )
    source = "가상 예시 · 실제 통계 아님" if data.quality.synthetic else "내 CSV"
    if pay:
        if args.families:
            if not args.input:
                raise InputError("직군 집계에는 원본 파일이 필요합니다.")
            data = family_view(data, read_path(args.families, read))
            source += " · 직군"
        first = min(r.year for r in data.rows) if args.start is None else args.start
        last = max(r.year for r in data.rows) if args.end is None else args.end
        f = Filters(
            first,
            last,
            args.level.upper(),
            args.country.upper(),
            args.remote,
            args.contract.upper(),
            args.size.upper(),
            args.unique,
            args.minimum,
        )
        names = popular(data, f)
        if not names:
            raise InputError("해당 조건에 맞는 기록이 없습니다.")
        jobs = (
            [v.replace("_", " ").strip() for v in args.job] if args.job else names[:3]
        )
        if any(j not in names for j in jobs):
            raise InputError(
                "해당 조건에 없는 직무가 있습니다. 이름과 필터를 확인하세요."
            )
        current = compare_jobs(data, f, jobs)
        if not any(j.current for j in current):
            raise InputError("모든 표본이 최소 건수에 미달합니다.")
        body = salary_report(current, source, f, data.quality)
        csv = salary_csv(current, source, f)
    else:
        visa = args.visa.strip().upper()
        items = search_cases(data, args.search, visa, args.year, args.minimum)
        if not items:
            raise InputError("조건과 최소 표본 기준을 충족하는 직종이 없습니다.")
        body = docket_report(
            items,
            source,
            visa,
            args.year,
            args.minimum,
            data.quality,
            data.no_key,
            per_page=len(items),
        )
        csv = case_csv(items, source, visa, args.year, args.minimum)
    return page(body), csv, data.quality


def save(target, document, rows):
    if target.exists() or target.is_symlink():
        raise InputError("결과 경로가 이미 존재합니다. 새 이름을 정하세요.")
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as tmp:
        temp = Path(tmp)
        (temp / "index.html").write_text(document, encoding="utf8")
        (temp / "summary.csv").write_bytes(rows)
        target.mkdir(mode=0o700)
        try:
            for item in temp.iterdir():
                with item.open("rb") as src, (target / item.name).open("xb") as dest:
                    shutil.copyfileobj(src, dest)
        except OSError as exc:
            raise InputError(
                "저장에 실패했습니다. 디스크 공간을 확인하고 다른 폴더를 사용하세요. 일부 파일이 남을 수 있습니다."
            ) from exc


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        document, rows, quality = analyze(args)
        save(args.output, document, rows)
    except InputError as exc:
        print(f"확인 필요 · {exc}", file=sys.stderr)
        return 2
    except OSError:
        print("파일 경로와 권한, 디스크 여유 공간을 확인하세요.", file=sys.stderr)
        return 2
    print(
        "가상 예시" if quality.synthetic else "내 CSV",
        f"· 총 {quality.total:,}행 · 오류 {quality.dropped:,}행 · 반복 {quality.repeated:,}행",
    )
    for note in quality.issues:
        print(note, file=sys.stderr)
    print("저장 완료 ·", args.output / "index.html", "·", args.output / "summary.csv")
    return 0
