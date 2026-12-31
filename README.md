# 수거 작전 조율 에이전트 (`v1.4.2`)

국립부경대학교 동계 AI 에이전트 과정 103분반 3팀. 광안리의 가상 수거팀 3개와 사전 수거 계획을 대상으로 현장 문제를 받으면 수정 계획을 제안하고 담당자가 검토·승인하는 시제품이다.

> 현재 상태는 **`v1.4.2`**다. 오프라인 회귀 검증 **117건(`OK, skipped=3, expected failures=0`)**, `evaluate.py 계산` **10/10**, 단일 Python 환경 통합, **Gemini 1회·기상청 1회 단건 실호출 확인**을 마쳤다. 배포 전 마무리 항목은 **`.env`의 `KMA_NX`/`KMA_NY` 설정, `rag.py` 임베딩 실호출, `evaluate.py` 12건 전체 실호출 평가**다.

## 현황 (2026-12-31)

| 파일 | 담당 | 상태 |
|---|---|---|
| `agent.py` | 역할 1 | V0.5~V1.0 기능 구현, 엣지 케이스 9건 보완, `v1.4.1` 코드 스멜 정리·Google/YARU 독스트링 정비, `v1.4.2` 팀 저장소 단독 투입 호환 보강(구역 중복·누락·미등록 팀 직접 검증, 재검토 중 오류 안내), Gemini·기상청 단건(각 1회) 실호출 확인 완료 |
| `rag.py`, `evaluate.py` | 역할 2 | 초안 반영 + 최소 보완(`rag.py` 검색 오류 `"error"` 구분·손상 캐시 재계산, `evaluate.py` E01·E02·E03·E05 반영) |
| `safety.py` | 역할 2 | 원본 그대로 유지 |
| `app.py` | 역할 3 | 제출본 반영 + 최소 보완(변경 비교표, 승인·반려·수정 요청·수정 요청 취소, 실패 무효화, 수동 안전 지침 조회) |
| `weather.py` | 역할 3 | 원본 그대로 유지 (단건 실호출 확인 완료) |
| `plan_tools.py`, `data/`, `docs/` | 역할 4 | 원본 그대로 유지 (CSV 3개·지침/법령 문서 10개) |
| `test_cases.csv`, `역할2_사용법.md` | 전원, 역할 2 취합 | 시나리오 12건 (오프라인 파이프라인 회귀 통과, 실호출 평가 대기) |

## 이 압축파일 활용 방법

### 방식 A. 압축 해제 후 바로 실행·개발 재개

1. `Marine-Cleanup-Agent-v1.4.2/` 폴더에서 단일 Python 환경을 준비하고 의존성을 설치한다.
2. `.env.example`을 `.env`로 복사해 로컬에서만 키를 채운다.
3. 아래 오프라인 회귀 명령으로 기준선(`10/10`, `116건 OK`)을 확인한 뒤 작업을 이어 간다.

### 방식 B. 기존 팀원 작업본에 선택 병합

- **역할 1 핵심 교체 파일**: `agent.py`, `requirements.txt` (공용 함수 시그니처 7종·반환 6키·상태 4종이 동일하므로 기존 저장소에 `agent.py`만 단독 교체해도 연결된다.)
- **통합 검증으로 최소 보완된 파일 3종**:
  - `rag.py`: 검색 예외 시 `"error"` 키 반환(E04), 손상된 `embeddings.json` 자동 재계산.
  - `evaluate.py`: `DEADLINE`(E01), `CHECK_FAILED` 판별 실패 분리(E02), `stop_work` 시 지침 검색 분리(E03), `KEEP_PLAN`(E05) 반영.
  - `app.py`: 변경 비교표, 승인·반려·수정 요청·수정 요청 취소, 실패 시 이전 후보 무효화, `stop_work` 수동 안전 지침 조회. (별도 수정 중인 `app.py`가 있으면 덮어쓰지 않고 아래 **필수 연동 4규칙**만 맞춘다.)
- **원본 유지 파일**: `plan_tools.py`, `safety.py`, `weather.py`, `data/*`, `docs/*`, `test_cases.csv`, `역할2_사용법.md`.

## 팀원 및 팀원 측 AI 에이전트 인계 가이드

### 1. 먼저 읽을 문서와 기준선 확인

1. `README.md` → `DEVELOPMENT.md` 순서로 읽는다.
2. 유료 API 호출 없이 아래 명령으로 현재 오프라인 기준선을 먼저 확인한다.

```powershell
conda activate langgraph
python -B evaluate.py 계산
$env:GEMINI_API_KEY='offline-invalid-key'; $env:KMA_API_KEY='offline-invalid-key'
python -B -m unittest discover -s tests -v
```

기대 결과: `10개 중 10개 맞음`, `Ran 117 tests ... OK (skipped=3)`.

### 2. 변경하지 말아야 할 팀 공용 계약

- **공용 함수 7개 시그니처**:
  - `check_danger(message)`
  - `search_guideline(question)`
  - `find_team(equipment, day)`
  - `check_plan(plan, workers=None)`
  - `get_weather(day)`
  - `run_agent(message, history)`
  - `apply_plan(new_plan)`
- **`run_agent` 반환 6키**: `status`, `message`, `new_plan`, `evidence`, `tool_log`, `history`
- **상태 4종**: `proposal`, `stop_work`, `need_info`, `handover`
- **안전·예산 원칙**: 새 입력마다 위험 확인 선행, 사건당 모델 선택 도구 예산 8회, 담당자 승인 전 `data/plan.csv` 변경 금지, LLM에 `apply_plan` 미노출.

### 3. 역할별 남은 작업

- **역할 2 (수아님 — 발표자료·GitHub 정리)**:
  - `rag.py`·`evaluate.py` 최소 보완분을 확인·병합한다.
  - 발표자료의 V0.4.1 화면(`"아직 없는 기능: 승인 버튼과 plan.csv 저장"`)을 현재 구현된 검증·변경 비교표·원자적 승인 저장 기준으로 갱신한다.
  - 필요 시 별도 허가 후 `python -B evaluate.py` 12건 실호출 평가를 실행한다.
- **역할 3 (유진님 — `app.py` 실사용자 화면 보완)**:
  - 내부 도구 과정(`tool_log`)을 화면에서 생략하거나 기본 접힘으로 단순화할 때도 `agent.py` 반환 6키는 그대로 둔다.
  - **필수 연동 4규칙**:
    1. `result["history"]`를 변형 없이 다음 `run_agent(message, history)`에 전달한다(`_marine_meta` 보존).
    2. 기존 계획과 수정안이 같으면(`same_plan(current, new_plan)`) `"승인"` 버튼을 숨긴다.
    3. `"수정 요청"` 입력 중이거나 새 요청이 실패한 직후에는 이전 제안의 `"승인"` 버튼을 비활성화한다.
    4. `apply_plan(new_plan)`이 `{"ok": False, "message": "..."}`를 반환할 때 `message`를 화면에 표시한다.
  - `tests/test_review_ui.py`는 버튼 라벨 `"수정안 요청"`, `"승인"`, `"반려"`, `"수정 요청"`, `"수정 요청 취소"`, `"새 요청으로 초기화"`를 검사한다.
- **역할 4 (재민님 — 제출 서류 초안)**:
  - `README.md`와 `DEVELOPMENT.md`의 설계 원칙, E01~E05 해결 내역, 오프라인 회귀 116건 및 단건 실호출 결과, 한계 사항을 초안에 반영한다.

### 4. 에이전트 기능 확장 재개 순서 (`DEVELOPMENT.md` 상세 명세 참조)

1. **`V1.0` 실환경 마무리**: 로컬 `.env`에 `KMA_NX=99`, `KMA_NY=75` 설정, `python rag.py "엉킨 폐그물"`로 `embeddings.json` 사전 생성 확인, 허가 후 `python -B evaluate.py` 12건 실호출 평가.
2. **`V1.2` 위험 중단 지침 자동 첨부**: 실제 위험(`stop_work`) 시 계획 LLM 호출 없이 `search_guideline` 1회 best-effort 근거 첨부(`agent.py` 단독 약 15줄, `CHECK_FAILED`는 호출 제외).
3. **`V1.4` 초기 계획 생성 순환**: `data/plan.csv` 미존재 또는 헤더만 있는 빈 파일에서 `① 초기 계획 생성 → 최초 승인 저장` 지원(`agent.py` 중심 약 25줄, 손상 CSV 덮어쓰기 차단 포함).
4. **선택 안정화(코드 미반영)**: 발표·시연 먹통 및 외부 장애 대비책 6종(`DEVELOPMENT.md` 설계안 참조) 중 필요한 항목만 선택 적용한다.

## 단일 환경 설치 및 실행

```powershell
conda activate langgraph
python -m pip install -r requirements.txt

# 개별 점검 (오프라인)
python plan_tools.py
python evaluate.py 계산
python rag.py

# 전체 오프라인 회귀 테스트 (유료 API 호출 방지용 가짜 키 사용)
$env:GEMINI_API_KEY='offline-invalid-key'; $env:KMA_API_KEY='offline-invalid-key'
python -B -m unittest discover -s tests -v

# 화면 실행
python -m streamlit run app.py
```

### `.env` 환경변수 설정 (커밋·공유 금지)

`.env.example`을 `.env`로 복사해 로컬에서만 값을 채운다. 이 압축파일에는 `.env`가 포함되지 않는다.

- `GEMINI_API_KEY`: Gemini API 키 (`agent.py`, `safety.py`, `rag.py` 공용)
- `GEMINI_MODEL` (선택): 조율 모델 오버라이드 (미설정 시 `safety.MODEL` 사용)
- `KMA_API_KEY`, `KMA_NX`, `KMA_NY`: 기상청 단기예보 API 키 및 격자 좌표 (광안리 해변 `zones.csv` 기준 공식 격자: `KMA_NX=99`, `KMA_NY=75`. 미설정 시 `ok=False`를 반환함)
- `EVENT_DATE` (선택): 행사 기준 토요일(`YYYY-MM-DD`)

## 응답 상태와 승인 안전장치

- `proposal`: Python 검증(`check_plan` + 요일별 결원·결근·마감·장비·기상 풍속)을 통과한 계획. 기존 계획과 같으면 `변경 없음`으로 안내하고 승인 버튼을 숨긴다.
- `stop_work`: 위험 신호 감지 또는 안전 판별 실패(`CHECK_FAILED`) 시 즉시 작업 중지를 제안한다. 계획 변경·승인 버튼이 차단되며, 필요 시 담당자가 **관련 안전 지침 조회** 버튼으로 수동 조회할 수 있다(클릭 시에만 임베딩 API 호출).
- `need_info`: 판단에 필요한 정보가 부족할 때 추가 질문을 돌려준다.
- `handover`: 처리 불가능하거나 반복 실패·오류·예산 소진 시 담당자에게 인계한다.

승인(`apply_plan`)은 현재 Python 프로세스 메모리 레지스트리에 등록되어 있고, 같은 Streamlit 세션이며, 만료(30분) 전이고, 기준 `plan.csv`가 바뀌지 않았으며, 승인 직전 재검증을 통과한 경우에만 임시 파일 `fsync` + `os.replace`로 교체 저장한다. 스레드 잠금(`_LOCK`)은 단일 Python 프로세스 내부 경쟁만 직렬화한다.

## 발표 시연 절차 (3장면)

1. **폐그물 + 인원 감소 (제안 및 승인 저장)**
   - 예시 `"폐그물 / 인원 감소"` 선택 후 **수정안 요청** 클릭.
   - 도구 기록(`모델 선택 도구 n/8회`)에서 `search_guideline` → `find_team` → `check_plan` 및 `최종 검증(자동)` 확인.
   - **변경 내용 비교** 표(A: 1팀→3팀, C: 3팀→1팀)와 근거 출처 확인 후 **승인** 클릭 → `data/plan.csv` 반영 확인.
2. **무대 트럭 + 일정 변경 (마감 검증 및 반려/수정 요청)**
   - 예시 `"무대 트럭 / 일정 변경"` 선택 후 요청.
   - 금요일 정오 마감 제약으로 A구역을 목요일로 이동한 제안 및 기상 예보 확인/미확인 경고 확인.
   - **수정 요청** 클릭 시 이전 승인 버튼이 사라지는지(및 **수정 요청 취소** 복귀), 또는 **반려** 클릭 시 `plan.csv`가 유지되는지 확인.
3. **정체 모를 통 (위험 즉시 중단)**
   - 예시 `"정체 모를 통 / 위험"` 선택 후 요청.
   - 계획 LLM 호출 없이 즉시 `stop_work` 반환 및 승인 버튼 차단 확인.
   - 필요 시 **관련 안전 지침 조회** 버튼으로 지침 확인.

### 시연 후 `data/plan.csv` 원복

시연 중 승인 저장으로 바뀐 `data/plan.csv`는 담당자가 직접 원복한다.

```powershell
git checkout -- data/plan.csv
```

## 유료 실호출 검증 명령 (별도 허가 후 실행)

```powershell
Remove-Item Env:GEMINI_API_KEY, Env:KMA_API_KEY -ErrorAction SilentlyContinue

$env:MARINE_LIVE_TESTS = "1"
try { python -B -m unittest discover -s tests -p test_gemini.py -v }
finally { Remove-Item Env:MARINE_LIVE_TESTS }

$env:MARINE_LIVE_AGENT = "1"
try { python -B -m unittest discover -s tests -p test_sdk_contract.py -v }
finally { Remove-Item Env:MARINE_LIVE_AGENT }

# 실제 Gemini 12건 일괄 평가
python -B evaluate.py
python -B evaluate.py 요약
```

## 알려진 한계 및 미검증 사항

- **실호출 검증 범위**: Gemini 1회(`gemini-3.5-flash-lite`, 도구 선언 5종 수락 및 `find_team` 호출 유효)와 기상청 1회(광안리 `nx=99, ny=75` 메모리 주입, `2027-01-01` 금요일 `wind_ms=12.4`, `rain_prob=0`, `resultCode=00`) 단건 확인만 완료했다. `evaluate.py` 12건 실호출 평가, `rag.py` 임베딩 실호출, `safety.ask_gemini` 실호출, 브라우저 수동 E2E는 아직 미검증이다.
- **기상 지표 한계**: `weather.py`는 작업시간(09~18시) 예보 최대 풍속(`wind_ms`)과 강수확률(`rain_prob`)을 반환한다. 지침의 순간풍속(10m/s)·강수량(mm/h)과 다르므로 예보 풍속에 보수적으로 적용하고 경고를 표시한다.
- **자료 성격**: `docs/01~05`는 가상 지침이고 `docs/06~10`은 법령 발췌 자료다. 작업량과 팀 구성은 시연용 가정값이다.
- **미반영 대비책**: 발표·시연 먹통 및 외부 장애 대비책 6종은 `DEVELOPMENT.md`에 설계안으로만 정리했으며 아직 코드에 반영하지 않았다.
