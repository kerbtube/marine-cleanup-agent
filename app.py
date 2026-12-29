# -*- coding: utf-8 -*-
# 3팀 / Streamlit 화면 담당: 작업 요청, 추천 배정, 승인, 수거 실적 표시
# python -m streamlit run app.py
# 기본 Mock 모드는 세션에서만 기록하며 실제 수거 관측 및 계약 정보가 아니다.
from copy import deepcopy
from html import escape

import folium
import requests
import streamlit as st
from streamlit_folium import st_folium


from data import MOCK_DATA, get_jobs, get_companies, complete_job, summarize_jobs
from routing import calculate_priority, plan_dispatch, approve_assignment

DEFAULT_API_URL = "http://127.0.0.1:8000"

def request_api(method: str, path: str, payload: dict | None = None):
    """FastAPI와 통신한다. API 키는 프론트엔드에 넣지 않고 백엔드에서 관리한다."""
    # 공통 함수 명세(docs/interface.md)의 API를 사용한다.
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



def main():
    st.set_page_config(page_title="해양폐기물 작업 배정", layout="wide")
    st.title("해양폐기물 수거 작업 배정 및 실적관리")
    st.warning("시연용 가상 데이터 · 실제 업체 계약/해상 항행 지시 아님")
    mode = st.sidebar.radio("연결 방식", ["Mock", "FastAPI"])
    st.session_state.api_url = st.sidebar.text_input("API 주소", DEFAULT_API_URL)
    if "jobs" not in st.session_state:
        st.session_state.jobs = get_jobs()
        st.session_state.companies = get_companies()
    if mode == "Mock" and st.sidebar.button("시연 초기화"):
        st.session_state.jobs = get_jobs()
        st.session_state.companies = get_companies()
        st.rerun()
    try:
        if mode == "Mock":
            regions = calculate_priority(deepcopy(MOCK_DATA))
            jobs, companies = st.session_state.jobs, st.session_state.companies
            plan = plan_dispatch(regions, jobs, companies)
            report = summarize_jobs(jobs)
        else:
            regions = request_api("GET", "/regions")
            jobs = request_api("GET", "/jobs")
            companies = request_api("GET", "/companies")
            plan = request_api("POST", "/dispatch/preview")
            report = request_api("GET", "/report")
        cols = st.columns(4)
        for c, (label, key) in zip(cols, [("배정 대기", "requested"), ("배정 완료", "assigned"),
                                          ("수거 완료", "completed"), ("누적 수거량(kg)", "collected_kg")]):
            c.metric(label, report[key])
        tab1, tab2, tab3 = st.tabs(["구역·작업 현황", "업체 배정", "수거 완료 보고"])
        with tab1:
            render_priority_table(regions)
            render_map(regions)
            st.subheader("작업 요청 현황")
            st.dataframe(jobs, hide_index=True)
        with tab2:
            st.subheader("기존 계약 업체 및 작업 가능 범위")
            st.dataframe(companies, hide_index=True)
            st.subheader("추천 배정안")
            st.caption("추천은 승인 전까지 작업 상태를 변경하지 않습니다.")
            if plan["assignments"]:
                st.dataframe(plan["assignments"], hide_index=True)
                choices = {f"{a['job_id']} → {a['company_id']}": a for a in plan["assignments"]}
                selected = choices[st.selectbox("승인할 배정", list(choices))]
                if st.button("담당자 승인"):
                    payload = {k: selected[k] for k in ("job_id", "company_id")}
                    if mode == "Mock":
                        approve_assignment(regions, jobs, companies, **payload)
                    else:
                        request_api("POST", "/dispatch/approve", payload)
                    st.rerun()
            else:
                st.info("추천 가능한 신규 배정이 없습니다.")
            if plan["unassigned"]:
                st.subheader("미배정 사유")
                st.dataframe(plan["unassigned"], hide_index=True)
        with tab3:
            assigned = [j["job_id"] for j in jobs if j["status"] == "assigned"]
            if assigned:
                with st.form("completion"):
                    job_id = st.selectbox("완료할 작업", assigned)
                    kg = st.number_input("실측 수거량(kg)", min_value=0.0, step=1.0)
                    note = st.text_area("작업 메모")
                    if st.form_submit_button("완료 보고 등록"):
                        payload = {"job_id": job_id, "collected_kg": kg, "note": note}
                        if mode == "Mock":
                            complete_job(jobs, **payload)
                        else:
                            request_api("POST", "/collections", payload)
                        st.rerun()
            else:
                st.info("승인된 작업이 없습니다.")
            st.dataframe([j for j in jobs if j["status"] == "completed"], hide_index=True)
        st.subheader("현장 안내")
        st.caption("초기 버전: 규칙 기반 설명. 자연어 LangGraph 연동은 agent.py 담당 작업.")
        question = st.text_input("작업 배정 또는 미배정 사유 조회")
        if st.button("조회") and question.strip():
            if mode == "Mock":
                st.json(plan)
            else:
                st.write(request_api("POST", "/chat", {"message": question})["answer"])
    except (ValueError, requests.RequestException, KeyError) as exc:
        st.error(f"처리 실패: {exc}")


if __name__ == "__main__":
    main()
