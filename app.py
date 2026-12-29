# -*- coding: utf-8 -*-
# 해양쓰레기 수거 우선순위 안내 에이전트 / 3팀
# 담당: 박수아 (Streamlit UI · Folium 지도)
# 최초 설치: python -m pip install streamlit folium streamlit-folium requests
# 실행: python -m streamlit run app.py
# 백엔드 및 다른 팀원의 파일이 없어도 기본 Mock 모드로 개발 가능하다.
# Mock 모드의 수치·답변은 가상 예시이며 실제 LLM 호출이나 수거 기록 저장은 하지 않는다.

from copy import deepcopy
from html import escape

import folium
import requests
import streamlit as st
from streamlit_folium import st_folium


# 공통 스키마 + routing.py가 추가하는 priority_score, rank.
# 독립 개발을 위해 여기에는 고정 예시를 넣었다. 실제 모드에서는 FastAPI 결과만 사용한다.
# 앞서 제안한 가상 데이터와 초기 가중치(70:30)를 사용한 값이다.
MOCK_REGIONS = [
    {"region_id": "A01", "name": "수거구역 A", "latitude": 35.150,
     "longitude": 129.120, "density": 0.85, "accessibility": 0.70,
     "source": "mock", "priority_score": 80.5, "rank": 1},
    {"region_id": "A03", "name": "수거구역 C", "latitude": 35.145,
     "longitude": 129.125, "density": 0.95, "accessibility": 0.30,
     "source": "mock", "priority_score": 75.5, "rank": 2},
    {"region_id": "A02", "name": "수거구역 B", "latitude": 35.155,
     "longitude": 129.130, "density": 0.60, "accessibility": 0.90,
     "source": "mock", "priority_score": 69.0, "rank": 3},
]

# routing.py 초기 구현에 같은 Mock 입력과 3km 제한을 넣어 얻은 고정 예시.
# 실제 모드에서는 이 값을 사용하지 않으며, 실제 항행 안전이 확인된 경로가 아니다.
MOCK_ROUTE = {
    "ordered_region_ids": ["A01", "A03"],
    "total_distance_km": 2.2385,
    "skipped_region_ids": ["A02"],
    "start": {"latitude": 35.150, "longitude": 129.115},
    "return_to_start": True,
    "method": "priority_greedy_haversine"
}

DEFAULT_API_URL = "http://127.0.0.1:8000"


def request_api(method: str, path: str, payload: dict | None = None):
    """FastAPI와 통신한다. API 키는 프론트엔드에 넣지 않고 백엔드에서 관리한다."""
    # 형님(agent.py 담당자)과 합의할 초기 엔드포인트 명세:
    # GET  /regions     -> list[dict] (우선순위가 포함된 구역 데이터)
    # POST /chat        <- {'message': str}
    #                    -> {'answer': str, 'regions': list[dict], 'route': dict | None}
    #                    regions/route를 생략하면 UI는 기존 표시값을 유지한다.
    # POST /collections <- {'region_id': str, 'note': str}
    #                    -> {'status': 'ok'} (실제로 수거 기록을 저장한 경우)
    url = st.session_state.api_url.rstrip("/") + path
    kwargs = {"json": payload} if payload is not None else {}
    # API 서버가 응답하지 않을 때 무한히 기다리는 일을 막기 위해 timeout을 지정한다.
    response = requests.request(method, url, timeout=90, **kwargs)
    response.raise_for_status()
    return response.json()


def _format_value(value, digits=2) -> str:
    # 데이터가 아직 확보되지 않은 경우 0이나 임의의 값으로 표현하지 않는다.
    return "미확인" if value is None else f"{value:.{digits}f}"


def _coordinates(point: dict) -> list[float]:
    # Folium 좌표 순서: [위도, 경도]. GeoJSON 배열([경도, 위도])과 다르다.
    return [point["latitude"], point["longitude"]]


def render_priority_table(regions):
    """백엔드에서 제공한 점수와 순위를 보여준다. UI에서 다시 점수를 만들지 않는다."""
    if not regions:
        st.info("표시할 구역 데이터가 없습니다.")
        return
    rows = []
    for region in sorted(regions, key=lambda r: (r.get("rank") is None, r.get("rank") or 0)):
        rows.append({
            "순위": region.get("rank"), "구역": region["region_id"], "이름": region["name"],
            "밀집도(0~1)": region["density"], "접근성(0~1)": region["accessibility"],
            "점수(100점)": region.get("priority_score"), "출처": region["source"]
        })
    st.dataframe(rows, hide_index=True, use_container_width=True)


def render_map(regions, route=None):
    """밀집도를 색과 크기로 표현하고, 전달받은 방문 순서를 지도에 표시한다."""
    if not regions:
        st.info("지도에 표시할 데이터가 없습니다.")
        return

    points = [_coordinates(region) for region in regions]
    center = [sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points)]
    map_view = folium.Map(location=center, zoom_start=13, control_scale=True)
    by_id = {region["region_id"]: region for region in regions}

    # 밀집도가 높을수록 커지고 빨간색에 가까워지는 원형 마커.
    # 이 마커의 크기는 표시용 지표이며 실제 쓰레기 오염 면적을 나타내지 않는다.
    for region in regions:
        density = region["density"]
        if density is None:
            color, radius = "gray", 6
        else:
            color = "red" if density >= 0.75 else "orange" if density >= 0.4 else "green"
            radius = 6 + 12 * density

        # 실제 데이터의 텍스트를 HTML 팝업에 넣을 때 escape하여 표시한다.
        popup = (f"{escape(region['name'])} ({escape(region['region_id'])})<br>"
                 f"밀집도: {_format_value(density)}<br>"
                 f"접근성: {_format_value(region['accessibility'])}<br>"
                 f"우선순위 점수: {_format_value(region.get('priority_score'), 1)}<br>"
                 f"출처: {escape(region['source'])}")
        folium.CircleMarker(
            location=_coordinates(region), radius=radius, color=color,
            fill=True, fill_opacity=0.65, popup=folium.Popup(popup, max_width=280),
            tooltip=escape(f"{region['region_id']} / {region['name']}")
        ).add_to(map_view)

    if route:
        # routing.py에서 받은 ID 순서로 좌표를 연결한다.
        # UI에서 자체적으로 다른 방문 순서를 계산하지 않는다.
        ordered_ids = route.get("ordered_region_ids", [])
        missing = [region_id for region_id in ordered_ids if region_id not in by_id]
        if missing:
            # 참조 데이터가 불일치할 때 일부 구역을 몰래 생략하여 선을 그리지 않는다.
            st.warning(f"경로와 구역 데이터가 일치하지 않습니다: {missing}")
        elif ordered_ids:
            route_points = [_coordinates(by_id[region_id]) for region_id in ordered_ids]
            start = route.get("start")
            if start:
                start_point = _coordinates(start)
                route_points.insert(0, start_point)
                folium.Marker(start_point, tooltip="출발지", icon=folium.Icon(color="blue")).add_to(map_view)
                if route.get("return_to_start", False):
                    route_points.append(start_point)

            # 좌표 연결선은 실제 배가 다닐 수 있는 항로가 아니다.
            if len(route_points) >= 2:
                folium.PolyLine(route_points, color="#2463A0", weight=4, dash_array="8,6",
                                tooltip="추천 방문 순서 (직선 연결)").add_to(map_view)
            for number, region_id in enumerate(ordered_ids, start=1):
                folium.Marker(_coordinates(by_id[region_id]),
                              tooltip=f"{number}번 방문: {escape(region_id)}").add_to(map_view)

        distance = route.get("total_distance_km")
        st.caption(f"방문 순서: {' → '.join(ordered_ids) if ordered_ids else '없음'} | "
                   f"예상 직선거리: {_format_value(distance, 2)} km")
        skipped = route.get("skipped_region_ids", [])
        if skipped:
            st.caption(f"이번 추천에서 제외된 구역: {', '.join(skipped)}")
        st.caption("실제 해상 항행 경로가 아닌 좌표 기반 방문 순서 시안입니다.")

    # TODO(담당자): 지도 확대·축소, 표시 정보, 범례, 구역별 UI를 개선한다.
    # basemap 타일(OpenStreetMap)은 브라우저에서 인터넷 연결이 필요할 수 있다.
    st_folium(map_view, use_container_width=True, height=450, returned_objects=[])
    st.caption("밀집도: 빨강(높음) · 주황(중간) · 초록(낮음) · 회색(미확인)")


def render_chat():
    """채팅 입력과 답변을 연결한다. 대화 이력은 화면 세션에 표시한다."""
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.write(message["content"])

    prompt = st.chat_input("어디부터 수거하면 좋을까요?")
    if not prompt:
        return

    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.write(prompt)

    try:
        if st.session_state.mode == "mock":
            # 질문 내용에 대한 실제 추론이 아니다. 채팅과 지도 연결 확인용 고정 응답이다.
            result = {"answer": "[Mock / 고정 예시] A01을 먼저 방문한 뒤 A03을 방문합니다. "
                                "이 답변은 LLM이 생성하지 않았습니다.",
                      "regions": deepcopy(MOCK_REGIONS), "route": deepcopy(MOCK_ROUTE)}
        else:
            with st.spinner("에이전트 응답 대기 중..."):
                result = request_api("POST", "/chat", {"message": prompt})
        if not isinstance(result, dict) or not isinstance(result.get("answer"), str):
            raise ValueError("/chat 응답에 문자열 answer가 필요합니다.")
        if "regions" in result and not isinstance(result["regions"], list):
            raise ValueError("/chat regions는 리스트여야 합니다.")
        if "route" in result and result["route"] is not None and not isinstance(result["route"], dict):
            raise ValueError("/chat route는 dict 또는 null이어야 합니다.")
        if "regions" in result:
            st.session_state.regions = result["regions"]
        if "route" in result:
            st.session_state.route = result["route"]
        answer = result["answer"]
    except (requests.RequestException, ValueError) as error:
        # 서버 실패 시 Mock 답변을 실제 답변처럼 출력하지 않는다.
        answer = f"백엔드 응답 오류: {error}"

    st.session_state.messages.append({"role": "assistant", "content": answer})
    with st.chat_message("assistant"):
        st.write(answer)


def render_collection_form(regions):
    """현장 수거 완료 기록 UI. Mock 모드의 기록은 현재 화면 세션에만 보관한다."""
    if not regions:
        return
    labels = {region["region_id"]: region["name"] for region in regions}
    with st.form("collection_form"):
        region_id = st.selectbox("수거 완료 구역", list(labels), format_func=lambda x: f"{x} - {labels[x]}")
        note = st.text_input("특이사항 (선택)")
        submitted = st.form_submit_button("수거 완료 기록")
    if submitted:
        record = {"region_id": region_id, "note": note}
        try:
            if st.session_state.mode == "api":
                result = request_api("POST", "/collections", record)
                if not isinstance(result, dict) or result.get("status") != "ok":
                    raise ValueError("서버의 저장 성공 응답을 확인할 수 없습니다.")
                st.success("백엔드에 수거 완료 기록이 저장되었습니다.")
            else:
                st.session_state.mock_records.append(record)
                st.success("Mock 기록 추가 완료 (현재 세션에만 보관).")
        except (requests.RequestException, ValueError) as error:
            st.error(f"수거 기록 저장 실패: {error}")
    if st.session_state.mode == "mock" and st.session_state.mock_records:
        st.dataframe(st.session_state.mock_records, hide_index=True)


def main():
    # Streamlit은 상호작용할 때 스크립트를 다시 실행하므로 session_state에 상태를 보관한다.
    st.set_page_config(page_title="해양쓰레기 수거 안내", layout="wide")
    st.title("해양쓰레기 수거 안내")

    with st.sidebar:
        mode = st.radio("데이터 연결", ["mock", "api"],
                        format_func=lambda x: "Mock (독립 개발)" if x == "mock" else "FastAPI (통합)")
        api_url = st.text_input("백엔드 서버 주소", value=DEFAULT_API_URL, disabled=(mode == "mock"))

    connection = (mode, api_url)
    # 모드/서버가 바뀌면 기존 Mock 결과를 실제 데이터 화면에 남겨 두지 않는다.
    if st.session_state.get("connection") != connection:
        st.session_state.connection = connection
        st.session_state.mode = mode
        st.session_state.api_url = api_url
        st.session_state.regions = deepcopy(MOCK_REGIONS) if mode == "mock" else []
        st.session_state.route = None
        st.session_state.messages = []
        st.session_state.mock_records = []

    if mode == "mock":
        st.warning("Mock 모드: 가상의 데이터와 고정 답변입니다. 실제 관측 및 수거 업무용이 아닙니다.")
    elif st.button("구역 데이터 불러오기"):
        try:
            regions = request_api("GET", "/regions")
            if not isinstance(regions, list):
                raise ValueError("/regions는 list[dict]를 반환해야 합니다.")
            st.session_state.regions = regions
            st.session_state.route = None  # 이전 데이터에 대한 경로를 새 구역에 표시하지 않는다.
        except (requests.RequestException, ValueError) as error:
            st.error(f"구역 조회 실패: {error}")

    # 오른쪽 채팅을 먼저 실행하여, 이번 응답에서 바뀐 데이터가 왼쪽 지도에 바로 반영되게 한다.
    map_column, chat_column = st.columns([3, 2])
    with chat_column:
        st.subheader("현장 안내")
        render_chat()
    with map_column:
        regions = st.session_state.regions
        if mode == "api" and any(region.get("source") == "mock" for region in regions):
            st.warning("백엔드에서 전달받은 데이터에 Mock 구역이 포함되어 있습니다.")
        st.subheader("수거구역 지도")
        render_map(regions, st.session_state.route)
        st.subheader("수거 우선순위")
        render_priority_table(regions)
        st.subheader("수거 완료 기록")
        render_collection_form(regions)


# -------------------- 담당자 개선 TODO --------------------
# 1. Mock 모드로 지도/순위표/채팅/완료 기록이 보이는지 먼저 실행한다.
# 2. 구역 선택, 검색, 표시 항목 등 팀이 실제 필요로 하는 UI만 추가한다.
# 3. agent.py의 FastAPI 엔드포인트가 준비되면 API 모드로 전환해 응답 형식을 검증한다.
#    - 서버가 꺼져 있을 때, 구역이 없을 때, route=null일 때도 확인한다.
# 4. 시연 발표에서는 데이터 출처 및 실제 항행 경로가 아니라는 한계를 반드시 표시한다.
# 5. API 키를 이 파일이나 브라우저 화면, GitHub에 기록하지 않는다.
# ----------------------------------------------------------


if __name__ == "__main__":
    main()
