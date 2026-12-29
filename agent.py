# -*- coding: utf-8 -*-
"""팀 공통 API 초기 구현. LangGraph/LLM 연결은 담당자가 이어서 구현한다."""
from threading import RLock
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from data import MOCK_DATA, get_jobs, get_companies, complete_job, summarize_jobs
from routing import calculate_priority, plan_dispatch, approve_assignment

app = FastAPI(title="Marine Cleanup Dispatch Agent (Demo)")
# 시연 전용 메모리. 재시작 시 초기화. 실제 서비스에는 DB, 계정/권한, 감사 로그 필요.
regions = MOCK_DATA
jobs = get_jobs()
companies = get_companies()
lock = RLock()


class Approval(BaseModel):
    job_id: str
    company_id: str


class Collection(BaseModel):
    job_id: str
    collected_kg: float = Field(ge=0, allow_inf_nan=False)
    note: str = ""


class ChatRequest(BaseModel):
    message: str


@app.get("/regions")
def read_regions():
    return calculate_priority(regions)


@app.get("/jobs")
def read_jobs():
    with lock:
        return [j.copy() for j in jobs]


@app.get("/companies")
def read_companies():
    return companies


@app.post("/dispatch/preview")
def preview():
    with lock:
        return plan_dispatch(regions, jobs, companies)


@app.post("/dispatch/approve")
def approve(payload: Approval):
    with lock:
        try:
            return approve_assignment(regions, jobs, companies, payload.job_id, payload.company_id)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/collections")
def collect(payload: Collection):
    with lock:
        try:
            return complete_job(jobs, payload.job_id, payload.collected_kg, payload.note)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.get("/report")
def report():
    with lock:
        return summarize_jobs(jobs)


@app.post("/chat")
def chat(payload: ChatRequest):
    # TODO: LangGraph + Function Calling: 질문 의도 분류 → 조회/배정안 조회 → 근거 설명.
    # LLM은 승인/완료 등의 쓰기 작업을 자동 실행하지 않는다.
    # 현재는 질문에 대한 추론 없이 배정 현황을 설명하는 규칙 기반 예시다.
    result = preview()
    lines = [f"{a['job_id']} → {a['company_id']}: {a['reason']} (점수 {a['priority_score']})"
             for a in result["assignments"]]
    lines += [f"{a['job_id']}: {a['reason']}" for a in result["unassigned"]]
    return {"answer": "[규칙 기반 시연 / 자연어 미연동] " + (" / ".join(lines) or "신규 작업 없음"),
            "mode": "rule_demo"}
