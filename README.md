# 페어리 · Pairy 1.0

데이터 직무의 연봉 분포와 미국 노동조건신청(LCA)의 처리 현황을 따로 살펴보는 한국어 도구입니다. 한 사람이 자기 컴퓨터에서 실행하도록 설계했습니다. CSV를 열어 비교 조건을 고른 다음, 브라우저로 읽을 수 있는 보고서와 표 계산용 집계표를 저장하세요. API 키와 클라우드 계정은 필요하지 않습니다.

## 첫 실행

웹 화면의 기준 환경은 Python 3.12입니다. 프로젝트 루트 또는 압축을 푼 폴더에서 실행하세요.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.address 127.0.0.1
```

Windows PowerShell에서는 활성화 대신 `.venv\Scripts\python.exe -m pip install -r requirements.txt`와 `.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1`을 사용해도 됩니다. 종료는 Ctrl+C입니다.

1. 사이드바에서 연봉 비교 또는 미국 LCA 처리 현황을 고릅니다. 작은 화면에서는 왼쪽 위에서 사이드바를 여세요.
2. 가상 예시로 시작해 보고 **가상 예시 양식**으로 파일 구조를 확인합니다. 모의 데이터에는 `source_kind=pairy-demo` 표시가 있습니다. 예시 행이 섞인 파일도 가상 자료로 표시합니다.
3. **내 CSV**로 바꾸고 실제 관측만 담은 파일을 엽니다. 오류 행이 있으면 상단의 줄 번호와 이유를 확인합니다. 파일을 교체하거나 초기화하면 이전 자료의 필터와 개인 비교액이 초기화됩니다.
4. **보고서 HTML**은 오프라인으로 읽고 인쇄할 수 있습니다. **집계 CSV**는 UTF-8 BOM을 포함합니다. LCA에서는 화면의 한 페이지가 아닌 검색 결과 전체를 받습니다.

소스 저장소에서는 `salary_data_total.csv`가 있을 때 직무 보기, `p_salary_data_total.csv`까지 있을 때 직군 보기가 추가됩니다. 두 파일은 같은 관측에 서로 다른 이름을 붙입니다. 합쳐서 두 배로 세지 않습니다. 직군 보기는 행 수, 주요 항목과 직무별 직군 대응이 맞아야 활성화됩니다. 별도 배포 파일에는 기존 자료가 없습니다.

## 연봉 읽기

직무를 최대 5개까지 선택합니다. 기간, 경력, 회사 소재지, 근무·고용 형태, 회사 규모로 범위를 좁힐 수 있습니다. 회사 소재지와 직원 거주지는 다를 수 있습니다.

| CSV 열 | 값과 해석 |
| --- | --- |
| `work_year` | 필수. 1900~2099 사이의 관측 연도 |
| `job_title` | 필수. 밑줄을 공백으로 읽습니다 |
| `salary_in_usd` | 필수. 원자료가 환산한 연간 미화 금액, 양수 10억 이하, 소수점 둘째 자리까지 |
| `experience_level` | 필수 열. EN 입문, MI 중급, SE 시니어, EX 임원. 빈 값은 미제공 |
| `company_location` | 회사 소재지 코드 |
| `employment_type` | FT 풀타임, PT 파트타임, CT 계약직, FL 프리랜스 |
| `remote_ratio` | 0 출근, 50 혼합, 100 원격 |
| `company_size` | S 소규모, M 중규모, L 대규모 |
| `salary`, `salary_currency`, `employee_residence` | 있는 경우 반복 기록 판별에만 사용 |

- 막대는 25~75백분위 구간이고 선은 중앙값입니다. 정렬 후 0부터 센 `(n−1) × p` 위치를 선형 보간합니다. 화면은 달러 단위, CSV는 소수점 둘째 자리로 반올림합니다. 경력별 표만 경력 필터를 풀어 인접한 집단을 비교합니다.
- 선택 사항인 개인 비교액은 더 작은 관측 수에 같은 금액의 절반을 더해 전체 표본 수로 나눈 위치를 보여 줍니다. 금액과 그 위치는 내보내기에서 빠집니다.
- 이 저장소의 2020~2024년 원본에는 42,002행과 155개 직무, 9개 직군이 있습니다. 위 표의 표준 열을 기준으로 31,909행이 반복됩니다. 서로 다른 사람의 기록이 같을 수도 있어 기본값은 전체를 셉니다. **표준 열이 같은 행은 한 번만**을 켜거나 아래 비교표를 확인하세요. 직군도 원래 직무의 반복 여부를 유지합니다.
- 표본 기준은 기본 10건이고 5~1,000건으로 바꿀 수 있습니다. 기준 미달인 급여 집단은 금액을 숨기고 집계 CSV에서 뺍니다. 선택 편향, 보고 시점, 급여 구성과 근무 시간 차이의 영향을 받습니다. 물가·환율을 다시 조정하지 않습니다. 개인의 미래 소득, 보상이나 채용 결정을 위한 예측값으로 쓰지 마세요.

## 미국 노동조건신청

[미 노동부 공개자료 형식](https://www.dol.gov/sites/dolgov/files/ETA/oflc/pdfs/LCA_Record_Layout_FY2025_Q4.pdf)에 따라 `SOC_TITLE` 또는 `SOC_NAME`과 `CASE_STATUS`를 담은 CSV를 준비합니다. Excel 자료는 필요한 열만 골라 UTF-8 CSV로 저장하세요. 직종별 최소 표본은 합계에 적용합니다. 상태별 건수는 작을 수 있습니다.

- `VISA_CLASS`와 `DECISION_DATE`가 있으면 분류와 결정 연도로 좁힐 수 있습니다. 결정일은 `YYYY-MM-DD` 또는 `M/D/YYYY`로 입력합니다. 회계연도와 달력 연도를 구분하세요.
- `CASE_NUMBER`가 같고 집계 항목이 같으면 한 번만 셉니다. 같은 번호의 연도, 분류, 직종 또는 상태가 충돌하면 계산을 중단합니다. 누적 공개본을 병합할 때는 최종 자료를 확인하세요. 번호가 없는 행은 각각 하나로 세고 건수를 알립니다.
- Certified, Certified-Withdrawn, Denied, Withdrawn과 그 밖의 상태를 분리해 셉니다. 노동조건신청의 인증은 개인의 비자 발급을 보장하지 않습니다. 절차는 [미 국무부 임시 취업 비자 안내](https://travel.state.gov/content/travel/en/us-visas/employment/temporary-worker-visas.html)를 참고하세요. 실제 LCA 파일은 포함하지 않습니다.

## 반복 작업과 배포

명령줄은 Python 3.11 이상 표준 라이브러리만 사용합니다. `--input`을 생략하면 합성 데이터를 씁니다. 출력 폴더는 매번 새 이름으로 지정하세요. `index.html`과 `summary.csv`가 생성됩니다.

```sh
python -m pairy salary --output sample
python -m pairy salary --input salary_data_total.csv --job "Data Scientist" --job "Data Engineer" --country US --level SE --start 2022 --minimum 20 --output comparison
python -m pairy salary --input salary_data_total.csv --families p_salary_data_total.csv --unique --output families
python -m pairy lca --input cases.csv --visa H-1B --search engineer --year 2024 --output occupations
python -m pairy salary --help
python test.py
python build.py
python dist/Pairy-1.0.0.pyz lca --output demo-lca
```

빌드하면 `dist/Pairy-1.0.0.pyz`와 `dist/Pairy-1.0.0-web.zip`이 생깁니다. Web ZIP에는 웹 화면과 소스, 고정 의존성 목록, 검사 코드가 있습니다. Streamlit이 없으면 웹 검사 2건만 건너뜁니다. 기존 그림, 폰트, 원본 CSV, 노트북, 자체 설정을 담지 않습니다. 원자료와 서체 등 제3자 자산을 상업적으로 사용하거나 재배포하기 전에 권리를 따로 확인하세요.

## 운영 범위와 이전 버전

- 파일 한도는 128 MiB, 60만 행, 300열입니다. 너무 큰 파일은 필요한 열만 내보내세요. 기간을 나눠 따로 계산한 중앙값이나 비율을 평균 내어 전체 통계를 만들 수는 없습니다.
- 업로드는 로컬 Streamlit 프로세스의 세션 메모리에서 처리합니다. 원본을 분석 서비스에 보내지 않습니다. 공용 서버나 외부 인터페이스에 노출하지 마세요. 최소 표본 제한으로 익명성이 보장되지는 않습니다. 개인 식별 정보를 제거하고 집계 결과를 공유하기 전에도 범위를 점검하세요.
- 옛 `streamlit.py`는 설치된 라이브러리 이름을 가려 `app.py`로 통합했습니다. 소스 저장소에서 `finall.py`, `Salary_info.py`, `end_point_to_streamlit.py`, `job_visa.py` 경로도 새 화면으로 연결됩니다. 원격 예측 및 인증서 검증을 끄던 코드는 제거했습니다. 옛 버전에서 사용한 서비스 키가 있다면 발급처에서 폐기하고 사용 기록을 확인하세요.

## 라이선스

이 프로젝트는 MIT 라이선스를 따릅니다.
