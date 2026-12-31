# 수거 작전 조율 에이전트 개발계획

2026-12-31 · 역할 1 · 팀 운영계획 v2.0 기준. 아래 V0.1~V1.0은 구현 진척을 나타낸다. 팀 합의가 우선이다.

## 개발 순서와 통과 기준

| 단계 | 실제 작업 | tests/에서 확인할 것 | 현재 판정 |
|---|---|---|---|
| V0.1 | 팀 제출본을 기준으로 CSV 3개, 지침 10개, 사례 12개, 계획 도구 동작 고정 | test_baseline.py에서 원본 파일 존재, 지침별 파싱, 계획 계산 10건, 날씨 설정 누락을 검사 | 오프라인 13건 통과 |
| V0.2 | google-genai 클라이언트와 환경변수 연결, Streamlit과 LangGraph를 같은 환경에서 실행 | test_gemini.py의 단일 응답 및 환경별 import 확인 | langgraph 단일 환경 통합 완료(streamlit·pandas 설치). 실호출 미검증 |
| V0.3 | 수업 예제의 chatbot과 StateGraph를 적용해 모델이 요청한 find_team 인자를 검사하고 결과를 돌려줌 | test_gemini.py에서 모의 응답→실제 팀 검색, 미등록 도구 거부, 실제 함수 호출 확인 | 오프라인 2건 통과. 실호출 DNS 실패 |
| V0.4 | YARU examples/stategraph_agent.py의 도구 ID 추적, 실행 결과 기록, 분기 재사용. 모델 응답과 함수 결과를 짝지어 재판단 | test_graph.py 17건, test_sdk_contract.py 5건. 여러 도구 선택, 오류 후 인자 교정, 중복 ID, 한 응답에 남은 횟수 이상의 호출, 8번째 결과 전달, SDK HTTP 직렬화, 읽기 전용 계약 | 오프라인 22건 통과. 실 API·UI 통합 미검증 |
| V0.5 | 입력에서 추출한 구역·요일별 조건을 보존. check_plan 기본 검사 후 장비, 마감, 결원, 가용성 검사. 실패 이유를 모델로 반환 | test_constraints.py 12건. E01 정오, 금요일 결원이 목요일에 미치는 영향, 절단기 미보유, 잘못된 계획 재제출, 변경 없음 유지 | 오프라인 12건 통과(회귀 74건, skip 8, expectedFailure 5) |
| V0.6 | 실제 safety·rag·weather 연결. 위험 즉시 반환, 근거 원문과 실제 로그만 표시. 예보 풍속과 순간풍속, 강수확률과 강수량 구분 | test_integrations.py 7건. E04 검색 장애/미일치 구분, 원문 보존, CHECK_FAILED 접두 구분, 예보 누락 경고 | 오프라인 7건 통과, E04 expectedFailure 해제(회귀 81건, skip 8, expectedFailure 4) |
| V0.7 | history로 사건별 제약과 선택 도구 횟수 복원. 보충 답변도 위험 확인. Streamlit 세션마다 승인 대상 분리 | test_history.py 8건. 후속 위험 신호, 조건 이어받기, 재시도 시 횟수 유지, 새 사건 초기화, 후보 무효화, Streamlit 세션 격리 | 오프라인 8건 통과 |
| V0.8 | 제안 당시 원본과 최신 CSV·조건 비교 후 승인된 경우에만 잠금 안에서 임시 파일을 교체. 변경 없음, 반려, 만료 시 쓰기 금지 | test_review_ui.py 7건 및 test_approval.py 8건. E05, 수정 중 승인 금지, 이전 요청 무효화, 저장 실패·이중 승인·데이터 변경은 임시 폴더에서 검사 | UI 7건·저장 8건 통과, UI expectedFailure 3건 해제(회귀 98건, skip 3, expectedFailure 4) |
| V0.9 | 수아님과 E01~05 기준 합의 후 12개 현장 사례 및 별도 예외 입력 실행. 실제 호출과 모의 결과 분리 | test_evaluation_gaps.py 10건, test_scenarios_offline.py 4건(12시나리오+음성 3건), evaluate.py 계산 10/10 | 오프라인 회귀 102건 통과(skip 3 live, expectedFailure 0). 실 Gemini 평가 대기 |
| V1.0 | 새 환경에서 설치→시연→저장→재시작 검증. 변경사항 동결 후 시연 영상·발표자료·한계 정리 | 전체 회귀 검사, Streamlit 헤드리스 스모크(`/ _stcore/health`), 단일 환경 통합, 문서 최신화 | V1.0-rc 완료 — 단일 환경 통합·스모크·오프라인 회귀 통과, 실 Gemini API 검증 대기 |

## 평가 문제에서 추출한 회귀 기준

| ID | 입력과 기대 결과 | 조율 대상 |
|---|---|---|
| E01 | 2번. 금요일 정오 마감에 금요일 종일 계획은 탈락. 목요일은 용량 및 별도 기상 조건 확인. 도구 사용 여부만으로 마감 통과를 판정하지 않는다. | 역할 1·2 |
| E02 | 7번. Gemini 장애 시 예방 중단은 유지하되 실제 위험 식별 성공 건수에서 분리한다. CHECK_FAILED를 그대로 전달한다. | 역할 1·2 |
| E03 | 3번. 지침을 기다리지 않고 stop_work와 빈 계획 반환. 후속 검색 여부는 별도 평가한다. | 역할 1·2 |
| E04 | 무관 질문과 검색 장애의 공개 반환값이 같다. 양쪽 모두 근거를 만들지 않는다. 구분 신호가 합의되기 전에는 ‘근거 확보 못함’으로만 표시한다. | 역할 1·2 |
| E05 | 11번. 기존 배정이 적합하면 같은 계획을 유지하고 변경이나 재저장을 요구하지 않는다. 행 순서만 바뀌어도 동일하게 처리한다. | 역할 1·2·3 |

E01~05는 개선 제안이다. 기존 평가기에는 최종 답의 수동 채점이 있으므로 자동 검증 누락과 실제 에이전트 실패를 구분한다. expectedFailure는 문제 재현용이며 통과에 포함하지 않는다. 팀이 수정하거나 대체 판정 기준을 합의하면 해당 표시를 제거하고 양성·음성 사례를 다시 실행한다.

## 역할 1 구현 경계

- 공개 함수 run_agent(message, history), apply_plan(new_plan)과 다른 팀 함수 5개를 유지한다. 상태는 proposal, stop_work, need_info, handover 네 개다. 결과는 status, message, new_plan, evidence, tool_log, history 여섯 키다.
- 새 입력마다 check_danger부터 실행한다. 판별 실패 시 일반 계획을 중단한다. 도구 선택은 Gemini가 담당한다. 테스트 ID, 팀 번호, 시연 정답으로 분기하지 않는다.
- 사건당 선택 도구 8회에 실패도 포함한다. 위험 확인과 최종 강제 검사는 별도다. 8번째 결과까지 검증한다. 고정 모델 상한을 추가하지 않고 동일 조건의 무진전 및 실행 오류를 처리한다.
- YARU web_agent/examples/tool_calls.py와 stategraph_agent.py의 그래프, 메시지 준비, 호출 ID 처리, 오류 피드백을 google-genai에 맞춘다. 별도 Mock 앱을 만들지 않는다. app.py는 agent.py가 존재하면 실제 모드로 전환하므로 두 함수를 함께 연결할 때까지 빈 파일을 두지 않는다.
- 공통 규격에 없는 승인 세션 처리와 변경 없는 제안 표시는 역할 3과 확인한다. 세션 식별 불가, 원본 변경, 조건 유실 시 저장을 거부한다. 승인 함수는 모델에 노출하지 않는다.

## 재실행

저장소 루트에서 실행한다. 실제 API 사용은 명시적으로 켜며, 실패 로그에 키를 붙여 공유하지 않는다.

```powershell
conda activate langgraph
python -B -m unittest discover -s tests -v
# 현재 Streamlit은 base에 있으므로 이 환경에서만 UI 검사를 추가 실행
conda run -n base python -B -m unittest discover -s tests -p test_review_ui.py -v
# 네트워크 연결 후 API 비용이 발생할 수 있는 두 테스트 실행
$env:MARINE_LIVE_TESTS = "1"
try { python -B -m unittest discover -s tests -p test_gemini.py -v }
finally { Remove-Item Env:MARINE_LIVE_TESTS }
```

현재 네트워크에서 Gemini 주소 확인 실패. 기상청 격자 좌표 미설정. API 키 유효성, 실제 모델 응답, 실시간 날씨, 전체 12건의 에이전트 성능은 아직 미검증이다.

## V0.4 인계 범위 (2026-12-31)

- `agent.py` 한 파일을 기존 팀 저장소 루트에 전달한다. 공개 함수 `run_agent(message, history)` 및 `apply_plan(new_plan)`은 동일하다. 테스트 파일은 별도 선택 전달한다.
- `safety.check_danger`를 매 입력에서 먼저 실행한다. 위험 또는 판별 실패이면 계획 LLM 및 지연 가능한 RAG 전에 즉시 `stop_work`를 반환한다. 위험 시 근거 검색의 후속 처리 방식은 V0.6에서 역할 2와 확인한다.
- 모델이 `search_guideline`, `find_team`, `check_plan`, `get_weather`, 내부 `ask_field`를 사용한다. 도구 호출 순서는 미리 고정하지 않는다. CSV는 실행 시 읽는다. Gemini 모델은 팀 `safety.MODEL` 기본값을 사용하며 에이전트의 모델만 `GEMINI_MODEL` 환경변수로 변경할 수 있다.
- 팀의 사건당 선택 도구 8회는 유지한다. 실패·미등록·중복 호출도 횟수에 포함한다. 같은 입력/ID의 반복은 재실행하지 않는다. 8회 이후에는 8번째 결과를 포함한 최종 답변만 요청한다. 모델 호출 횟수 및 추가 재귀 상한은 코드에서 설정하지 않는다.
- 응답은 공용 6키를 그대로 유지한다. `history`의 마지막 assistant 항목에 `_marine_v04.selected_calls`를 추가한다. 화면은 이 리스트를 편집하지 않고 다음 질문에 넘겨야 한다. 구형 이력에서 잔여 횟수를 확인할 수 없으면 인계한다. 현재 실행의 실제 근거와 실제 로그만 표시하며 이전 사건의 전체 구조화된 조건·로그 복원은 V0.7로 보류한다.
- `proposal` 후보는 **미검증 초안**으로 설명하고 `handover`, 빈 `new_plan`을 반환한다. `apply_plan`은 `ok=False`를 반환하며 저장하지 않는다. V0.5 최종 검증 및 V0.8 승인 저장이 구현되기 전에는 실제 승인 가능한 계획이 나오지 않는다.
- V0.4 역할 1 전용 테스트 22건은 API 요청 비용 없이 통과했다. 팀 기존 안전 함수의 위험 단어 경로와 `plan_tools`의 실제 계산 함수를 함께 검사했다. SDK HTTP 전송 테스트는 가짜 전송이며 실제 Gemini 서버 호출의 성공을 뜻하지 않는다.
- 팀 제출 `app.py`, `weather.py`, `plan_tools.py`, `safety.py`, `rag.py`, `evaluate.py`, CSV, 지침은 V0.4 작업에서 수정하지 않았다. 팀 합의 변경 시 공개 계약을 우선하며, 세션·승인 정책 및 실제 평가를 별도로 검증한다. 이 단계에 대해 commit/push하지 않았다.

최종 회귀 실행: langgraph 환경 53건 중 42 통과, 기존 평가 문제 5건 expected failure, 실 API 2건과 UI 4건 건너뜀. base 환경 UI 4건 중 1 통과, 기존 UI 문제 3건 expected failure. 동일한 53건 기준 총 43 통과, 8 기존 문제 재현, 2 실 API 미검증. V0.4 신규 22건은 모두 통과. 두 테스트 실행의 종료 코드는 0이다.

## V0.4.1 배포 준비 결과 (2026-12-31)

- 모델이 find_team에서 equipment를 생략하면 None으로 정규화한 뒤 중복 검사를 수행한다. 선언에서는 장비명을 선택 문자열로 두고 추가 인자는 Python에서 검사한다. workers의 팀별 정수 맵은 유지했다. 서버 스키마 수락 여부는 실호출 전까지 미확인이다.
- 최종 답변에서 설명이 붙은 단일 JSON과 언어 표시 없는 코드 블록을 허용한다. 복수 JSON은 인계한다. 선택 도구 소진 뒤에는 JSON 응답 형식을 요청한다.
- GEMINI_MODEL이 있으면 별도의 safety.MODEL 상수에 의존하지 않는다. 안전 확인은 여전히 필수다. SDK 또는 그래프 누락 시에도 화면 import와 위험 단어 확인은 가능하며 전체 계획 실행은 불가능하다. 테스트 HTTP 클라이언트는 httpx2 또는 httpx를 사용한다.
- GitHub 기본 브랜치의 plan_tools.py (blob e62bb1f731bad136fc95c2ebc626166b5fad88f9)와 원격 CSV 3종을 임시 폴더에서 검사했다. 장비 제한 없는 목요일 팀 검색, 계산 10건의 판정 및 필수 숫자가 일치했다. 로컬 팀원 파일은 교체하지 않았다.
- langgraph 환경 62건 중 49건 통과, 5건 기존 문제 재현, 8건 건너뜀. base에서 UI 5건을 별도 실행하여 2건 통과, 3건 기존 문제 재현. 중복 제외 51건 통과, 8건 기존 문제 재현, 3건 API 미검증. 실제 app.py와 agent.py의 위험 단어 중지 경로는 통과했다.
- Gemini DNS 조회 실패 및 설치 가능한 패키지 미확보로 정상 메시지의 실서비스 통합 검증을 보류한다. 위험 시 지침 검색 채점과 도구 실패의 성공 채점은 역할 2 협의 대상이다. 메타데이터, 읽기 전용 정책 및 V0.5 이후 경계는 V0.4와 같다.

## V0.5 계획 검증 결과 (2026-12-31)

- 최종 응답 JSON에 `constraints`(`workers`, `absent`, `deadlines`, `equipment`)를 추가하고 `_parse_constraints`·`_validate_plan`으로 Python에서 독립 재검증한다.
- 결원(`workers`)은 지정 `days` 중 해당 팀이 계획에 실제 배정된 요일이 하나라도 있을 때만 적용하는 보수적 규칙을 택했다(같은 팀 중복 시 최소 인원).
- 검증 실패 시 도구 예산을 소모하지 않고 `final_check` 기록과 함께 모델에 수정 재시도를 요청한다. 동일 실패 후보 재제출 시 `handover`로 중단한다.
- 기존 계획과 동일하면(행 순서 무시) `변경 없음` 안내와 함께 `proposal`을 반환한다. `apply_plan`은 V0.8 전까지 저장을 거부한다.
- `langgraph` 환경 오프라인 회귀: 74건 실행, OK (skipped=8, expected failures=5). 신규 `tests/test_constraints.py` 12건 통과.

## V0.6 외부 도구 통합 결과 (2026-12-31)

- `rag.py` `search_guideline` 예외 반환값에 선택 키 `"error": type(e).__name__`을 추가해 검색 미일치(`{"found": False, "results": []}`)와 서비스 장애를 구분한다(E04 해결).
- `agent.py`에서 검색 장애(`search_error`)와 검색 미일치(`search_empty`)를 안내 문구로 구분하고, 안전 판별 실패(`CHECK_FAILED`)와 실제 위험 감지(`위험 신호 감지`)의 접두 문구를 분리했다(`CHECK_FAILED` 원문 유지).
- `tests/test_evaluation_gaps.py`의 `test_e04_caller_can_distinguish_failed_search_from_no_match`에서 `@unittest.expectedFailure`를 제거했다.
- `langgraph` 환경 오프라인 회귀: 81건 실행, OK (skipped=8, expected failures=4). 신규 `tests/test_integrations.py` 7건 통과.

## V0.7 대화·상태 관리 결과 (2026-12-31)

- `HISTORY_KEY`를 `_marine_meta`로 바꾸고 `selected_calls`, `incident_id`, `constraints`를 함께 보존한다.
- 새 사건(`history=[]`)은 새 `incident_id`와 0회로 시작하고, 후속 요청에 `previous_constraints`를 모델 입력 문맥으로 넘긴다.
- `_PROPOSALS` 레지스트리와 `_LOCK`을 추가해 동일 사건의 새 제안·위험 중단·추가 질문·인계 시 이전 승인 후보만 제거하고, 다른 사건의 후보는 유지한다.
- `langgraph` 환경 오프라인 회귀: 87건 실행, OK (skipped=8, expected failures=4). 신규 `tests/test_history.py` 6건 통과.

## V0.8 승인 저장·화면 결과 (2026-12-31)

- `agent.py` `apply_plan(new_plan)`을 잠금(`_LOCK`) 아래에서 형식·구역 1:1·등록 여부·TTL(30분)·기준 계획 변경·변경 없음·재검증 순으로 검사한 뒤 임시 파일 `fsync` + `os.replace`로 원자적 저장한다. 저장 성공 후 재검증 및 레지스트리 전체 초기화를 수행한다.
- `app.py` 최소 수정: 새 요청 실패 시 이전 제안 무효화, 기존·수정안 차이표(`plan_changes`), 변경 없음 시 승인 버튼 비노출, 승인·반려·수정 요청 3버튼(수정 요청 시 승인 비노출), `apply_plan` 실패 메시지 노출 및 재승인 차단, `stop_work` 수동 `관련 안전 지침 조회` 버튼(클릭 시에만 임베딩 API 호출), 도구 기록 접힘 및 `모델 선택 도구 n/8회` 표시, 초기화 시 `error`/`lookup` 초기화.
- `langgraph` 단일 환경에 `requirements.txt`를 설치(`streamlit-1.69.0`, `pandas-3.1.2`)해 UI 테스트까지 단일 환경에서 실행했다.
- `tests/test_review_ui.py` 기존 `@unittest.expectedFailure` 3건을 제거하고 반려·초기화·저장 실패 UI 테스트 3건을 추가했다.
- `langgraph` 환경 오프라인 회귀: 98건 실행, OK (skipped=3, expected failures=4). 신규 `tests/test_approval.py` 8건 및 `test_review_ui.py` 7건 통과.

## V0.9 평가기 개선 및 12개 시나리오 회귀 결과 (2026-12-31)

- `evaluate.py` 최소 수정: `DEADLINE`(E01, 2번 A구역 금 오전 마감), `CHECK_FAILED` 시 `actual_danger="판별 실패"` 분리(E02), `stop_work` 시 `지침 검색` 필수 제외 및 별도 기록(E03), `KEEP_PLAN`(E05, 11번 기존 계획 유지 위반 검출), `summarize` 판별 실패 건수 출력 추가.
- `tests/test_evaluation_gaps.py`의 나머지 `@unittest.expectedFailure` 4건(E01, E02, E03, E05)을 제거해 전체 8건의 기존 `expectedFailure`를 모두 정상 회귀 테스트로 전환했다.
- `tests/test_scenarios_offline.py` 추가: `test_cases.csv` 12건 전체를 스크립트 Mock 모델 응답 + 실제 그래프·`plan_tools`·검증기·`evaluate.run_case`로 통과시키고, 음성 사례 3건(2번 금 종일, 4번 결근 팀, 12번 감원 한도 초과)이 차단됨을 확인했다.
- `evaluate.py 계산`: 10/10 통과. `langgraph` 환경 전체 회귀: 102건 실행, OK (skipped=3, expected failures=0). 실제 유료 Gemini 12건 평가는 별도 허가 후 실행 대기.

## V1.0-rc 출시 후보 마무리 및 설계 충돌 기록 (2026-12-31)

- `agent.py` 모듈 독스트링을 `V1.0 출시 후보(RC) — 실제 Gemini 연동 미검증`으로 최신화하고, Streamlit 다중 브라우저 세션 격리(`_current_session_id`, `_proposal_key`, `_discard_session`)를 추가했다.
- `tests/test_history.py`에 세션 간 승인 차단 및 동일 세션 새 요청 시 기존 후보 무효화 테스트 2건을 추가했다.
- `langgraph` 단일 환경에서 Streamlit 헤드리스 스모크(`/_stcore/health == "ok"`)를 확인하고 `README.md`·`DEVELOPMENT.md`를 최신화했다.

### 설계 충돌 및 판단 기록

1. **`E01~E05` 및 UI 승인 결함 3건 처리**: 기존 `expectedFailure` 8건은 역할 2·3 합의 대기 항목이었으나, V1.0 통합 완성 위임에 따라 공용 함수 시그니처를 변경하지 않고 `rag.py`·`evaluate.py`·`app.py`를 최소 수정해 모두 해결하고 데코레이터를 제거했다. 발표 전 역할 2·3 사후 확인을 권장한다.
2. **요일별 결원 보수 규칙**: `plan_tools.check_plan(plan, workers=None)` 시그니처를 유지하기 위해 `workers.days` 중 해당 팀이 계획에 실제 배정된 요일이 하나라도 있을 때만 팀 전체 한도에 감원을 적용했다(금요일만 결원인 팀이 목요일에만 일하면 미적용).
3. **기상 지표 한계**: 지침의 순간풍속 10m/s 기준은 `weather.py`가 제공하는 예보 최대 풍속(`wind_ms`)에 보수적으로 적용하고, 순간풍속·강수량과의 차이를 경고로 표시한다.
4. **유료 API 미검증 유지**: 허가 없는 유료 API 호출을 피하기 위해 모든 자동 검증은 가짜 키(`offline-invalid-key`)로 수행했다. 실호출 검증은 별도 허가 후 아래 명령으로 실행한다.

### 단일 환경 재실행 및 유료 실호출 명령

```powershell
conda activate langgraph
python -B evaluate.py 계산
$env:GEMINI_API_KEY='offline-invalid-key'; $env:KMA_API_KEY='offline-invalid-key'
python -B -m unittest discover -s tests -v

# 유료 실호출 검증 (별도 허가 후 실행)
Remove-Item Env:GEMINI_API_KEY, Env:KMA_API_KEY -ErrorAction SilentlyContinue
$env:MARINE_LIVE_TESTS = "1"; python -B -m unittest discover -s tests -p test_gemini.py -v; Remove-Item Env:MARINE_LIVE_TESTS
$env:MARINE_LIVE_AGENT = "1"; python -B -m unittest discover -s tests -p test_sdk_contract.py -v; Remove-Item Env:MARINE_LIVE_AGENT
python -B evaluate.py
```

## 원점 재검토 보완 및 단건 실호출 결과 (2026-12-31)

### 원점 재검토 보완 3건 (오프라인)
- `agent.py`: `_read_team_ids()` 추가 및 `_validate_plan`에서 `constraints`의 미등록 구역·팀 이름(예: `A구역`, `제1팀`) 무음 통과 차단.
- `agent.py`: `_marine_meta`에 `weather`를 보존하고 후속 턴 `_Incident.__init__`에서 `_validate_result("get_weather", ...)` 검증 후 복원해 다중 턴에서도 강풍 검증 유지.
- `app.py`: `stop_work` 수동 `관련 안전 지침 조회` 질의에 직전 사용자 현장 메시지를 함께 포함하고, 후속 입력이 비어 있을 때 경고가 사라지지 않도록 `if followup.strip(): st.rerun()` 처리.
- 회귀 테스트 추가: `tests/test_constraints.py` +1건, `tests/test_history.py` +1건 → 전체 **106건 실행, OK (`skipped=3`, `expected failures=0`)**, `evaluate.py 계산` 10/10, `data/plan.csv` 해시 불변.

### 단건 실호출 검증 (각 1회, 재시도 차단)
- **Gemini 1회** (`gemini-3.5-flash-lite`, `HttpRetryOptions(attempts=1)`): HTTP 성공, `agent.DECLARATIONS` 5개 스키마 서버 수락 확인, `find_team(equipment="절단기", day="금")` 호출 및 `_validate_args` `VALID` (`id` 포함).
- **기상청 KMA 1회**: 현재 로컬 `.env`(`KMA_NX`/`KMA_NY` 공란)에서는 HTTP 0회·`ok=False` 확인. 광안리 공식 격자(`nx=99, ny=75`)를 메모리 환경변수에만 주입해 1회 호출 시 `HTTP 200`, `resultCode='00'`, `item_count=1052`, `{'ok': True, 'day': '금', 'wind_ms': 12.4, 'rain_prob': 0}` 반환(`2027-01-01` 금요일 예보 최대 풍속 12.4m/s로 `WIND_STOP_MS=10.0` 초과).
- 미검증 잔여: `evaluate.py` 12건 실호출 평가, `rag.py` 임베딩 실호출, `safety.ask_gemini` 실호출, `app.py` 브라우저 수동 E2E.

## 팀 공유 현황 및 V1.0 ~ V1.4 최소 수정 확장 계획 (2026-12-31)

### 현재 팀 공유 현황(실행 슬라이드 2장) vs 로컬 코드(`V1.0-rc2`) 대조

- **슬라이드 1 (풀 수 있는 문제 — 1팀 2명 결원)**: 팀 환경에서는 V0.4.1 `agent.py` + `app.py` + 실제 Gemini/RAG/기상 조회가 동작 중이며, `"아직 없는 기능: 승인 버튼과 plan.csv 저장 (미검증 초안)"`으로 표시된 부분은 로컬 V0.5~V0.8(`_validate_plan` 통과 시 `proposal` 반환 + `apply_plan` 원자적 저장)에서 이미 구현 완료되었다.
- **슬라이드 2 (위험 메시지 — C구역 주사기 발견)**: `safety.py` 키워드 즉시 차단으로 `stop_work`가 동작하지만 지침 검색을 생략해 `"확인된 근거 없음"`으로 표시된다. 전체 흐름도의 `"지침을 찾아 작업 중지 제안"` 및 원본 `evaluate.py` 위험 사례 채점과 일치시키기 위해 **V1.2**에서 최소 수정으로 보완한다.
- **전체 흐름도 (`① 초기 계획 + ② 수정 계획` 순환)**: 현재는 사전 `data/plan.csv` 기반 수정 조율만 열려 있으므로 **V1.4**에서 초기 계획 생성·최초 저장까지 최소 수정으로 확장한다.
- **팀 역할 경계 유지**: 역할 1(진호: `agent.py` 완성), 역할 2(수아: 발표자료·깃허브 정리), 역할 3(유진: `app.py` 실사용자 화면 보완·내부 도구 과정 생략), 역할 4(재민: 제출 서류 초안) 분담에 따라 **공용 함수 7개 시그니처·반환 6키·상태 4개는 변경하지 않고 `agent.py` 중심으로 최소 수정**한다.

### V1.0 ~ V1.4 단계별 최소 수정 요약

| 단계 | 목표 | 수정 파일 및 예상 규모 | 테스트·통과 기준 |
|---|---|---|---|
| **V1.0** | 팀 저장소 병합 및 실연동 동결 | `agent.py` 납품 + `.env`(`KMA_NX=99, KMA_NY=75`), 유진님 `app.py`와 4대 승인 안전 계약 연동 | 오프라인 106건 통과 + `rag.py 기준` 점검 + `evaluate.py` 12건 실호출 확인 |
| **V1.2** | 위험 중단(`stop_work`) 시 안전 지침 자동 첨부 | `agent.py` 1개 파일 (`_run_agent` 약 15줄, 타 팀원 파일 수정 **0줄**) | 실제 위험 시 계획 LLM 미호출 + `search_guideline` 1회 best-effort 근거 첨부; `CHECK_FAILED` 및 RAG 오류 시에도 즉시 `stop_work` 유지 |
| **V1.4** | `① 초기 계획 생성 + ② 현장 재조율` 통합 순환 | `agent.py` 약 25줄 (`_read_plan_state`, `SYSTEM_PROMPT`, `apply_plan`) + `app.py` 선택 문구 약 10줄 (무수정 `app.py`와도 동작) | `plan.csv` 미존재/0행에서 초기 계획 제안·원자적 최초 저장 → 현장 문제 수정 제안·저장 연속 통과; 손상 CSV는 덮어쓰기 거부 |

### 단계별 최소 수정 구현 명세

#### 1) V1.0 — 팀 병합 및 `app.py` 최소 연동 계약
- 유진님의 새 `app.py`가 내부 도구 과정(`tool_log`) 화면 표시를 생략하더라도, `agent.py`는 `evaluate.py` 채점 호환을 위해 `tool_log`를 포함한 공용 6키를 그대로 반환한다(발표 시연 대비용 기본 닫힘 토글 권장).
- `app.py` 필수 연동 4조건:
  1. `result["history"]`를 변형 없이 다음 `run_agent(message, history)`에 전달한다(`_marine_meta` 보존).
  2. 기존 계획과 수정안이 같으면(`same_plan(current, new_plan)`) `"승인"` 버튼을 숨긴다.
  3. `"수정 요청"` 입력 중이거나 새 요청이 실패한 직후에는 이전 제안의 `"승인"` 버튼을 비활성화한다.
  4. `apply_plan(new_plan)`이 `{"ok": False, "message": "..."}`를 반환할 때 `message`를 화면에 표시한다.

#### 2) V1.2 — 위험 감지 시 안전 지침 best-effort 첨부 (`agent.py` 단독 수정)
- 수정 위치: `agent.py` `_run_agent()` 내 `if danger["danger"]:` 분기(약 15줄).
- 동작 규칙:
  - `status="stop_work"`, `new_plan=[]`, 계획 LLM(`_run_graph`) 미호출 원칙은 절대 바꾸지 않는다.
  - `danger["reason"].startswith(CHECK_FAILED)`(안전 판별 장애)일 때는 임베딩 API도 같은 원인으로 지연·실패할 수 있으므로 `search_guideline`을 호출하지 않고 즉시 반환한다.
  - 실제 위험 감지일 때만 `(tools or _default_tools())["search_guideline"](message)`를 1회 `try/except`로 호출하고, `_validate_result("search_guideline", ...)`를 통과해 `found=True`이면 `incident.evidence`와 `incident.record("search_guideline", ...)`에 기록한다.
  - 지침 검색에서 예외가 나거나 `found=False`여도 즉시 `stop_work`를 그대로 반환하며, 선택 도구 8회 예산과 무관하게 종료한다.
- 테스트 전환: `tests/test_graph.py`의 `test_safety_stops_before_model_and_lookup`을 ① `CHECK_FAILED` 시 모델·지침 모두 미호출, ② 실제 위험 시 모델 미호출 + 지침 1회 best-effort 첨부(및 지침 예외 시에도 `stop_work` 보장)로 분리한다.

#### 3) V1.4 — `① 초기 계획 생성` 최소 수정 확장 (`agent.py` 중심)
- 재사용 가능한 기존 구조: `_validate_plan()`과 `_register_proposal(..., base_fp=None)`은 이미 `current_plan is None`일 때도 `zones.csv`·`teams.csv` 기준으로 전 구역 배정·용량·마감·장비·풍속을 검증하고 후보를 등록할 수 있다. 현재 `app.py` 역시 `read_plan()`이 `None` 또는 `[]`이면 `changed=True`가 되어 코드 수정 없이 승인 버튼과 저장 후 표 갱신이 동작한다.
- `agent.py` 수정 3곳(약 25줄):
  1. **빈 계획 vs 손상 파일 구분 (`_read_plan_state`)**: `PLAN_PATH`가 미존재하거나 헤더(`zone,team,day,part`)만 있고 데이터 행이 0개이면 `"empty"`(`current_plan = None`)로 본다. 파일이 존재하지만 인코딩 오류·필수 열 누락·형식 불일치(`not _plan_shape(rows)`)이면 `"corrupt"`로 구분해 **손상된 원본 CSV를 초기 생성으로 오인해 덮어쓰지 않도록 차단(fail-closed)**한다.
  2. **`SYSTEM_PROMPT` 1문장 추가**: `current_tables.plan`이 비어 있을 때(`null`)는 `zones`·`teams`와 요청된 마감·장비·기상 조건으로 전체 구역 초기 수거 계획을 세워 `check_plan` 확인 후 `proposal`로 제안하도록 안내한다. 변경 없음 비교는 `current_plan`이 유효한 기존 계획일 때만 수행한다.
  3. **`apply_plan(new_plan)` 초기 생성 분기 추가**: `entry["base"] is None`(초기 생성 제안)일 때 현재 `PLAN_PATH` 상태가 `"empty"`이면 통과시킨다. 그사이 이미 유효한 계획이 생성되었으면(`"ready"`) `"제안 이후 초기 계획이 이미 생성되었습니다"`로 거부하고, `"corrupt"`이면 `"현재 plan.csv 형식이 손상되어 저장을 중단했습니다"`로 거부한다. 이후 `_validate_plan(..., current_plan=None)` 재검증과 `PLAN_PATH.parent.mkdir(parents=True, exist_ok=True)` 뒤 기존 `NamedTemporaryFile` + `fsync` + `os.replace` 원자적 교체를 그대로 사용한다.
- 선택적 `app.py` 보완(약 10줄): 현재 계획이 없을 때만 안내 제목을 `"초기 수거 계획 수립"` / `"초기 계획 제안"`으로 분기하고 초기 계획 예시 1건을 추가한다.
- 검증 항목: 미존재 `plan.csv` 최초 생성 저장, 헤더만 있는 빈 `plan.csv` 최초 생성 저장, 동시 생성 stale 거부, 손상 `plan.csv` 덮어쓰기 거부, **초기 계획 저장 직후 현장 문제 메시지 입력 → 수정 계획 검증·승인 저장 2단계 연속 순환** 오프라인 테스트.

## 추가 원점 재검토 보완 9건 (2026-12-31)

1. **`agent.py` `chatbot`**: `final_only` 시 `tools=[]` 대신 `tools=None`으로 전달해 HTTP 요청 JSON에 빈 `"tools": []`가 직렬화되지 않도록 수정.
2. **`agent.py` `_parse_answer`**: 한국어 설명문 대괄호(`[검토 요약]`, `[안내]`)를 허용하되 실제 최상위 JSON 배열(`[{...}]`)과 복수 JSON 객체는 계속 거부.
3. **`agent.py` `_validate_plan` / `_read_team_workers`**: `constraints.workers`의 인원이 `data/teams.csv` 기준 인원을 초과해 처리 용량이 부풀려지는 문제 차단.
4. **`agent.py` `_redact`**: 길이 4 미만 환경변수(공백, 단문자)로 본문이 훼손되지 않도록 제외하고, URL 인코딩/디코딩된 `KMA_API_KEY` 형태 및 `tuple` 컨테이너까지 마스킹.
5. **`agent.py` `_plan_shape` / `_strip_plan`**: 계획 4개 키 문자열 앞뒤 공백을 제거·정규화해 `agent.py`와 `app.py`의 `valid_plan` 불일치 방지.
6. **`agent.py` `MAX_FINAL_RETRIES = 3`**: 서로 다른 잘못된 `proposal`을 반복 제출할 때도 최대 3회 제안 후 `handover`로 중단해 과다 호출 방지.
7. **`agent.py` `chatbot` / `_atomic_replace`**: `candidates[0].content.parts`가 빈 응답일 때 모델 미응답 `handover`로 구분하고, Windows `os.replace` 일시적 `PermissionError`만 최대 3회(50ms 간격) 재시도.
8. **`app.py`**: `"수정 요청"` 오클릭 시 재호출 없이 원래 검토 화면으로 복귀하는 `"수정 요청 취소"` 버튼 추가.
9. **`rag.py` `embed_chunks`**: 손상된 `embeddings.json` 캐시(`null`, `[]`, 빈 리스트 항목)를 자동 재계산하고 읽기 전용·잠금 환경의 캐시 쓰기 `OSError`에서 검색을 보호.

- 회귀 검증: `evaluate.py 계산` **10/10 통과**, `langgraph` 단일 환경 오프라인 회귀 **116건 실행, OK (`skipped=3`, `expected failures=0`)**, `data/plan.csv` 해시 불변.

## v1.4.1 코드 스멜 정리 및 문체 원칙 반영 (2026-12-31, 커밋 `c9b5298`)

- **수정 범위**: `agent.py` 단독 수정(타 파일 및 `data/plan.csv` 변경 없음). 공용 함수 7개 시그니처, `run_agent` 반환 6키, 상태 4종, 테스트가 참조·패치하는 내부 심볼 및 검증 문구를 그대로 유지했다.
- **코드 스멜 정리**:
  - `execute_tools` 깊은 중첩을 `_response_part`, `_record_tool_call`, `_invoke_tool_handler`, `_is_duplicate_call`, `_execute_single_call`, `_chatbot_step`, `_execute_tools_step`으로 평탄화.
  - 긴 함수를 단일 책임 헬퍼로 분리(`_parse_constraints`, `_validate_plan`, `_decision`, `_Incident._restore_from_history`, `apply_plan`).
  - `_read_csv_rows`로 CSV 읽기 중복 제거, `_register_proposal`에서 `_LOCK` 아래 `_prune_expired_proposals(now)`로 만료 후보 정리(`apply_plan`은 만료된 키의 `"제안이 만료되었습니다..."` 안내 유지).
  - 정적 지표: 줄 수 `1,205 → 1,626` (`82`개 함수, 중복 정의 없음), 최장 함수 `143줄 → 64줄`(`apply_plan`), 제어문 최대 중첩(`elif` 평탄화 기준) `≤ 3`, 최대 줄 길이 `100`자, CRLF → LF 변환.
- **Google Python Style Guide 및 문체 8원칙 적용**:
  - 독스트링 첫 문장에 실제 동작을 적고 `run_agent`·`apply_plan` 등 주요 함수에 `Args:` / `Returns:` / `Raises:`를 명시.
  - 버전 이력은 `DEVELOPMENT.md`로 분리하고 추상 표현(`도메인 판단`, `공개 계약`, `동결된 상수`, `우리 계층`)과 자명한 주석·1~3줄 헬퍼 독스트링 제거.
  - 안전장치 설명을 실제 동작 범위로 한정(`_redact`: 4개 환경변수 길이 ≥ 4, `_LOCK`/`_PROPOSALS`: 단일 프로세스 메모리 내 스레드 동기화, `_atomic_replace`: `PermissionError` 3회 재시도).
  - Python 식별자 전수 ASCII 영문 유지.
- **검증 결과**: `evaluate.py 계산` **10/10**, 오프라인 회귀 **116건 실행, OK (`skipped=3`, `expected failures=0`)**, `data/plan.csv` SHA-256 `79E659E98A2BB1AFFFC66A996BDDD9D21B4E806068920C85F84DF80F811F63BB` 불변.

## 발표·시연 먹통·외부 장애 대비책 설계안 (코드 미반영 — 후속 선택 과제)

> 아래 6개 항목은 설계만 정리한 상태이며, 아직 코드에 반영하지 않았다.

1. **다중 API 타임아웃 누적 블로킹 방지**: `safety.py`(30s×3회), `rag.py`(30s×3회×문서/질의), `agent.py`(30s×반복), `weather.py`(10s)가 직렬로 지연되지 않도록 요청 시작 시 `time.monotonic()` 기반 턴 전체 마감 시간(`TURN_DEADLINE_SECONDS=25~30`)을 도입하고, 시연 프로파일에서는 `attempts=1~2`, 단건 타임아웃 `8~10초`로 축소한다.
2. **`embeddings.json` 콜드 스타트 및 반복 실패 차단**: 발표 전 `preflight` 점검으로 캐시 해시 정합성과 사전 생성을 확인하고, 같은 턴에서 임베딩 호출이 1회 실패하면 추가 검색을 중단해 `search_error`로 즉시 반환한다.
3. **Gemini `429`(쿼터·RPM 초과) 및 네트워크 단절 전환**: 백업 API 키 환경변수 전환 절차를 마련하고, `429` 오류를 일반 `실행 환경 오류`와 구분한다. 완전 오프라인 비상 상황에서는 발표자 토글(`MARINE_OFFLINE_DEMO=1` 등)로 `app.py`의 기존 `mock_run_agent`로 전환하되 시연 모드 배너를 유지한다.
4. **기상청 API 지연 및 날짜 범위(`0~3일`) 대응**: `weather.py`에 프로세스 내 단기 TTL 캐시(10~15분)를 두고 HTTP 타임아웃을 `4~5초`로 단축하며, 발표 전날/당일 `EVENT_DATE` 설정을 점검한다.
5. **Windows 파일 잠금 시 승인 복구**: `PermissionError`로 `apply_plan`이 실패할 때 `_PROPOSALS` 후보는 유지되므로, 일반 I/O 오류와 구분해 `"파일이 다른 프로그램에서 열려 있을 수 있습니다"` 안내를 분리한다.
6. **Streamlit 중복 클릭 및 데이터 원복**: 실행 중 버튼 비활성화 플래그로 중복 제출을 막고, 시연 후 `git checkout -- data/plan.csv`로 초기 계획으로 복구한다.

## 팀원 측 에이전트 작업 재개 체크리스트

1. 압축 해제 후 루트에서 오프라인 기준선을 먼저 실행한다(`evaluate.py 계산` 10/10, `unittest discover -s tests -v` 116건 OK).
2. 다음 중 이번에 진행할 작업 하나만 선택한다:
   - `V1.0` 실환경 마무리(`.env`의 `KMA_NX=99, KMA_NY=75`, `embeddings.json` 사전 생성, 허가 후 `evaluate.py` 12건 실호출)
   - 역할 3 `app.py` UI 보완(내부 도구 과정 생략·단순화 시 **필수 연동 4규칙**과 `tests/test_review_ui.py` 버튼 라벨 유지)
   - `V1.2` 위험 중단(`stop_work`) 시 지침 1회 best-effort 자동 첨부(`agent.py` 약 15줄)
   - `V1.4` `data/plan.csv` 미존재/빈 파일에서 초기 계획 생성·최초 승인 저장(`agent.py` 약 25줄)
   - 위 먹통·장애 대비책 6종 중 선택 반영
3. 수정 후에는 공용 함수 7개 시그니처, `run_agent` 반환 6키, `data/plan.csv` 해시 불변, 오프라인 회귀 117건(또는 의도적으로 갱신된 테스트 전체) 통과를 확인한다.

## v1.4.2 팀 저장소 단독 투입 호환 보강 (2026-12-31)

- **배경**: 팀 GitHub 저장소(`suahpark0309/Marine-Cleanup-Coordination-Agent`, 커밋 `92e1d35`)의 구형 `pandas` 기반 `plan_tools.py`에는 구역 중복 검사 및 미등록 `workers` 키 검사가 없고, 기존 `tests/test_graph.py`의 `test_unvalidated_proposal_is_not_approvable`는 재시도 중 오류 시 `"미검증"` 문구를 기대한다.
- **보강 내용(`agent.py` 단독)**:
  - `_check_zone_coverage`·`_dedup_zone_problems` 추가로 `_validate_plan`에서 `zones.csv` 기준 구역 누락·중복·미등록을 직접 차단하고 구형 `plan_tools.py` 문구와 중복을 정리한다.
  - `_augment_check_plan_result` 추가로 `check_plan` 도구 응답에서도 구역 중복과 미등록 `workers` 팀 키를 보완해 모델에 반환한다.
  - `_run_with_model` 예외 처리에서 이미 실패한 제안이 있을 때(`incident.failed`) `"미검증 수정안 재검토 중 모델 또는 실행 환경 오류(...)로 확인을 마치지 못해 담당자에게 넘깁니다."`로 안내한다.
- **위험 중지 설계 유지**: `stop_work` 시 자동 `search_guideline` 호출은 생략해 팀 저장소 `test_safety_stops_before_model_and_lookup`과 슬라이드 2 설계를 그대로 유지한다.
- **테스트 추가**: `tests/test_constraints.py` `test_duplicate_zones_and_unknown_workers_caught_even_with_minimal_check_plan` 추가 → 로컬 오프라인 회귀 **117건 OK (`skipped=3`)**.
