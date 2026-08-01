# =========================================================
#  그린박스 피플 애널리틱스 — 조직 리스크 대시보드 (L2)
#  인사데이터 + HR챗봇 대화로그로 번아웃·이탈 징후를 찾는다
# =========================================================

import streamlit as st
import pandas as pd
from pathlib import Path

# ---- 1. 화면 기본 설정 ----
st.set_page_config(page_title="그린박스 리스크 대시보드", page_icon="📊", layout="wide")

# ---- 2. 데이터 불러오기 (한 번만 읽고 기억) ----
@st.cache_data
def load_data():
    here = Path(__file__).parent
    hr = pd.read_csv(here / "hr_data.csv")
    chat = pd.read_csv(here / "chat_log.csv")
    chat["날짜"] = pd.to_datetime(chat["날짜"])
    return hr, chat

hr, chat = load_data()

# ---- 3. 챗봇 질문을 '주제'로 분류 ----
#  사람이 인사팀에 직접 못 하는 말을 챗봇에는 한다 → 그게 신호다
RISK_TOPICS = {                                    # 위험 신호 주제
    "이직·퇴사": ["퇴사", "퇴직", "이직", "경력증명서"],
    "번아웃·심리": ["번아웃", "지치", "상담"],
    "휴직 문의": ["무급휴직", "휴직 신청"],
    "야근·수당": ["시간외수당", "야근"],
}
NORMAL_TOPICS = {                                  # 일반 문의 주제
    "연차": ["연차"],
    "육아휴직": ["육아휴직"],
    "재택근무": ["재택"],
    "건강검진": ["건강검진"],
    "복리후생": ["복지포인트", "교육비", "점심시간"],
    "경조사·병가": ["경조사", "병가"],
}

def classify(question):
    """질문 한 줄을 주제 이름과 위험 여부로 바꿔준다"""
    for topic, words in RISK_TOPICS.items():
        if any(w in question for w in words):
            return topic, True
    for topic, words in NORMAL_TOPICS.items():
        if any(w in question for w in words):
            return topic, False
    return "기타", False

chat[["주제", "위험신호"]] = chat["질문"].apply(lambda q: pd.Series(classify(q)))

# ---- 4. 사이드바: 판정 기준을 직접 조절 ----
with st.sidebar:
    st.header("📊 리스크 대시보드")
    st.write("인사데이터와 HR챗봇 대화로그를 합쳐 번아웃·이탈 징후 부서를 찾습니다.")

    st.markdown("---")
    st.markdown("**위험 판정 기준 (조절 가능)**")
    limit_overtime = st.slider("월평균 야근시간 ≥", 10, 45, 30, help="이 시간을 넘으면 위험 신호 1개")
    limit_leave    = st.slider("연차 소진율 ≤ (%)", 10, 80, 30, help="이 비율보다 낮으면 위험 신호 1개")
    limit_score    = st.slider("인사평가 점수 ≤", 2.0, 4.5, 3.0, step=0.1)
    limit_risk_q   = st.slider("위험 질의 비율 ≥ (%)", 10, 60, 30)

    st.markdown("---")
    st.caption("⚠️ 가상 데이터 기반 학습·포트폴리오용이며, 실제 인사 판단 자료가 아닙니다.")

# ---- 5. 부서별로 묶어서 요약 만들기 ----
dept = hr.groupby("부서").agg(
    인원=("사번", "count"),
    평균야근=("월평균야근시간", "mean"),
    평균연차소진율=("연차소진율", "mean"),
    평균평가점수=("인사평가점수", "mean"),
).round(1).reset_index()

# 부서별 챗봇 질의 수 · 위험 질의 수 붙이기
q = chat.groupby("부서").agg(질의수=("질문", "count"), 위험질의=("위험신호", "sum")).reset_index()
dept = dept.merge(q, on="부서", how="left").fillna(0)
dept["위험질의비율"] = (dept["위험질의"] / dept["질의수"] * 100).round(1)

# 신호 4개 중 몇 개에 걸리는지 세기
dept["위험신호수"] = (
    (dept["평균야근"] >= limit_overtime).astype(int)
    + (dept["평균연차소진율"] <= limit_leave).astype(int)
    + (dept["평균평가점수"] <= limit_score).astype(int)
    + (dept["위험질의비율"] >= limit_risk_q).astype(int)
)
dept["판정"] = dept["위험신호수"].map(lambda n: "🔴 위험" if n >= 3 else ("🟡 주의" if n == 2 else "🟢 양호"))
dept = dept.sort_values("위험신호수", ascending=False)

# ---- 6. 제목 + 상단 요약 지표 ----
st.title("📊 그린박스 조직 리스크 대시보드")
st.caption("인사데이터(40명 · 8개 부서) × HR챗봇 대화로그(93건 · 2026년 7월)")

danger = dept[dept["판정"] == "🔴 위험"]["부서"].tolist()
warn   = dept[dept["판정"] == "🟡 주의"]["부서"].tolist()

c1, c2, c3, c4 = st.columns(4)
c1.metric("전체 인원", f"{len(hr)}명")
c2.metric("평균 야근시간", f"{hr['월평균야근시간'].mean():.1f}h")
c3.metric("평균 연차소진율", f"{hr['연차소진율'].mean():.1f}%")
c4.metric("위험 부서", f"{len(danger)}개", f"주의 {len(warn)}개", delta_color="off")

# ---- 7. 자동 진단 문장 ----
if danger:
    top = dept.iloc[0]
    st.error(
        f"**🔴 {', '.join(danger)}에서 이탈·번아웃 징후가 감지되었습니다.**\n\n"
        f"- 월평균 야근 **{top['평균야근']}시간** (전사 평균 {hr['월평균야근시간'].mean():.1f}h)\n"
        f"- 연차 소진율 **{top['평균연차소진율']}%** (전사 평균 {hr['연차소진율'].mean():.1f}%)\n"
        f"- 인사평가 평균 **{top['평균평가점수']}점**\n"
        f"- 챗봇 질의 {int(top['질의수'])}건 중 **{int(top['위험질의'])}건({top['위험질의비율']}%)이 "
        f"이직·번아웃·휴직 관련**"
    )
else:
    st.success("현재 기준으로 위험 판정 부서가 없습니다. 사이드바에서 기준을 조절해 보세요.")

st.markdown("---")

# ---- 8. 산점도: 야근 × 연차소진율 ----
left, right = st.columns([1, 1])

with left:
    st.subheader("① 야근 × 연차 소진율")
    st.caption("오른쪽 아래로 갈수록 위험 — 많이 일하는데 쉬지도 못하는 상태")
    st.scatter_chart(
        hr, x="월평균야근시간", y="연차소진율", color="부서",
        x_label="월평균 야근시간 (h)", y_label="연차 소진율 (%)", height=380,
    )

with right:
    st.subheader("② 부서별 평균 위치")
    st.caption("개인 편차를 지우고 부서 단위로 보면 패턴이 더 뚜렷합니다")
    st.scatter_chart(
        dept, x="평균야근", y="평균연차소진율", color="부서", size="인원",
        x_label="부서 평균 야근시간 (h)", y_label="부서 평균 연차 소진율 (%)", height=380,
    )

# ---- 9. 막대그래프: 챗봇 질문 주제 ----
st.markdown("---")
left2, right2 = st.columns([1, 1])

with left2:
    st.subheader("③ 챗봇 질문 주제 TOP")
    st.caption("직원들이 실제로 무엇을 궁금해했는가")
    topic_count = chat["주제"].value_counts().rename_axis("주제").reset_index(name="건수")
    st.bar_chart(topic_count, x="주제", y="건수", horizontal=True, height=380)

with right2:
    st.subheader("④ 부서별 위험 질의 건수")
    st.caption("이직·번아웃·휴직·야근 관련 질문만 추린 것")
    risk_by_dept = (
        chat[chat["위험신호"]].groupby(["부서", "주제"]).size()
        .reset_index(name="건수")
    )
    st.bar_chart(risk_by_dept, x="부서", y="건수", color="주제", height=380)

# ---- 10. 부서별 종합 표 ----
st.markdown("---")
st.subheader("⑤ 부서별 종합 진단표")
st.dataframe(
    dept[["판정", "부서", "인원", "평균야근", "평균연차소진율",
          "평균평가점수", "질의수", "위험질의", "위험질의비율", "위험신호수"]],
    hide_index=True, width="stretch",
    column_config={
        "평균야근": st.column_config.NumberColumn("평균 야근(h)", format="%.1f"),
        "평균연차소진율": st.column_config.ProgressColumn("연차 소진율", format="%.1f%%", min_value=0, max_value=100),
        "평균평가점수": st.column_config.NumberColumn("평가 점수", format="%.2f"),
        "위험질의비율": st.column_config.NumberColumn("위험 질의 비율", format="%.1f%%"),
        "위험신호수": st.column_config.NumberColumn("걸린 신호", help="4개 기준 중 몇 개에 걸렸는지"),
    },
)

# ---- 11. 원본 데이터 (접어두기) ----
with st.expander("📁 원본 데이터 보기"):
    t1, t2 = st.tabs(["인사데이터 (40명)", "챗봇 대화로그 (93건)"])
    with t1:
        st.dataframe(hr, hide_index=True, width="stretch")
    with t2:
        st.dataframe(
            chat[["날짜", "부서", "질문", "주제", "위험신호"]].sort_values("날짜"),
            hide_index=True, width="stretch",
        )
