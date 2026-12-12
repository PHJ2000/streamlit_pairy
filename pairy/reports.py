"""연봉과 노동조건신청의 집계 결과만 내보낸다."""

from __future__ import annotations

import csv
import io
from decimal import Decimal
from html import escape
from importlib.resources import files

from .inputs import CASES, EMPLOYMENT, LEVELS, MODES, SIZE


def safe(value):
    if isinstance(value, str) and value.lstrip().startswith(
        ("=", "+", "-", "@", "＝", "＋", "－", "＠")
    ):
        return "'" + value
    return value


def csvfile(header, rows):
    s = io.StringIO(newline="")
    writer = csv.writer(s)
    writer.writerow(header)
    for row in rows:
        writer.writerow([safe(item) for item in row])
    return s.getvalue().encode("utf-8-sig")


def label(code, lookups):
    return lookups.get(code, code) if code else "전체"


def scope(f):
    return [
        f"{f.first}–{f.last}",
        label(f.level, LEVELS),
        f.country or "전체",
        label(f.remote, MODES),
        label(f.contract, EMPLOYMENT),
        label(f.size, SIZE),
        "표준 열 중복 제외" if f.unique else "모든 행",
        f.minimum,
    ]


def salary_csv(jobs, source, f):
    def rows():
        for job in jobs:
            items = [("조건 전체", "", job.current)]
            items.extend(("연도", year, s) for year, s in job.annual.items())
            items.extend(
                ("경력별 비교", label(k, LEVELS), v) for k, v in job.levels.items()
            )
            if not f.unique:
                items.append(("반복 제외 비교", "", job.unique))
            for title, group, s in items:
                if s is None:
                    continue
                context = scope(f)
                if title == "경력별 비교":
                    context[1] = group
                if title == "반복 제외 비교":
                    context[6] = "표준 열 중복 제외"
                yield [
                    source,
                    *context,
                    job.name,
                    title,
                    group,
                    s.n,
                    *[format(v, ".2f") for v in (s.low, s.median, s.high, s.average)],
                ]

    return csvfile(
        [
            "자료",
            "기간",
            "경력",
            "회사 소재지",
            "근무",
            "고용",
            "기업규모",
            "반복 처리",
            "최소 표본",
            "직무",
            "집계",
            "분류",
            "관측수",
            "P25_USD",
            "P50_USD",
            "P75_USD",
            "평균_USD",
        ],
        rows(),
    )


def case_csv(items, source, visa, year, minimum):
    return csvfile(
        [
            "자료",
            "신청 분류",
            "결정 연도",
            "최소 표본",
            "직종",
            "총건수",
            *CASES,
            "설명",
        ],
        (
            [
                source,
                visa or "전체",
                year or "전체",
                minimum,
                r.name,
                r.total,
                *[r.counts[k] for k in CASES],
                "노동조건신청 처리 상태 · 개인의 비자 발급 결과와 다름",
            ]
            for r in items
        ),
    )


def e(value):
    return escape(str(value), quote=True)


def money(value):
    return "$" + format(value, ",.0f")


def style():
    return files("pairy").joinpath("report.css").read_text(encoding="utf-8")


def table(headers, rows, caption):
    labels = "".join(f'<th scope="col">{e(t)}</th>' for t in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{e(v)}</td>" for v in row) + "</tr>" for row in rows
    )
    return f'<div class="pa-scroll" tabindex="0" role="region" aria-label="{e(caption)}"><table><thead><tr>{labels}</tr></thead><tbody>{body}</tbody></table></div>'


def rows_by(jobs, dimension):
    keys = sorted({k for job in jobs for k in getattr(job, dimension)})
    if dimension == "levels":
        keys = [k for k in [*LEVELS, "미제공"] if k in keys]
    if not keys:
        return ""

    def value(x):
        return f"{money(x.median)} · {x.n:,}건" if x else "—"

    rows = [
        [j.name, *[value(getattr(j, dimension).get(k)) for k in keys]] for j in jobs
    ]
    return table(
        ["직무", *[label(k, LEVELS) if dimension == "levels" else k for k in keys]],
        rows,
        "경력 또는 연도에 따른 중앙값",
    )


def meter(summary, maxv):
    a, b, c = [
        float(n / maxv * 100) for n in (summary.low, summary.median, summary.high)
    ]
    return f"""<div class="pa-bar" aria-hidden="true"><span style="left:{a:.4f}%;width:{c - a:.4f}%"></span><i style="left:{b:.4f}%"></i></div>"""


def banner(title, source, desc):
    return f'<header class="pa-title"><div class="pa-row"><span class="pa-tag">PAIRY</span><span>{e(source)}</span></div><h1>{e(title)}</h1><p>{e(desc)}</p></header>'


def salary_report(jobs, source, f, quality, show_marker=False):
    usable = [j.current for j in jobs if j.current]
    range_max = max((item.high for item in usable), default=Decimal(1))
    fields = scope(f)
    applied = [
        title + " " + v
        for title, v in zip(
            ["경력", "회사 위치", "근무", "고용", "규모"], fields[1:6], strict=True
        )
        if v != "전체"
    ]
    desc = " · ".join(
        [
            fields[0],
            *(applied or ["모든 경력과 근무 조건"]),
            fields[6],
            f"최소 {f.minimum}건",
        ]
    )
    head = banner("직무별 연봉 비교", source, desc)
    bars = []
    for j in jobs:
        if not j.current:
            bars.append(
                f'<div class="pa-entry"><b>{e(j.name)}</b><span>선택 조건의 표본 부족</span></div>'
            )
            continue
        v = j.current
        marker = ""
        if show_marker and j.marker is not None:
            marker = f'<span class="pa-rank">비교액 위치 {j.marker:.1f}백분위</span>'
        bars.append(f"""<div class="pa-entry">
          <div class="pa-desc"><b>{e(j.name)}</b><small>{v.n:,}건 &nbsp;·&nbsp; 평균 {money(v.average)}</small>{marker}</div>
          <div>{meter(v, range_max)}<div class="pa-row pa-label"><span>P25 &nbsp;{money(v.low)}</span><span>P75 &nbsp;{money(v.high)}</span></div></div>
          <div class="pa-right"><small>중앙값</small><strong>{money(v.median)}</strong></div></div>""")
    scope_text = f"파일 전체 {quality.total:,}행 · 제외 {quality.dropped:,}행 · 표준 열 반복 {quality.repeated:,}행"
    highlights = f"""<section class="pa-box">
    <div class="pa-row"><h2>연봉 분포</h2><span class="pa-usd">연간 USD</span></div>
    <p>가로 막대는 가운데 50% 구간이고 세로선은 중앙값입니다. 가로축은 $0부터 {money(range_max)}까지 공통입니다.</p>
    {"".join(bars)}
    <div class="pa-foot">{scope_text}</div></section>"""
    time = rows_by(jobs, "annual")
    by_year = (
        f'<section class="pa-box"><h2>연도별 중앙값</h2><p>선택한 경력과 고용 조건을 유지합니다. 물가 변동을 보정하지 않은 금액입니다.</p>{time}</section>'
        if time
        else ""
    )
    levels = rows_by(jobs, "levels")
    career = (
        f'<section class="pa-box"><h2>경력별 중앙값</h2><p>경력 필터만 풀고 같은 조건의 직무를 비교합니다. 개인의 경력에 따른 인상액을 추적하지 않습니다.</p>{levels}</section>'
        if levels
        else ""
    )
    duplicate = ""
    if not f.unique:
        sensitivity = table(
            ["직무", "전체 중앙값", "반복 제외 중앙값", "반복 제외 표본"],
            [
                [
                    j.name,
                    money(j.current.median) if j.current else "—",
                    money(j.unique.median) if j.unique else "—",
                    f"{j.unique.n:,}건" if j.unique else "—",
                ]
                for j in jobs
            ],
            "반복 기록 비교",
        )
        duplicate = f'<section class="pa-box"><h2>반복 기록을 한 번만 세면</h2><p>표준 열이 같은 관측도 서로 다른 일자리일 수 있습니다. 두 기준의 차이를 확인하세요.</p>{sensitivity}</section>'
    bottom = '<p class="pa-foot">— 표시는 기록이 없거나 설정한 최소 표본에 미달한 경우입니다. 기록된 연봉의 분포이며 개인 연봉 예측이나 보상 기준이 아닙니다.</p>'
    return f'<article class="pa">{head}{highlights}{by_year}{career}{duplicate}{bottom}</article>'


def docket_report(
    items, source, visa, year, minimum, quality, no_key, page=0, per_page=30
):
    span = items[page * per_page : (page + 1) * per_page]
    start = page * per_page + 1
    end = page * per_page + len(span)
    head = banner(
        "미국 노동조건신청 처리 현황",
        source,
        f"{visa or '전체 분류'} · {year or '전체 연도'} · 직종별 최소 {minimum}건",
    )
    total = sum(i.total for i in items)
    sums = {k: sum(i.counts[k] for i in items) for k in CASES}
    counts = "".join(
        f"<div><small>{e(title)}</small><strong>{sums[k]:,}</strong></div>"
        for k, title in CASES.items()
    )
    legend = "".join(
        f'<span class="pa-c{i}" style="width:{100 * sums[k] / max(total, 1):.5f}%"></span>'
        for i, k in enumerate(CASES)
    )
    overall = f'<section class="pa-box"><h2>{len(items):,}개 직종 · {total:,}건</h2><p>조회 조건과 표본 기준을 통과한 직종의 상태별 신청 건수입니다.</p><div class="pa-status">{counts}</div><div class="pa-track" aria-hidden="true">{legend}</div></section>'
    rows = table(
        ["직종", "합계", *CASES.values()],
        [[i.name, f"{i.total:,}", *[f"{i.counts[k]:,}" for k in CASES]] for i in span],
        "처리 상태 건수",
    )
    note = f"파일 전체 {quality.total:,}행 · 오류 {quality.dropped:,}행 · 신청 번호 중복 {quality.repeated:,}행 · 번호 미제공 {no_key:,}건"
    detail = f"""<section class="pa-box"><h2>직종별 기록</h2><p>{start if items else 0:,}–{end:,} / {len(items):,}개 직종</p>{rows}<p>{e(note)}</p></section>"""
    footer = "노동조건신청(LCA)의 인증 상태는 개인의 비자 발급 결과를 나타내지 않습니다. 인증 후 철회는 별도로 셉니다. 연도는 결정일의 달력 연도입니다."
    return f'<article class="pa">{head}{overall}{detail}<p class="pa-foot">{footer}</p></article>'


def page(content):
    return (
        '<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'"><title>페어리 · 데이터 리포트</title><style>body{margin:0;background:#f7f6f0;padding:25px 4%}'
        + style()
        + "</style></head><body><main>"
        + content
        + "</main></body></html>"
    )
