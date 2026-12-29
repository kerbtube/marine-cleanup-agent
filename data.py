# -*- coding: utf-8 -*-
# 해양폐기물 수거 작업 배정 및 실적관리 AI 에이전트 / 3팀
# 담당: 정재민 (데이터 전처리 · GIS · 작업/업체/실적 데이터)
# 실행: python data.py
# 지금은 별도 패키지 없이 실행 가능. 실제 GIS 처리 시 필요하면 geopandas, pandas 설치.

import json
import math
from pathlib import Path


# 실행 위치가 달라져도 동일한 파일을 읽도록 현재 .py 파일의 위치를 기준으로 지정한다.
# 실제 원본 AI Hub JSON / 공공데이터 SHP는 다른 경로에 두고 변환한 결과만 저장한다.
DATA_PATH = Path(__file__).resolve().parent / "data" / "regions.json"

# 공통 스키마: 구역 1개 = dict 1개, 여러 구역 = list[dict].
# density, accessibility는 0~1 사이의 지표다. 수치를 모르면 None(JSON에서는 null).
# latitude/longitude는 WGS84(EPSG:4326)의 위도·경도이며, 픽셀 좌표가 아니다.
# 아래 데이터는 테스트용 가상 값이다. 실제 해양쓰레기 관측으로 사용하지 않는다.
MOCK_DATA = [
    {"region_id": "A01", "name": "수거구역 A", "latitude": 35.150,
     "longitude": 129.120, "density": 0.85, "accessibility": 0.70, "source": "mock"},
    {"region_id": "A02", "name": "수거구역 B", "latitude": 35.155,
     "longitude": 129.130, "density": 0.60, "accessibility": 0.90, "source": "mock"},
    {"region_id": "A03", "name": "수거구역 C", "latitude": 35.145,
     "longitude": 129.125, "density": 0.95, "accessibility": 0.30, "source": "mock"},
]

REQUIRED_FIELDS = (
    "region_id", "name", "latitude", "longitude", "density", "accessibility", "source"
)


def _is_number(value) -> bool:
    # bool도 int로 취급되는 Python의 특성을 피하고 NaN/무한대도 막는다.
    return type(value) in (int, float) and math.isfinite(value)


def validate_regions(regions: list[dict]) -> None:
    """팀원 간 전달 형식이 일치하는지 검사한다. 잘못된 값은 즉시 오류로 알려준다."""
    if not isinstance(regions, list):
        raise ValueError("데이터 최상위 형식은 JSON 배열(list)이어야 합니다.")

    seen_ids = set()
    for index, region in enumerate(regions):
        if not isinstance(region, dict):
            raise ValueError(f"{index}번 구역은 dict여야 합니다.")
        missing = [key for key in REQUIRED_FIELDS if key not in region]
        if missing:
            raise ValueError(f"{index}번 구역에 필수 필드가 없습니다: {missing}")

        for key in ("region_id", "name", "source"):
            if not isinstance(region[key], str) or not region[key].strip():
                raise ValueError(f"{index}번 구역의 {key}는 비어 있지 않은 문자열이어야 합니다.")

        region_id = region["region_id"]
        if region_id in seen_ids:
            raise ValueError(f"중복 구역 ID: {region_id}")
        seen_ids.add(region_id)

        for key, low, high in (("latitude", -90, 90), ("longitude", -180, 180)):
            value = region[key]
            if not _is_number(value) or not low <= value <= high:
                raise ValueError(f"{region_id}: 잘못된 {key} 값 {value!r}")

        for key in ("density", "accessibility"):
            value = region[key]
            if value is not None and (not _is_number(value) or not 0 <= value <= 1):
                raise ValueError(f"{region_id}: {key}는 0~1 또는 None이어야 합니다.")


def load_data() -> list[dict]:
    """정규화된 regions.json을 읽는다. 파일이 없을 때만 Mock Data를 반환한다."""
    if DATA_PATH.exists():
        # raw AI Hub JSON이나 SHP를 바로 읽는 부분이 아니다.
        # 아래 TODO를 구현한 뒤 공통 스키마로 변환된 JSON을 DATA_PATH에 저장하면 된다.
        # encoding='utf-8-sig'는 일반 UTF-8 및 Windows에서 만든 BOM 포함 JSON을 처리한다.
        with DATA_PATH.open(encoding="utf-8-sig") as file:
            regions = json.load(file)
    else:
        # 원본 Mock 데이터를 수정하지 않도록 각 dict를 복사한다.
        # 실제 파일이 있는데 형식이 잘못된 경우에는 Mock으로 몰래 대체하지 않는다.
        regions = [region.copy() for region in MOCK_DATA]

    validate_regions(regions)
    return regions


def get_waste_data(region_id: str | None = None) -> list[dict]:
    """구역 ID가 없으면 전체, 있으면 해당 구역만 반환한다. 검색 실패 시 빈 리스트."""
    # agent.py에서 호출할 공통 함수다. 함수명과 반환 형태를 임의 변경하지 않는다.
    regions = load_data()
    if region_id is None or region_id == "":
        return regions
    return [region for region in regions if region["region_id"] == region_id]


# -------------------- 담당자 실제 데이터 구현 TODO --------------------
# 1. AI Hub JSON 샘플부터 확인할 것(전체 대용량 이미지 다운로드부터 하지 않기).
#    - 실제 라벨 형식(bbox, polygon), 촬영 위치, 촬영 날짜, 쓰레기 분류 확인.
#    - 이미지 픽셀 좌표를 위도·경도로 바로 취급하면 안 된다.
#    - 촬영 위치를 구역 대표 위치로 쓰는 경우 그 한계를 source 또는 별도 메모에 기록.
# 2. 공공데이터포털 SHP 파일은 GeoPandas로 읽고 CRS를 확인한다.
#    - 예: gdf = geopandas.read_file(경로)
#    - CRS가 확인된 경우 gdf = gdf.to_crs(epsg=4326)
#    - Point의 x는 경도, y는 위도. Polygon은 대표점 선정 기준을 먼저 정한다.
#    - 과거 수거 이력은 현재 쓰레기 밀집도가 아님. 비교 지표나 참고용으로 구분한다.
# 3. region_id가 무엇인지 팀과 합의(예: 조사구역/격자 등).
#    - 구역마다 동일한 방식으로 밀집도를 계산하고 0~1 범위로 변환한다.
#    - 단순 이미지 내 픽셀 비율·탐지 건수는 실제 면적당 질량과 다르다.
#    - 검색할 때마다 min/max를 새로 정하면 점수 비교가 불안정하므로 기준을 고정한다.
#    - 관측 근거가 없는 접근성/밀집도는 None. 접근 불가 확인 시 accessibility=0.
#    - 출처는 실제 자료명/기록 식별자를 남긴다. 필요하면 observed_at 등 필드를 추가.
# 4. 공통 필드로 변환한 list[dict]를 data/regions.json에 UTF-8 JSON으로 저장한다.
#    - 정규화에 성공한 뒤 출력 파일을 생성하고, 누락 값 처리 기준을 팀에 공유한다.
# 5. get_waste_data()를 실행하고 routing.py 담당자에게 실제 반환 샘플을 전달한다.
# --------------------------------------------------------------------


# -------------------- 작업 배정용 가상 데이터 --------------------
# 실제 지자체 작업 요청 및 기존 계약 업체 명단을 받기 전까지 사용하는 시연용 데이터.
# capacity_jobs는 동시에 수행 가능한 작업 건수이지 톤수나 실제 작업 능력이 아니다.
# 실제 연동 시 요청 ID, 관측/신고 시각, 출처, 계약 범위, 업체 가용량을 확인해야 한다.
def get_jobs() -> list[dict]:
    return [
        {"job_id": f"J{i:02}", "region_id": f"A{i:02}", "status": "requested",
         "company_id": None, "collected_kg": None, "note": "", "source": "mock"}
        for i in range(1, 4)
    ]


def get_companies() -> list[dict]:
    return [
        {"company_id": "C01", "name": "가상 업체 A", "allowed_region_ids": ["A01", "A02"],
         "capacity_jobs": 1, "contract_active": True},
        {"company_id": "C02", "name": "가상 업체 B", "allowed_region_ids": ["A03"],
         "capacity_jobs": 1, "contract_active": True},
    ]


def complete_job(jobs: list[dict], job_id: str, collected_kg: float, note: str = "") -> dict:
    """배정된 작업만 완료 처리한다. 실적은 실제 입력값이며 밀집도에서 추정하지 않는다."""
    if not _is_number(collected_kg) or collected_kg < 0:
        raise ValueError("수거량은 0 이상의 유한한 숫자여야 합니다.")
    job = next((j for j in jobs if j["job_id"] == job_id), None)
    if job is None or job["status"] != "assigned":
        raise ValueError("배정된 작업만 완료할 수 있습니다.")
    job.update(status="completed", collected_kg=collected_kg, note=note)
    return job.copy()


def summarize_jobs(jobs: list[dict]) -> dict:
    """중복 입력을 막은 완료 기록만 실적으로 합산한다."""
    return {
        "requested": sum(j["status"] == "requested" for j in jobs),
        "assigned": sum(j["status"] == "assigned" for j in jobs),
        "completed": sum(j["status"] == "completed" for j in jobs),
        "collected_kg": sum(j["collected_kg"] for j in jobs if j["status"] == "completed"),
    }


if __name__ == "__main__":
    # 작업 중 언제든지 python data.py로 반환값을 확인할 수 있다.
    all_regions = get_waste_data()
    print(f"데이터 파일: {DATA_PATH}")
    print("모드:", "정규화 JSON" if DATA_PATH.exists() else "MOCK (가상 데이터)")
    print(json.dumps(all_regions, ensure_ascii=False, indent=2))

    # 간단한 계약 테스트: 전체 조회, 단건 조회, 존재하지 않는 ID 조회.
    if all_regions:
        assert get_waste_data(all_regions[0]["region_id"]) == [all_regions[0]]
    unknown_id = "__UNKNOWN__"
    while any(region["region_id"] == unknown_id for region in all_regions):
        unknown_id += "_"
    assert get_waste_data(unknown_id) == []
    print("데이터 조회 기본 테스트 통과")
