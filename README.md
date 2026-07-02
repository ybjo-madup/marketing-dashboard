# 마케팅 채널 대시보드

채널 리포트 + 앱스플라이어 데이터를 조인·전처리해서 EDA/인사이트를 보는 Streamlit 대시보드.

⚠️ 이 저장소에는 **샘플 데이터(2025-01-01)만** 포함되어 있습니다. 실제 성과 데이터는 `.gitignore`로 제외되어 있으니, 로컬/서버에서 `data/channel/`, `data/appsflyer/`에 실제 CSV를 넣고 `python preprocess.py`를 실행해 갱신하세요.

## 실행

```bash
pip install -r requirements.txt
python preprocess.py
streamlit run dashboard.py
```

## 구조

- `data/channel/YYYY-MM-DD.csv`, `data/appsflyer/YYYY-MM-DD.csv` — 일별 원본 데이터
- `preprocess.py` — 두 데이터를 조인·전처리해서 `merged_data.csv` 생성
- `dashboard.py` — Streamlit 대시보드 (오늘의 페이싱 / 채널·캠페인 상세 / 소재 랭킹)
- `CONVENTIONS.md` — 네이밍 컨벤션, 조인 규칙, 지표 공식, 인사이트 판단 기준
