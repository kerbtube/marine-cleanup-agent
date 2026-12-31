# 수거 작전 조율 에이전트 (v2.0 / V1.0 출시 후보)

국립부경대학교 동계 AI 에이전트 과정 103분반 3팀. 광안리의 가상 수거팀 3개와 사전 수거 계획을 대상으로 현장 문제를 받으면 수정 계획을 제안하고 담당자가 검토·승인하는 시제품이다.

> 현재 상태는 **V1.0 출시 후보(RC)**다. 오프라인 회귀 검증(106건, `expected failures=0`)과 단일 Python 환경 구성을 마쳤고, **Gemini 1회·기상청 1회 단건 실호출 검증을 통과**했다. **전체 12건 실호출 평가(`evaluate.py`)와 `.env`의 `KMA_NX`/`KMA_NY` 설정**은 배포 전 마무리 항목이다.

## 현황 (2026-12-31)

| 파일 | 담당 | 상태 |
|---|---|---|
| `agent.py` | 역할 1 | V1.0-rc: 위험 선행 확인, 도구 예산(8회), Python 독립 검증·재시도, 세션 격리, 원자적 승인 저장 완료 (실 Gemini 연동 미검증) |
| `rag.py`, `safety.py`, `evaluate.py` | 역할 2 | 초안 반영 + V0.6/V0.9 최소 보완(`rag.py` 검색 오류 구분, `evaluate.py` E01·E02·E03·E05 반영) |
| `app.py`, `weather.py` | 역할 3 | 제출본 반영 + V0.8 최소 보완(`app.py` 변경 비교표, 승인·반려·수정 요청, 실패 무효화, 수동 지침 조회) |
| `plan_tools.py`, `data/`, `docs/` | 역할 4 | 제출 코드·CSV 3개·지침/법령 문서 10개 배치 완료 |
| `test_cases.csv` | 전원, 역할 2 취합 | 시나리오 12건 (오프라인 파이프라인 회귀 완료, 실호출 평가 대기) |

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

`.env.example`을 `.env`로 복사해 로컬에서만 값을 채운다.

- `GEMINI_API_KEY`: Gemini API 키 (`agent.py`, `safety.py`, `rag.py` 공용)
- `GEMINI_MODEL` (선택): 조율 모델 오버라이드 (미설정 시 `safety.MODEL` 사용)
- `KMA_API_KEY`, `KMA_NX`, `KMA_NY`: 기상청 단기예보 API 키 및 격자 좌표 (광안리 해변 `zones.csv` 기준 공식 격자: `KMA_NX=99`, `KMA_NY=75`. 현재 로컬 `.env`에는 `KMA_NX`/`KMA_NY`가 비어 있어 미설정 시 `ok=False`를 반환함)
- `EVENT_DATE` (선택): 행사 기준 토요일(`YYYY-MM-DD`)

## 응답 상태와 승인 안전장치

- `proposal`: Python 독립 검증(`check_plan` + 요일별 결원·결근·마감·장비·기상 풍속)을 통과한 계획. 기존 계획과 같으면 `변경 없음`으로 안내하고 승인 버튼을 숨긴다.
- `stop_work`: 위험 신호 감지 또는 안전 판별 실패(`CHECK_FAILED`) 시 즉시 작업 중지를 제안한다. 계획 변경·승인 버튼이 차단되며, 필요 시 담당자가 **관련 안전 지침 조회** 버튼을 눌러 수동 조회할 수 있다(클릭 시에만 임베딩 API 호출).
- `need_info`: 판단에 필요한 정보가 부족할 때 추가 질문을 돌려준다.
- `handover`: 처리 불가능하거나 반복 실패·오류·예산 소진 시 담당자에게 인계한다.

승인(`apply_plan`)은 검증된 후보 레지스트리에 등록되어 있고, 같은 Streamlit 세션이며, 만료(30분) 전이고, 기준 `plan.csv`가 바뀌지 않았으며, 승인 직전 재검증을 통과한 경우에만 임시 파일 `fsync` + `os.replace`로 원자적 저장한다. LLM에는 `apply_plan`을 노출하지 않는다.

## 발표 시연 절차 (3장면)

1. **폐그물 + 인원 감소 (제안 및 승인 저장)**
   - 예시 `"폐그물 / 인원 감소"` 선택 후 **수정안 요청** 클릭.
   - 도구 기록(`모델 선택 도구 n/8회`)에서 `search_guideline` → `find_team` → `check_plan` 및 `최종 검증(자동)` 확인.
   - **변경 내용 비교** 표(A: 1팀→3팀, C: 3팀→1팀)와 근거 출처 확인 후 **승인** 클릭 → `data/plan.csv` 반영 확인.
2. **무대 트럭 + 일정 변경 (마감 검증 및 반려/수정 요청)**
   - 예시 `"무대 트럭 / 일정 변경"` 선택 후 요청.
   - 금요일 정오 마감 제약으로 A구역을 목요일로 이동한 제안 및 기상 예보 확인/미확인 경고 확인.
   - **수정 요청** 클릭 시 이전 승인 버튼이 사라지는지 또는 **반려** 클릭 시 `plan.csv`가 유지되는지 확인.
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
$env:MARINE_LIVE_TESTS = "1"
try { python -B -m unittest discover -s tests -p test_gemini.py -v }
finally { Remove-Item Env:MARINE_LIVE_TESTS }

$env:MARINE_LIVE_AGENT = "1"
try { python -B -m unittest discover -s tests -p test_sdk_contract.py -v }
finally { Remove-Item Env:MARINE_LIVE_AGENT }

# 실제 Gemini 12건 일괄 평가
python evaluate.py
python evaluate.py 요약
```

## 알려진 한계 및 미검증 사항

- **실호출 검증 범위**: Gemini 1회(`gemini-3.5-flash-lite`, 도구 선언 5종 수락 및 `find_team` 호출 유효)와 기상청 1회(광안리 `nx=99, ny=75` 메모리 주입, `2027-01-01` 금요일 `wind_ms=12.4`, `rain_prob=0`, `resultCode=00`) 단건 확인만 완료했다. `evaluate.py` 12건 실호출 평가와 `rag.py` 임베딩 실호출은 아직 미검증이다.
- **기상 지표 한계**: `weather.py`는 작업시간(09~18시) 예보 최대 풍속(`wind_ms`)과 강수확률(`rain_prob`)을 반환한다. 지침의 순간풍속(10m/s)·강수량(mm/h)과 다르므로 예보 풍속에 보수적으로 적용하고 경고를 표시한다.
- **자료 성격**: `docs/01~05`는 가상 지침이고 `docs/06~10`은 법령 발췌 자료다. 작업량과 팀 구성은 시연용 가정값이다.
- **사후 팀 확인 대상**: `E01~E05` 및 UI 결함 3건 해결을 위한 `rag.py`·`evaluate.py`·`app.py` 최소 수정 사항은 역할 2·3과 사후 확인을 권장한다.
