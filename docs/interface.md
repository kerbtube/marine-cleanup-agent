# 3팀 공통 함수 및 API 명세 v2 (2026-12-29)
목표: 지자체의 수거 업무와 기존 계약 업체 연결. 새 계약 체결 또는 직접 항행 지시가 아니다.
기존 담당 파일과 get_waste_data, calculate_priority 함수 이름은 유지한다.

| 파일 | 공통 함수 | 입력 → 반환 |
|---|---|---|
| data.py | get_waste_data(region_id=None) | 구역 ID(선택) → 구역 리스트 |
| data.py | get_jobs() / get_companies() | 인수 없음 → 가상 작업/업체 리스트 |
| data.py | complete_job(jobs, job_id, collected_kg, note="") | 배정된 작업만 완료 상태로 변경, 해당 작업 반환 |
| data.py | summarize_jobs(jobs) | 작업 목록 → 상태별 건수, 완료 수거량 합계 |
| routing.py | calculate_priority(regions) | 구역 리스트 → 점수/순위가 추가된 리스트 |
| routing.py | plan_dispatch(regions, jobs, companies) | 입력 변경 없이 assignments/unassigned 반환 |
| routing.py | approve_assignment(regions, jobs, companies, job_id, company_id) | 최신 제안 재검증 후 해당 작업 배정, 변경된 작업 반환 |
| routing.py | optimize_route(regions, start, max_distance_km) | 기존 실습용 좌표 기반 방문 순서(옵션, 서비스 핵심 아님) |

## FastAPI (agent.py)
| Method | URL | 요청 | 응답 |
|---|---|---|---|
| GET | /regions | 없음 | 구역 리스트(점수/순위 포함) |
| GET | /jobs | 없음 | 작업 리스트 |
| GET | /companies | 없음 | 업체 리스트 |
| POST | /dispatch/preview | 없음 | assignments, unassigned |
| POST | /dispatch/approve | job_id, company_id | 배정한 작업 |
| POST | /collections | job_id, collected_kg, note(선택) | 완료한 작업 |
| GET | /report | 없음 | requested, assigned, completed, collected_kg |
| POST | /chat | message | answer, mode (현재 rule_demo) |

상태 전이: requested → assigned → completed. 배정안 조회는 상태를 변경하지 않는다. 승인과 완료는 담당자 UI에서만 명시적으로 실행하도록 설계한다. API 인증이 아직 없으므로 외부 공개 금지. 중복 승인/완료 및 유효하지 않은 배정은 409, 잘못된 요청 형식은 422.
현재 수거량은 kg, 0 포함 비음수 유한값. 실측값만 사용한다. 가용 작업 슬롯은 동시 수행 건수로 간주하여 완료 시 반환된다.
점수: 100 × (0.7 × density + 0.3 × accessibility), 접근 불가/미확인 제외. 배정은 우선순위 순서의 탐욕 방식으로 최적해/공정 배분은 보장하지 않는다.

## 다음 구현 담당
- data: AI Hub 라벨·위치의 존재 확인, GIS 정규화, 관측 시각과 출처, 실제 작업/업체 입력 및 검증.
- routing: 여러 업체·업무 조건 테스트와 배정 규칙 검증.
- agent: LangGraph 의도 판단/조회 도구/근거 평가 및 LangSmith 테스트. 승인·완료를 LLM에 직접 위임하지 않는다.
- app: 역할별 화면, 작업 요청 등록, 승인 확인, 수거 완료 보고 및 오류 표시.
실제 관측·계약 정보, 인증 DB, 항법 연동은 미구현. 모든 데모 수치는 가상.
