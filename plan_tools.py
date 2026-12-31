"""수거 작전 조율 에이전트 - 팀 검색 및 계획 검사

팀 공용 약속: find_team(equipment, day), check_plan(plan, workers=None)
외부 패키지 및 API 키 없이 실행 가능.
data/zones.csv, data/teams.csv가 있으면 읽고, 없으면 문서의 가상 예시로 시험한다.
"""

import csv
import math
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data"
DAYS = {"수": "수요일", "목": "목요일", "금": "금요일"}

# 팀 문서의 가상 예시. 실제 자료로 간주하지 않는다.
MOCK_ZONES = [
    {"zone": "A", "location": "행사장 앞", "lat": "", "lon": "",
     "length_m": 200, "density": "높음", "kg_per_m": 1.5, "feature": "바위"},
    {"zone": "B", "location": "동쪽", "lat": "", "lon": "",
     "length_m": 250, "density": "중간", "kg_per_m": 0.8, "feature": "모래사장"},
    {"zone": "C", "location": "서쪽", "lat": "", "lon": "",
     "length_m": 250, "density": "낮음", "kg_per_m": 0.4, "feature": "모래사장"},
]

MOCK_TEAMS = [
    {"team": "1팀", "workers": 4, "capacity_kg": 300,
     "equipment": "집게;마대", "available_days": "수;목;금"},
    {"team": "2팀", "workers": 3, "capacity_kg": 200,
     "equipment": "집게;마대", "available_days": "목;금"},
    {"team": "3팀", "workers": 4, "capacity_kg": 300,
     "equipment": "집게;마대;절단기", "available_days": "수;목;금"},
]

INITIAL_PLAN = [
    {"zone": "A", "team": "1팀", "day": "금", "part": "종일"},
    {"zone": "B", "team": "2팀", "day": "금", "part": "종일"},
    {"zone": "C", "team": "3팀", "day": "금", "part": "종일"},
]


def _read_csv(filename, mock_rows):
    """같은 폴더의 data/에서 CSV를 읽는다. 없으면 가상 예시를 사용한다."""
    path = DATA_DIR / filename
    if not path.exists():
        if (DATA_DIR / "zones.csv").exists() or (DATA_DIR / "teams.csv").exists():
            raise ValueError(f"data/{filename} 파일이 없습니다.")
        return [row.copy() for row in mock_rows]
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def _number(value, label):
    try:
        result = float(value)
    except (ValueError, TypeError):
        raise ValueError(f"{label}은 숫자여야 합니다.") from None
    if not math.isfinite(result) or result < 0:
        raise ValueError(f"{label}은 0 이상의 유한한 숫자여야 합니다.")
    return result


def _workers(value, label, allow_zero=False):
    number = _number(value, label)
    if not number.is_integer() or (number == 0 and not allow_zero):
        raise ValueError(f"{label}은 {'0 이상의' if allow_zero else '양의'} 정수여야 합니다.")
    return int(number)


def _load_data():
    """예상 수거량과 팀별 정보를 표 형태에서 읽는다."""
    zones = {}
    for row in _read_csv("zones.csv", MOCK_ZONES):
        zone = row["zone"].strip()
        if not zone or zone in zones:
            raise ValueError("구역 이름이 비어 있거나 중복되었습니다.")
        # 예상 무게 = 구역 길이 x 1m당 쓰레기 무게
        zones[zone] = (
            _number(row["length_m"], "구역 길이")
            * _number(row["kg_per_m"], "1m당 무게")
        )

    teams = {}
    for row in _read_csv("teams.csv", MOCK_TEAMS):
        team = row["team"].strip()
        if not team or team in teams:
            raise ValueError("팀 이름이 비어 있거나 중복되었습니다.")
        teams[team] = {
            "workers": _workers(row["workers"], "기존 인원"),
            "capacity_kg": _number(row["capacity_kg"], "하루 처리량"),
            "equipment": [s.strip() for s in row["equipment"].split(";") if s.strip()],
            "available_days": [s.strip() for s in row["available_days"].split(";") if s.strip()],
        }
    if not zones or not teams:
        raise ValueError("구역 또는 팀 데이터가 비어 있습니다.")
    return zones, teams


def find_team(equipment, day):
    """필요한 장비와 작업 가능한 요일에 맞는 팀 목록을 반환한다.

    equipment: 장비 이름(예: '절단기'), 또는 None(장비 조건 없음)
    day: '수', '목', '금' 중 하나
    """
    if day not in DAYS:
        raise ValueError("요일은 수, 목, 금 중 하나로 입력하세요.")
    if equipment is not None and not isinstance(equipment, str):
        raise ValueError("장비 이름은 문자열 또는 None으로 입력하세요.")

    _, teams = _load_data()
    result = []
    for team, info in teams.items():
        if day not in info["available_days"]:
            continue
        if equipment is not None and equipment not in info["equipment"]:
            continue
        result.append({
            "team": team,
            "workers": info["workers"],
            "capacity_kg": info["capacity_kg"],
        })
    return result


def check_plan(plan, workers=None):
    """수정된 전체 계획이 인원, 처리량, 작업 가능 요일, 금요일 마감을 지키는지 검사한다.

    plan: A/B/C 등 모든 구역의 배정 목록. 각 행은 zone, team, day, part.
    workers: 변경된 팀의 인원만 입력. 예: {"1팀": 3}
    반환: {"ok": bool, "problems": [한국어 오류 문장, ...]}
    """
    zones, teams = _load_data()
    problems = []
    if workers is None:
        workers = {}
    if not isinstance(workers, dict):
        return {"ok": False, "problems": ["workers는 팀별 인원을 담은 딕셔너리여야 합니다."]}
    if not isinstance(plan, list):
        return {"ok": False, "problems": ["plan은 전체 작업 목록이어야 합니다."]}

    # 기존 인원과 변경된 인원으로 팀별 하루 처리량을 계산한다.
    # 예: 4명 300kg -> 3명 225kg
    capacity = {}
    try:
        for team in workers:
            if team not in teams:
                raise ValueError(f"등록되지 않은 팀입니다: {team}")
        for team, info in teams.items():
            current = _workers(workers.get(team, info["workers"]),
                               f"{team} 인원", allow_zero=True)
            capacity[team] = info["capacity_kg"] * current / info["workers"]
    except ValueError as error:
        return {"ok": False, "problems": [str(error)]}

    # 같은 팀이 같은 날 여러 구역을 맡으면 무게를 합산한다.
    daily_loads = {}
    morning_loads = {}
    seen_zones = set()

    for index, job in enumerate(plan, start=1):
        if not isinstance(job, dict) or not all(
            isinstance(job.get(key), str) for key in ("zone", "team", "day", "part")
        ):
            problems.append(f"{index}번째 계획에 zone, team, day, part 문자열이 필요합니다.")
            continue

        zone = job["zone"]
        team = job["team"]
        day = job["day"]
        part = job["part"]

        if zone not in zones:
            problems.append(f"등록되지 않은 구역입니다: {zone}")
            continue
        if zone in seen_zones:
            problems.append(f"{zone}구역이 중복 배정되었습니다.")
            continue
        seen_zones.add(zone)

        if team not in teams:
            problems.append(f"{zone}구역: 등록되지 않은 팀입니다: {team}")
            continue
        if day not in DAYS:
            problems.append(f"{zone}구역: 작업일은 수~금이어야 하며 금요일 마감입니다.")
            continue
        if day not in teams[team]["available_days"]:
            problems.append(f"{team}은 {DAYS[day]}에 작업할 수 없습니다.")
            continue
        if part not in ("종일", "오전"):
            problems.append(f"{zone}구역: part는 종일 또는 오전이어야 합니다.")
            continue

        kg = zones[zone]
        key = (team, day)
        daily_loads[key] = daily_loads.get(key, 0.0) + kg
        if part == "오전":
            morning_loads[key] = morning_loads.get(key, 0.0) + kg

    # 수정안에서 구역 하나를 빼서 처리량 검사를 통과하지 못하게 한다.
    for zone in zones:
        if zone not in seen_zones:
            problems.append(f"{zone}구역의 수거 계획이 누락되었습니다.")

    # 팀별 하루 한도 검사
    for (team, day), kg in daily_loads.items():
        limit = capacity[team]
        if kg > limit + 1e-9:
            problems.append(f"{team} {DAYS[day]} {kg:g}kg, 한도 {limit:g}kg 초과")

    # 오전 작업은 하루 한도의 절반만 가능하다.
    # 오전 배정이 여러 개면 합산하여 오전 한도를 검사한다.
    for (team, day), kg in morning_loads.items():
        limit = capacity[team] / 2
        if kg > limit + 1e-9:
            problems.append(f"{team} {DAYS[day]} 오전 {kg:g}kg, 한도 {limit:g}kg 초과")

    return {"ok": not problems, "problems": problems}


if __name__ == "__main__":
    # 문서 속 가상 예시로 확인한다. 실제 data 파일을 수정하거나 저장하지 않는다.
    import json
    from copy import deepcopy

    def show(label, result):
        print(f"\n{label}")
        print(json.dumps(result, ensure_ascii=False, indent=2))

    show("1. 절단기 보유 팀", find_team("절단기", "금"))

    overload_plan = deepcopy(INITIAL_PLAN)
    overload_plan[0]["team"] = "3팀"
    show("2. 3팀에 A와 C를 모두 배정", check_plan(overload_plan, {"1팀": 3}))

    swapped_plan = deepcopy(INITIAL_PLAN)
    swapped_plan[0]["team"] = "3팀"
    swapped_plan[2]["team"] = "1팀"
    show("3. A와 C 담당 팀 교환", check_plan(swapped_plan, {"1팀": 3}))

    morning_plan = deepcopy(INITIAL_PLAN)
    morning_plan[0]["part"] = "오전"
    show("4. A구역 금요일 오전 수거", check_plan(morning_plan))

    thursday_plan = deepcopy(INITIAL_PLAN)
    thursday_plan[0]["day"] = "목"
    show("5. A구역 목요일 종일 수거", check_plan(thursday_plan))
