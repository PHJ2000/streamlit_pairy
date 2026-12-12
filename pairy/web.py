"""페어리의 로컬 Streamlit 화면."""

from __future__ import annotations

from collections import Counter
from decimal import Decimal
from pathlib import Path

import streamlit as st

from .demo import example
from .inputs import (
    EMPLOYMENT,
    LEVELS,
    MODES,
    SIZE,
    InputError,
    case_counts,
    family_view,
    read_path,
    salary_rows,
)
from .reports import (
    case_csv,
    docket_report,
    label,
    page,
    salary_csv,
    salary_report,
    style,
)
from .stats import Filters, compare_jobs, popular, search_cases

BASE = Path(__file__).resolve().parents[1]
DETAIL = BASE / "salary_data_total.csv"
FAMILY = BASE / "p_salary_data_total.csv"


def filter_select(title, values, labels, tag):
    choices = ["", *values]
    return st.sidebar.selectbox(
        title, choices, format_func=lambda code: label(code, labels), key=tag
    )


def downloads(markup, rows, stem):
    with st.container(horizontal=True):
        st.download_button(
            "보고서 HTML",
            page(markup).encode(),
            f"pairy-{stem}.html",
            "text/html",
            type="primary",
            on_click="ignore",
        )
        st.download_button(
            "집계 CSV", rows, f"pairy-{stem}.csv", "text/csv", on_click="ignore"
        )
        with st.popover("저장 범위"):
            st.write(
                "보고서에는 선택한 분류와 집계 결과가 들어갑니다. 개인 비교 금액과 백분위는 내려받는 파일에서 제외합니다."
            )
            st.write(
                "HTML은 브라우저에서 오프라인으로 열고 인쇄할 수 있습니다. 결과 파일을 다른 사람에게 보내기 전에 공개 범위를 확인하세요."
            )


def pay_screen(data, source, key, minimum):
    records = data.rows
    years = sorted({r.year for r in records})
    if len(years) == 1:
        start = end = years[0]
        st.sidebar.write(f"연도 · {start}")
    else:
        start, end = st.sidebar.select_slider(
            "연도", years, value=(years[0], years[-1]), key=key + "years"
        )
    level = filter_select(
        "경력", sorted({r.level for r in records}), LEVELS, key + "level"
    )
    locations = Counter(r.country for r in records)
    country = filter_select(
        "회사 소재지", [v for v, _ in locations.most_common()], {}, key + "country"
    )
    mode = filter_select(
        "근무 형태", sorted({r.remote for r in records}), MODES, key + "remote"
    )
    contract = filter_select(
        "고용 형태", sorted({r.contract for r in records}), EMPLOYMENT, key + "contract"
    )
    size = filter_select(
        "회사 규모", sorted({r.size for r in records}), SIZE, key + "size"
    )
    unique = st.sidebar.checkbox(
        "표준 열이 같은 행은 한 번만",
        key=key + "unique",
        help="다른 사람도 같은 조건과 급여를 받을 수 있습니다. 기본값은 반복 행을 모두 포함합니다.",
    )
    f = Filters(start, end, level, country, mode, contract, size, unique, minimum)
    choices = popular(data, f)
    if not choices:
        st.warning("이 필터에 맞는 기록이 없습니다. 조건을 하나씩 풀어 보세요.")
        return
    choice_key = key + "jobs"
    if choice_key in st.session_state:
        kept = [v for v in st.session_state[choice_key] if v in choices]
        if kept != st.session_state[choice_key]:
            st.session_state[choice_key] = kept or choices[:3]
    jobs = st.multiselect(
        "비교할 직무 · 최대 5개",
        choices,
        default=choices[:3],
        max_selections=5,
        key=choice_key,
    )
    if not jobs:
        st.info("한 개 이상의 직무를 선택하세요.")
        return
    with st.sidebar.expander("개인 비교액 · 선택 사항"):
        marker = st.number_input(
            "연간 USD",
            min_value=1,
            max_value=1_000_000_000,
            value=None,
            step=1000,
            key=key + "marker",
            placeholder="비교액 입력",
        )
        st.write(
            "표본에서 이 금액보다 작은 관측 수에 같은 값의 절반을 더한 비율입니다. 금액은 다운로드에 포함하지 않습니다."
        )
    groups = compare_jobs(data, f, jobs, Decimal(marker) if marker else None)
    if not any(g.current for g in groups):
        st.warning(
            "모든 직무의 표본이 설정한 최소 건수보다 작습니다. 기간을 넓히거나 조건을 줄이세요."
        )
        return
    downloads(
        salary_report(groups, source, f, data.quality),
        salary_csv(groups, source, f),
        "salary",
    )
    st.html(
        "<style>"
        + style()
        + "</style>"
        + salary_report(groups, source, f, data.quality, True)
    )
    with st.expander("반복 기록과 분석 기준"):
        st.write(
            "금액은 자료에 포함된 USD 환산 연봉입니다. 상여금, 세전·세후 구분, 근무 시간, 지역별 물가 등은 원자료에 없는 경우 반영되지 않습니다. 서로 다른 고용 형태를 비교할 때는 고용 형태 필터를 사용하세요."
        )
        st.write(
            "분위수는 정렬된 값 사이를 선형 보간합니다. 표준 열이 같은 행은 서로 다른 일자리일 가능성도 있어 기본 집계는 전체를 사용합니다. 직군 보기는 원래 직무에서 반복 여부를 판단합니다."
        )
        st.write(
            "희소한 집단은 표시하지 않습니다. 개인별 급여 예측이나 자동 의사결정에 이용하지 마세요."
        )


def lca_screen(data, source, key, minimum):
    visas = sorted({v for _, v, _, _ in data.counts})
    years = sorted({y for _, _, y, _ in data.counts}, reverse=True)
    visa = filter_select("신청 분류", visas, {}, key + "visa")
    year = filter_select("결정 연도", years, {}, key + "year")
    term = st.text_input(
        "직종 검색", max_chars=120, key=key + "term", placeholder="예시 · Data Analyst"
    )
    items = search_cases(data, term, visa, year, minimum)
    st.info(
        "미국 노동조건신청의 처리 현황을 집계합니다. 개인의 비자 발급 여부나 확률은 이 자료로 판단할 수 없습니다."
    )
    if not items:
        st.warning("표본 기준을 충족하는 직종이 없습니다. 검색어나 조건을 변경하세요.")
    else:
        n = max(1, (len(items) + 29) // 30)
        p = st.number_input("페이지", min_value=1, max_value=n, step=1) if n > 1 else 1
        summary = docket_report(
            items, source, visa, year, minimum, data.quality, data.no_key, p - 1
        )
        full = docket_report(
            items, source, visa, year, minimum, data.quality, data.no_key, 0, len(items)
        )
        downloads(full, case_csv(items, source, visa, year, minimum), "lca")
        st.html("<style>" + style() + "</style>" + summary)
    with st.expander("공식 자료와 해석", expanded=not bool(items)):
        st.write(
            "SOC_TITLE 또는 SOC_NAME과 CASE_STATUS를 사용합니다. H-1B 이외의 분류가 포함될 수 있습니다. 분류 열이 없으면 미제공으로 표시합니다. 신청 번호가 없으면 행별로 집계합니다."
        )
        st.markdown(
            "[미 노동부 자료 형식](https://www.dol.gov/sites/dolgov/files/ETA/oflc/pdfs/LCA_Record_Layout_FY2025_Q4.pdf) · [미 국무부 안내](https://travel.state.gov/content/travel/en/us-visas/employment/temporary-worker-visas.html)"
        )


def load_current(kind, source, upload):
    signature = (kind, source, upload.file_id if upload else None)
    session = st.session_state
    if session.get("signature") != signature:
        session.pop("sheet", None)
        session.pop("signature", None)
        if source == "내 CSV" and upload is None:
            return None
        decoder = salary_rows if kind == "pay" else case_counts
        with st.spinner("열과 관측 단위를 확인하고 있어요."):
            if source == "저장소 직무":
                sheet = read_path(DETAIL, decoder)
            elif source == "저장소 직군":
                sheet = family_view(
                    read_path(DETAIL, decoder), read_path(FAMILY, decoder)
                )
            elif source == "내 CSV":
                sheet = decoder(upload.getvalue())
            else:
                sheet = decoder(example(kind))
        session.revision = session.get("revision", 0) + 1
        session.signature = signature
        session.sheet = sheet
    return session.sheet


def main(start="pay"):
    st.set_page_config(
        page_title="페어리 · 직무 데이터", layout="wide", initial_sidebar_state="auto"
    )
    reset = st.session_state.get("reset", 0)
    st.sidebar.title("페어리")
    st.sidebar.write("직무 데이터 비교")
    kind = st.sidebar.radio(
        "분석 주제",
        ["pay", "lca"],
        index=int(start == "lca"),
        format_func={"pay": "연봉 비교", "lca": "미국 LCA 처리 현황"}.get,
        key=f"kind-{reset}",
    )
    sources = ["가상 예시", "내 CSV"]
    if kind == "pay" and DETAIL.is_file():
        sources.insert(0, "저장소 직무")
        if FAMILY.is_file():
            sources.insert(1, "저장소 직군")
    source = st.sidebar.selectbox("자료", sources, key=f"{kind}-source-{reset}")
    upload = (
        st.sidebar.file_uploader(
            "UTF-8 CSV", ["csv"], max_upload_size=128, key=f"file-{reset}-{kind}"
        )
        if source == "내 CSV"
        else None
    )
    st.sidebar.download_button(
        "가상 예시 양식",
        example(kind),
        f"pairy-{kind}-example.csv",
        "text/csv",
        on_click="ignore",
    )
    if st.sidebar.button("자료·필터 초기화"):
        for k in list(st.session_state):
            del st.session_state[k]
        st.session_state.reset = reset + 1
        st.rerun()
    try:
        data = load_current(kind, source, upload)
        if data is None:
            st.title("분석할 CSV를 선택하세요")
            st.write("사이드바에서 예시 양식을 내려받거나 파일을 선택할 수 있습니다.")
            st.write(
                "직접 식별할 수 있는 정보는 넣지 마세요. 현재 PC에서 집계하며 원본을 외부에 전송하지 않습니다."
            )
            return
        if data.quality.synthetic:
            source = "가상 예시 · 실제 통계 아님"
        elif source.startswith("저장소"):
            source = source + " · 보유 자료"
        key = f"{kind}-{reset}-{st.session_state.revision}-"
        if data.quality.dropped:
            with st.expander(f"{data.quality.dropped:,}행 제외 · 원인 확인"):
                for reason in data.quality.issues:
                    st.text(reason)
        minimum = st.sidebar.number_input(
            "최소 표본 수", min_value=5, max_value=1000, value=10, key=key + "minimum"
        )
        if kind == "pay":
            pay_screen(data, source, key, minimum)
        else:
            lca_screen(data, source, key, minimum)
        st.sidebar.divider()
        st.sidebar.write(
            "본인 기기에서만 사용하세요. 분석이 끝나면 터미널에서 Ctrl+C로 종료합니다."
        )
    except InputError as exc:
        st.error(str(exc))
    except OSError:
        st.error("데이터 파일을 읽을 수 없습니다. 경로와 읽기 권한을 확인하세요.")
