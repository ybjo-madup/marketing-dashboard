# -*- coding: utf-8 -*-
import calendar
import os
from datetime import date

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(BASE_DIR, "merged_data.csv")
BUDGET_PATH = os.path.join(BASE_DIR, "data", "budget_targets.csv")
PACING_THRESHOLD = 0.10  # ±10%p 벗어나면 경고

st.set_page_config(page_title="마케팅 채널 대시보드", layout="wide")
st.title("채널 · 앱스플라이어 성과 대시보드")

if not os.path.exists(DATA_PATH):
    st.error("merged_data.csv가 없습니다. 먼저 `python preprocess.py`를 실행하세요.")
    st.stop()

df = pd.read_csv(DATA_PATH, encoding="utf-8-sig")
df["일"] = pd.to_datetime(df["일"])

# ---- 사이드바 필터 ----
st.sidebar.header("필터")
min_d, max_d = df["일"].min(), df["일"].max()
date_range = st.sidebar.date_input("날짜 범위", (min_d, max_d), min_value=min_d, max_value=max_d)
channels = st.sidebar.multiselect("채널", sorted(df["채널"].unique()), default=sorted(df["채널"].unique()))
campaigns = st.sidebar.multiselect("캠페인", sorted(df["캠페인"].unique()), default=sorted(df["캠페인"].unique()))

if isinstance(date_range, tuple) and len(date_range) == 2:
    start, end = pd.to_datetime(date_range[0]), pd.to_datetime(date_range[1])
    df = df[(df["일"] >= start) & (df["일"] <= end)]
df = df[df["채널"].isin(channels) & df["캠페인"].isin(campaigns)]

if df.empty:
    st.warning("선택한 조건에 해당하는 데이터가 없습니다.")
    st.stop()


def load_budget_targets():
    if os.path.exists(BUDGET_PATH):
        b = pd.read_csv(BUDGET_PATH, encoding="utf-8-sig")
    else:
        b = pd.DataFrame(columns=["채널", "월", "목표예산"])
    return b


def save_budget_targets(b):
    os.makedirs(os.path.dirname(BUDGET_PATH), exist_ok=True)
    b.to_csv(BUDGET_PATH, encoding="utf-8-sig", index=False)


tab1, tab2, tab3 = st.tabs(["오늘의 페이싱", "채널·캠페인 상세", "소재 랭킹"])

# =========================================================
# 탭 1: 오늘의 페이싱
# =========================================================
with tab1:
    today = date.today()
    this_month = today.strftime("%Y-%m")
    days_in_month = calendar.monthrange(today.year, today.month)[1]
    expected_ratio = today.day / days_in_month

    st.caption(f"기준일: {today.isoformat()} · 이번달({this_month}) 일할 기대 소진률 {expected_ratio*100:.1f}%")

    budget_df = load_budget_targets()
    all_channels = sorted(df["채널"].unique())

    st.subheader("월간 목표 예산 입력 (매체 기준)")
    editor_source = budget_df[budget_df["월"] == this_month].set_index("채널").reindex(all_channels).reset_index()
    editor_source = editor_source.rename(columns={"index": "채널"})
    editor_source["월"] = this_month
    editor_source["목표예산"] = editor_source["목표예산"].fillna(0)

    edited = st.data_editor(
        editor_source[["채널", "월", "목표예산"]],
        column_config={"목표예산": st.column_config.NumberColumn(format="%d")},
        disabled=["채널", "월"],
        hide_index=True,
        use_container_width=True,
        key="budget_editor",
    )

    if st.button("목표 예산 저장"):
        other_months = budget_df[budget_df["월"] != this_month]
        new_budget_df = pd.concat([other_months, edited], ignore_index=True)
        save_budget_targets(new_budget_df)
        st.success("저장했습니다.")
        st.rerun()

    st.divider()

    month_start = pd.Timestamp(today.year, today.month, 1)
    month_df = df[df["일"] >= month_start]
    cost_by_channel = month_df.groupby("채널")["비용"].sum().reset_index()

    pacing = edited.merge(cost_by_channel, on="채널", how="left")
    pacing["비용"] = pacing["비용"].fillna(0)
    pacing["실제소진률"] = pacing.apply(
        lambda r: (r["비용"] / r["목표예산"]) if r["목표예산"] else None, axis=1
    )
    pacing["차이"] = pacing["실제소진률"] - expected_ratio

    def pacing_status(row):
        if row["목표예산"] == 0 or pd.isna(row["실제소진률"]):
            return "목표 미입력"
        if row["차이"] > PACING_THRESHOLD:
            return "🔴 과소진"
        if row["차이"] < -PACING_THRESHOLD:
            return "🟡 저소진"
        return "🟢 정상"

    pacing["상태"] = pacing.apply(pacing_status, axis=1)

    total_budget = pacing["목표예산"].sum()
    total_cost_month = pacing["비용"].sum()
    st.subheader("전체 계정 소진 현황")
    a1, a2, a3 = st.columns(3)
    a1.metric("이번달 목표 예산 합계", f"{total_budget:,.0f}")
    a2.metric("이번달 누적 소진 비용", f"{total_cost_month:,.0f}")
    a3.metric(
        "전체 소진률",
        f"{(total_cost_month/total_budget*100):.1f}%" if total_budget else "-",
        delta=f"기대 {expected_ratio*100:.1f}%",
    )

    st.subheader("매체별 페이싱")
    show_cols = ["채널", "목표예산", "비용", "실제소진률", "상태"]
    display_pacing = pacing[show_cols].copy()
    display_pacing["실제소진률"] = display_pacing["실제소진률"].map(
        lambda v: f"{v*100:.1f}%" if pd.notna(v) else "-"
    )
    st.dataframe(display_pacing.sort_values("상태"), use_container_width=True, hide_index=True)

    for _, row in pacing.iterrows():
        if row["목표예산"] > 0:
            ratio = min(row["실제소진률"] or 0, 1.0)
            st.progress(ratio, text=f"{row['채널']} — {row['상태']} ({(row['실제소진률'] or 0)*100:.1f}%)")

    st.divider()
    st.subheader("전일 대비 비용 급변 캠페인")
    daily_cost = df.groupby(["일", "캠페인"])["비용"].sum().reset_index()
    last_two_days = sorted(daily_cost["일"].unique())[-2:]
    if len(last_two_days) == 2:
        pivot = daily_cost[daily_cost["일"].isin(last_two_days)].pivot(index="캠페인", columns="일", values="비용").fillna(0)
        pivot.columns = ["전일", "오늘"]
        pivot["증감률"] = ((pivot["오늘"] - pivot["전일"]) / pivot["전일"].replace(0, pd.NA) * 100).round(1)
        spike = pivot[pivot["증감률"].abs() >= 20].sort_values("증감률", ascending=False)
        if spike.empty:
            st.info("전일 대비 ±20% 이상 변동한 캠페인이 없습니다.")
        else:
            st.dataframe(spike.reset_index(), use_container_width=True, hide_index=True)
    else:
        st.info("비교할 날짜 데이터가 2일 미만입니다.")

# =========================================================
# 탭 2: 채널·캠페인 상세
# =========================================================
with tab2:
    c1, c2, c3, c4, c5 = st.columns(5)
    total_cost = df["비용"].sum()
    total_rev = df["구매매출"].sum()
    c1.metric("노출", f"{df['노출'].sum():,}")
    c2.metric("클릭", f"{df['클릭'].sum():,}")
    c3.metric("비용", f"{total_cost:,.0f}")
    c4.metric("구매", f"{df['구매'].sum():,}")
    c5.metric("ROAS", f"{(total_rev / total_cost * 100):.1f}%" if total_cost else "-")

    st.divider()

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("일자별 비용 · 구매매출 추이")
        daily = df.groupby("일")[["비용", "구매매출"]].sum().reset_index()
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=daily["일"], y=daily["비용"], name="비용", mode="lines+markers"))
        fig.add_trace(go.Scatter(x=daily["일"], y=daily["구매매출"], name="구매매출", mode="lines+markers", yaxis="y2"))
        fig.update_layout(
            xaxis=dict(title="일", type="date", tickformat="%Y-%m-%d"),
            yaxis=dict(title="비용"),
            yaxis2=dict(title="구매매출", overlaying="y", side="right"),
            legend=dict(orientation="h", yanchor="bottom", y=1.02),
        )
        st.plotly_chart(fig, use_container_width=True)

    with col2:
        st.subheader("채널별 비용 대비 ROAS")
        by_channel = df.groupby("채널").agg(비용=("비용", "sum"), 구매매출=("구매매출", "sum")).reset_index()
        by_channel["ROAS"] = (by_channel["구매매출"] / by_channel["비용"] * 100).round(1)
        by_channel["ROAS_label"] = by_channel["ROAS"].map(lambda v: f"{v:,.1f}%")
        fig2 = px.bar(by_channel, x="채널", y="ROAS", text="ROAS_label", color="채널")
        fig2.update_yaxes(ticksuffix="%")
        st.plotly_chart(fig2, use_container_width=True)

    st.subheader("매체 신고 전환 vs 앱스플라이어 어트리뷰션 전환")
    if "구매_af" in df.columns:
        comp = df.groupby("채널").agg(
            구매_채널신고=("구매", "sum"),
            구매_앱스플라이어=("구매_af", "sum"),
        ).reset_index()
        fig3 = px.bar(comp, x="채널", y=["구매_채널신고", "구매_앱스플라이어"], barmode="group")
        st.plotly_chart(fig3, use_container_width=True)
    else:
        st.info("앱스플라이어 매칭 데이터가 없습니다.")

    st.subheader("캠페인별 데이터")
    campaign_table = df.groupby(["채널", "캠페인"]).agg(
        노출=("노출", "sum"),
        클릭=("클릭", "sum"),
        비용=("비용", "sum"),
        구매=("구매", "sum"),
        구매매출=("구매매출", "sum"),
    ).reset_index()
    campaign_table["CTR"] = (campaign_table["클릭"] / campaign_table["노출"]).round(4)
    campaign_table["CVR"] = (campaign_table["구매"] / campaign_table["클릭"]).round(4)
    campaign_table["ROAS"] = (campaign_table["구매매출"] / campaign_table["비용"] * 100).round(1)
    st.dataframe(
        campaign_table.sort_values("비용", ascending=False),
        use_container_width=True,
        hide_index=True,
    )

# =========================================================
# 탭 3: 소재 랭킹
# =========================================================
with tab3:
    creative_agg = df.groupby(["채널", "캠페인", "소재"]).agg(
        노출=("노출", "sum"),
        클릭=("클릭", "sum"),
        비용=("비용", "sum"),
        구매=("구매", "sum"),
        구매매출=("구매매출", "sum"),
    ).reset_index()
    creative_agg["CTR"] = (creative_agg["클릭"] / creative_agg["노출"]).round(4)
    creative_agg["CVR"] = (creative_agg["구매"] / creative_agg["클릭"]).round(4)
    creative_agg["ROAS"] = (creative_agg["구매매출"] / creative_agg["비용"] * 100).round(1)

    st.subheader("상위 소재 (ROAS 기준)")
    top_n = st.slider("표시 개수", 3, 20, 10)
    top = creative_agg.sort_values("ROAS", ascending=False).head(top_n)
    fig_top = px.bar(top, x="소재", y="ROAS", color="채널", text=top["ROAS"].map(lambda v: f"{v:,.1f}%"))
    fig_top.update_yaxes(ticksuffix="%")
    fig_top.update_xaxes(tickangle=45)
    st.plotly_chart(fig_top, use_container_width=True)

    st.subheader("하위 소재 (ROAS 기준)")
    bottom = creative_agg.sort_values("ROAS", ascending=True).head(top_n)
    fig_bottom = px.bar(bottom, x="소재", y="ROAS", color="채널", text=bottom["ROAS"].map(lambda v: f"{v:,.1f}%"))
    fig_bottom.update_yaxes(ticksuffix="%")
    fig_bottom.update_xaxes(tickangle=45)
    st.plotly_chart(fig_bottom, use_container_width=True)

    st.subheader("전체 소재 성과 (정렬 가능)")
    st.dataframe(
        creative_agg.sort_values("비용", ascending=False),
        use_container_width=True,
        hide_index=True,
    )
