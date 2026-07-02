# -*- coding: utf-8 -*-
"""
채널 리포트 + 앱스플라이어 데이터를 일별 파일(data/channel/YYYY-MM-DD.csv,
data/appsflyer/YYYY-MM-DD.csv)로 관리하고, 실행할 때마다 두 폴더 전체를
다시 스캔해서 merged_data.csv를 새로 생성한다.

새 날짜 데이터 추가 방법:
  data/channel/2025-01-02.csv, data/appsflyer/2025-01-02.csv 처럼
  "YYYY-MM-DD.csv" 이름으로 각 폴더에 넣고 이 스크립트를 다시 실행하면 된다.
"""
import glob
import os
import sys

import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CHANNEL_DIR = os.path.join(BASE_DIR, "data", "channel")
APPSFLYER_DIR = os.path.join(BASE_DIR, "data", "appsflyer")
OUTPUT_PATH = os.path.join(BASE_DIR, "merged_data.csv")

# 채널 리포트의 "채널" 값 -> 앱스플라이어 "미디어소스" 값 매핑
CHANNEL_TO_MEDIA_SOURCE = {
    "구글": "googleadwords_int",
    "메타": "Facebook Ads",
    "네이버": "naver_search",
}

JOIN_KEYS = ["일", "미디어소스", "캠페인", "그룹", "소재"]


def load_and_concat(folder):
    paths = sorted(glob.glob(os.path.join(folder, "*.csv")))
    if not paths:
        return pd.DataFrame(), []
    frames = []
    for p in paths:
        df = pd.read_csv(p, encoding="utf-8-sig")
        df["_source_file"] = os.path.basename(p)
        frames.append(df)
    return pd.concat(frames, ignore_index=True), paths


def main():
    channel_df, channel_files = load_and_concat(CHANNEL_DIR)
    af_df, af_files = load_and_concat(APPSFLYER_DIR)

    print(f"[channel] {len(channel_files)}개 파일 스캔: {[os.path.basename(p) for p in channel_files]}")
    print(f"[appsflyer] {len(af_files)}개 파일 스캔: {[os.path.basename(p) for p in af_files]}")

    if channel_df.empty:
        print("channel 데이터가 없어 종료합니다.")
        sys.exit(1)

    channel_df["미디어소스"] = channel_df["채널"].map(CHANNEL_TO_MEDIA_SOURCE)
    unmapped = channel_df[channel_df["미디어소스"].isna()]["채널"].unique()
    if len(unmapped) > 0:
        print(f"경고: 매핑되지 않은 채널이 있습니다 -> {list(unmapped)}. CHANNEL_TO_MEDIA_SOURCE 에 추가하세요.")

    af_df = af_df.rename(columns={
        "클릭": "클릭_af",
        "회원가입": "회원가입_af",
        "구매": "구매_af",
        "구매매출": "구매매출_af",
    })
    af_df = af_df.drop(columns=["_source_file"], errors="ignore")

    merged = channel_df.merge(af_df, on=JOIN_KEYS, how="left", indicator=True)

    matched = (merged["_merge"] == "both").sum()
    unmatched = (merged["_merge"] == "left_only").sum()
    print(f"병합 결과: 총 {len(merged)}행, 매칭 {matched}행, 앱스플라이어 매칭 실패 {unmatched}행")
    merged = merged.drop(columns=["_merge", "_source_file"], errors="ignore")

    # 파생 지표
    merged["CTR"] = (merged["클릭"] / merged["노출"]).round(4)
    merged["CVR"] = (merged["구매"] / merged["클릭"]).round(4)
    merged["CPA"] = (merged["비용"] / merged["구매"]).round(0)
    merged["ROAS"] = (merged["구매매출"] / merged["비용"] * 100).round(1)

    merged["CVR_af"] = (merged["구매_af"] / merged["클릭_af"]).round(4)
    merged["ROAS_af"] = (merged["구매매출_af"] / merged["비용"] * 100).round(1)

    merged.to_csv(OUTPUT_PATH, encoding="utf-8-sig", index=False)
    print(f"저장 완료: {OUTPUT_PATH} ({len(merged)}행)")


if __name__ == "__main__":
    main()
