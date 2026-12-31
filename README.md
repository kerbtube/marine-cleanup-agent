# 수거 작전 조율 에이전트 (v2.0)

국립부경대학교 동계 AI 에이전트 과정 103분반 3팀. 광안리의 가상 수거팀 3개와 사전 수거 계획을 대상으로 현장 문제를 받으면 수정 계획을 제안하고 담당자가 검토하는 시제품이다.

## 현황 (2026-12-31, 개발 1일차)

| 파일 | 담당 | 상태 |
|---|---|---|
| agent.py | 역할 1 | V0.4.1 읽기 전용 그래프, 오프라인 계약 검사 통과 |
| rag.py, safety.py, evaluate.py | 역할 2 | 역할 2 초안 반영 |
| app.py, weather.py | 역할 3 | 제출 코드 배치 완료 |
| plan_tools.py, data/, docs/ | 역할 4 | 제출 코드·자료 배치 완료 |
| test_cases.csv | 전원, 역할 2 취합 | 시나리오 12건, 실제 평가 대기 |

## 실행

```powershell
python -m pip install -r requirements.txt
python plan_tools.py
python rag.py
python evaluate.py 계산
python -m streamlit run app.py
```

현재 agent.py는 팀 공용 함수로 연결 가능하다. V0.4.1은 읽기 전용으로, 수정 후보를 미검증 초안으로 인계하고 실제 승인 저장을 거부한다. Streamlit과 에이전트의 의존성이 같은 Python 환경에 있어야 화면이 실행된다. 기상 실조회에는 .env.example을 참고해 로컬 .env에 기상청 설정을 넣어야 한다. 실제 API 키는 공유하거나 Git에 올리지 않는다.

## 제출본 배치

- 역할3.zip의 app.py, weather.py를 원본 그대로 루트에 배치했다.
- plan_tools.zip의 더 최신 plan_tools.py를 루트에 배치했다. data (1).zip의 이전 버전 대신 이 버전을 사용하고, 중복 활성 모듈을 두지 않았다.
- data (1).zip의 CSV 3개를 유지했다.
- [역할 2 제출본](https://github.com/suahpark0309/Marine-Cleanup-Coordination-Agent/tree/f00045e3c5a2fe7f5cbd4372383388e160b8bbc0)에서 rag.py, safety.py, evaluate.py, test_cases.csv, 역할2_사용법.md 및 docs/ 문서 10개를 반영했다. 이 프로젝트는 env_example.txt 대신 .env.example을 사용한다. 기존 .env가 있으면 덮어쓰지 말고 필요한 설정만 추가한다.
- docs/01~05는 가상 지침이고 06~10은 법령 발췌 자료다. 법령의 원문 및 적용 범위는 별도 확인이 필요하다. 작업량과 팀 구성은 시연용이다.

## V0.4.1 팀 연결 확인

팀 저장소 루트의 agent.py를 교체하고 requirements.txt도 함께 전달한다. 원격 plan_tools.py는 pandas를 사용한다.
같은 Python 환경에서 설치와 실행을 진행한다. 각자 .env에 GEMINI_API_KEY를 지정한다.
GEMINI_MODEL은 조율 모델만 바꾸며 safety.py가 사용하는 모델과 별개다.

- agent.py만으로 전체 요청을 처리할 수 없다. safety.py가 없거나 판별 실패 시 stop_work로 끝난다.
- 입력창이 보이더라도 모델 의존성이나 네트워크가 없으면 정상 계획 처리는 불가능하다.
- 새 사건은 history=[]로 시작한다. 후속 답변은 직전 결과의 history 전체를 넘긴다. 추가 메타데이터를 제거하면 남은 횟수를 확인할 수 없어 인계한다.
- 수정 후보는 handover로 표시하며 승인 버튼과 CSV 저장은 비활성 상태다. 역할 3의 승인 UI 개발은 기존 모의 테스트를 사용한다.
- 실제 API 검사에는 비용이 발생할 수 있다. 정상 연결된 환경에서만 아래 명령을 실행한다.

```powershell
$env:MARINE_LIVE_AGENT = "1"
try { python -B -m unittest discover -s tests -p test_sdk_contract.py -v }
finally { Remove-Item Env:MARINE_LIVE_AGENT }
```
