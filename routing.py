# -*- coding: utf-8 -*-
# 해양폐기물 수거 작업 배정 및 실적관리 AI 에이전트 / 3팀
# 담당: 김윤지 (우선순위 산정 · 업체 배정)
# 실행: python routing.py
# 기본 구현은 표준 라이브러리만 사용한다. OR-Tools는 이후 필요할 때만 설치한다.
# agent.py, data.py, LLM API 키가 없어도 이 파일만으로 테스트할 수 있다.

import json
import math


# 가중치는 초기 설계안이다. 팀에서 결정하면 이 값만 수정하면 된다.
DENSITY_WEIGHT = 0.70
ACCESSIBILITY_WEIGHT = 0.30
EARTH_RADIUS_KM = 6371.0088


def _is_number(value) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def _check_coordinates(point: dict) -> None:
    # 모든 좌표는 위도·경도(도 단위)로 통일한다. GeoJSON 배열 순서와 혼동하지 않는다.
    for key, low, high in (("latitude", -90, 90), ("longitude", -180, 180)):
        value = point.get(key)
        if not _is_number(value) or not low <= value <= high:
            raise ValueError(f"{key} 값이 잘못되었습니다: {value!r}")


def calculate_priority(regions: list[dict]) -> list[dict]:
    """밀집도와 접근성으로 점수를 계산하고 우선순위가 높은 순서로 반환한다."""
    # 입력값: data.py의 get_waste_data()에서 반환한 list[dict].
    # 출력값: 기존 필드를 보존하고 priority_score(0~100), rank(1부터)를 추가한 list[dict].
    # 입력 리스트/딕셔너리를 직접 수정하지 않는다.
    # 접근성 또는 밀집도 미확인(None), 접근 불가(accessibility=0)인 경우 순위를 부여하지 않는다.
    # 미확인 값은 0으로 임의 대체하지 않는 것이 중요하다.
    if not all(_is_number(w) and w >= 0 for w in (DENSITY_WEIGHT, ACCESSIBILITY_WEIGHT)):
        raise ValueError("가중치는 음이 아닌 숫자여야 합니다.")
    if not math.isclose(DENSITY_WEIGHT + ACCESSIBILITY_WEIGHT, 1.0):
        raise ValueError("가중치의 합은 1이어야 합니다.")

    ranked, unranked = [], []
    seen_ids = set()
    for region in regions:
        item = region.copy()
        region_id = item["region_id"]
        if not isinstance(region_id, str) or not region_id.strip() or region_id in seen_ids:
            raise ValueError(f"잘못되었거나 중복된 region_id: {region_id!r}")
        seen_ids.add(region_id)
        density = item["density"]
        accessibility = item["accessibility"]

        for key, value in (("density", density), ("accessibility", accessibility)):
            if value is not None and (not _is_number(value) or not 0 <= value <= 1):
                raise ValueError(f"{region_id}: {key}는 0~1 또는 None이어야 합니다.")

        if density is None or accessibility is None or accessibility == 0:
            item.update(priority_score=None, rank=None)
            unranked.append(item)
            continue

        # TODO(담당자): 교안과 실제 데이터 특성에 맞춰 점수식/가중치를 검토한다.
        # 밀집도 70%, 접근성 30%는 아직 검증된 현장 기준이 아닌 초기 가정이다.
        item["priority_score"] = round(
            100 * (DENSITY_WEIGHT * density + ACCESSIBILITY_WEIGHT * accessibility), 4
        )
        ranked.append(item)

    # 점수 동률일 경우 ID 순으로 정렬해 같은 입력에 항상 같은 결과를 반환한다.
    ranked.sort(key=lambda item: (-item["priority_score"], item["region_id"]))
    for rank, item in enumerate(ranked, start=1):
        item["rank"] = rank
    unranked.sort(key=lambda item: item["region_id"])
    return ranked + unranked


def distance_km(a: dict, b: dict) -> float:
    """Haversine 공식을 이용한 두 좌표 사이의 대권거리(km)."""
    # 이 거리는 지구 표면상 직선거리의 근사값이다. 육지/항로/파고 등은 반영하지 않는다.
    _check_coordinates(a)
    _check_coordinates(b)
    lat1, lon1 = math.radians(a["latitude"]), math.radians(a["longitude"])
    lat2, lon2 = math.radians(b["latitude"]), math.radians(b["longitude"])
    h = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2)
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(min(1.0, max(0.0, h))))


def optimize_route(regions: list[dict], start: dict, max_distance_km: float) -> dict:
    """거리 제한 내에 우선순위가 높은 구역부터 방문하는 경로의 초기 구현."""
    # 이름은 공통 명세에 맞췄지만 아래 방식은 최적해를 보장하지 않는 단순 탐욕 알고리즘이다.
    # start = {'latitude': 위도, 'longitude': 경도}, 거리 제한은 km.
    # 현재 위치 -> 수거 구역 -> ... -> 출발지 복귀의 총거리를 제한에 포함한다.
    # 거리 제한에 들어오지 않는 구역은 건너뛰고 다음 구역을 확인한다.
    _check_coordinates(start)
    if not _is_number(max_distance_km) or max_distance_km < 0:
        raise ValueError("max_distance_km은 0 이상의 숫자여야 합니다.")

    ordered_regions = calculate_priority(regions)
    for region in ordered_regions:
        _check_coordinates(region)

    start_point = {"latitude": start["latitude"], "longitude": start["longitude"]}
    current = start_point
    travelled = 0.0
    visited = []
    skipped = []

    for region in ordered_regions:
        # 접근 불가/미확인 등 순위를 부여할 수 없는 곳은 추천 방문 대상에서 제외한다.
        if region["rank"] is None:
            skipped.append(region["region_id"])
            continue

        # 이 구역 방문 후 출발지까지 복귀할 수 있는지 먼저 계산한다.
        leg = distance_km(current, region)
        return_leg = distance_km(region, start_point)
        if travelled + leg + return_leg <= max_distance_km:
            visited.append(region["region_id"])
            travelled += leg
            current = region
        else:
            skipped.append(region["region_id"])

    total = travelled + distance_km(current, start_point)

    # 지도에서 출발점과 복귀 지점을 표시할 수 있도록 start와 return_to_start도 전달한다.
    # 실제 운항 가능 여부가 확인된 항로가 아니라는 점을 사용자에게 알려야 한다.
    return {
        "ordered_region_ids": visited,
        "total_distance_km": round(total, 4),
        "skipped_region_ids": skipped,
        "start": start_point,
        "return_to_start": True,
        "method": "priority_greedy_haversine"
    }


# -------------------- 담당자 개선 TODO --------------------
# 1. 우선순위 가중치가 실제 현장 업무 목적을 잘 반영하는지 확인한다.
# 2. 위 알고리즘은 우선순위에 따른 방문 가능 여부를 확인하는 간단한 비교 기준이다.
#    - 여유가 있으면 OR-Tools 등으로 총 수거 편익 최대화와 이동거리 제약을 함께 고려한다.
#    - 도구를 바꾸더라도 calculate_priority / optimize_route의 입출력 형식은 유지한다.
# 3. 실제 접근 가능 구역, 선박 제약, 항행 거리 자료가 확보되면 distance_km와 제약을 확장한다.
#    - 항행 가능 구역 데이터가 없다면 이 결과는 지도상 방문 순서 시안으로만 제시한다.
# 4. 빈 데이터, 거리 제한 0, 접근 불가 구역, 동일 점수, 거리 제한 초과를 반드시 테스트한다.
# ----------------------------------------------------------


# -------------------- 작업 배정 --------------------
# 기존 항로 함수는 참고용으로 보존한다. 실제 해상 항행 지시는 이 모듈이 담당하지 않는다.
def plan_dispatch(regions: list[dict], jobs: list[dict], companies: list[dict]) -> dict:
    """우선순위 순서로 기존 계약 업체에 가용 작업 슬롯을 배정한다. 입력은 수정하지 않는다."""
    ranking = {r["region_id"]: r for r in calculate_priority(regions)}
    remaining = {c["company_id"]: c["capacity_jobs"] for c in companies}
    for job in jobs:
        if job["status"] == "assigned" and job["company_id"] in remaining:
            remaining[job["company_id"]] -= 1
    assignments, unassigned = [], []
    pending = [j for j in jobs if j["status"] == "requested"]
    pending.sort(key=lambda j: (ranking.get(j["region_id"], {}).get("rank") or math.inf, j["job_id"]))
    for job in pending:
        region = ranking.get(job["region_id"])
        if not region or region["rank"] is None:
            unassigned.append({"job_id": job["job_id"], "reason": "구역 정보 미확인 또는 접근 불가"})
            continue
        eligible = [c for c in companies if c["contract_active"]
                    and job["region_id"] in c["allowed_region_ids"]
                    and remaining[c["company_id"]] > 0]
        if not eligible:
            unassigned.append({"job_id": job["job_id"], "reason": "계약 범위 또는 가용 작업 슬롯 부족"})
            continue
        # 동률이면 ID 순서로 고정. 비용 최적화/공정 배분을 보장하는 알고리즘은 아니다.
        company = min(eligible, key=lambda c: (-remaining[c["company_id"]], c["company_id"]))
        remaining[company["company_id"]] -= 1
        assignments.append({"job_id": job["job_id"], "region_id": job["region_id"],
                            "company_id": company["company_id"], "priority_score": region["priority_score"],
                            "reason": "우선순위, 계약 구역, 가용 작업 슬롯 충족"})
    return {"assignments": assignments, "unassigned": unassigned}


def approve_assignment(regions: list[dict], jobs: list[dict], companies: list[dict],
                       job_id: str, company_id: str) -> dict:
    """담당자가 승인할 때 최신 배정안을 재검사한 후 작업 상태만 변경한다."""
    plan = plan_dispatch(regions, jobs, companies)
    if not any(a["job_id"] == job_id and a["company_id"] == company_id for a in plan["assignments"]):
        raise ValueError("유효한 최신 배정안이 아닙니다. 배정안을 다시 조회하세요.")
    job = next(j for j in jobs if j["job_id"] == job_id)
    job.update(status="assigned", company_id=company_id)
    return job.copy()


if __name__ == "__main__":
    # 독립 실행용 샘플: data.py가 아직 준비되지 않았어도 테스트 가능하다.
    # 실제 agent.py에서는 data.get_waste_data() 결과가 그대로 들어온다.
    regions = [
        {"region_id": "A01", "name": "수거구역 A", "latitude": 35.150,
         "longitude": 129.120, "density": 0.85, "accessibility": 0.70, "source": "mock"},
        {"region_id": "A02", "name": "수거구역 B", "latitude": 35.155,
         "longitude": 129.130, "density": 0.60, "accessibility": 0.90, "source": "mock"},
        {"region_id": "A03", "name": "수거구역 C", "latitude": 35.145,
         "longitude": 129.125, "density": 0.95, "accessibility": 0.30, "source": "mock"},
    ]
    start = {"latitude": 35.150, "longitude": 129.115}
    ranking = calculate_priority(regions)
    route = optimize_route(regions, start, max_distance_km=3.0)
    print("[MOCK] 우선순위")
    print(json.dumps(ranking, ensure_ascii=False, indent=2))
    print("[MOCK] 경로")
    print(json.dumps(route, ensure_ascii=False, indent=2))

    assert [item["region_id"] for item in ranking] == ["A01", "A03", "A02"]
    assert [item["priority_score"] for item in ranking] == [80.5, 75.5, 69.0]
    assert "rank" not in regions[0]  # 원본 변경 금지
    assert route["total_distance_km"] <= 3.0
    assert optimize_route([], start, 3.0)["ordered_region_ids"] == []
    assert optimize_route(regions, start, 0)["ordered_region_ids"] == []
    blocked = {**regions[0], "accessibility": 0}
    assert calculate_priority([blocked])[0]["rank"] is None
    assert optimize_route([blocked], start, 3.0)["ordered_region_ids"] == []
    print("우선순위 및 거리 제한 기본 테스트 통과")
