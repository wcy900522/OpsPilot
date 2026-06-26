"""Region code helpers.

Maps provider region codes to friendly (Chinese) display names and groups them
for the dashboard's region statistics widget. Unknown regions fall back to the
raw code so nothing is hidden.
"""
from __future__ import annotations

from typing import Dict, List

# Curated set of regions scanned by default during sync. Kept small so syncs are
# fast; extend per-provider as needed.
ALIYUN_DEFAULT_REGIONS: List[str] = [
    "cn-hangzhou",
    "cn-beijing",
    "cn-shanghai",
    "cn-shenzhen",
    "cn-guangzhou",
    "cn-hongkong",
    "ap-southeast-1",  # Singapore
    "ap-northeast-1",  # Tokyo
]

TENCENT_DEFAULT_REGIONS: List[str] = [
    "ap-guangzhou",
    "ap-shanghai",
    "ap-beijing",
    "ap-shenzhen-fsi",
    "ap-hongkong",
    "ap-singapore",
    "ap-tokyo",
]

# Region code -> friendly label.
REGION_LABELS: Dict[str, str] = {
    # Aliyun
    "cn-hangzhou": "杭州",
    "cn-beijing": "北京",
    "cn-shanghai": "上海",
    "cn-shenzhen": "深圳",
    "cn-guangzhou": "广州",
    "cn-hongkong": "香港",
    "ap-southeast-1": "新加坡",
    "ap-northeast-1": "东京",
    # Tencent
    "ap-guangzhou": "广州",
    "ap-shanghai": "上海",
    "ap-beijing": "北京",
    "ap-shenzhen-fsi": "深圳金融",
    "ap-hongkong": "香港",
    "ap-singapore": "新加坡",
    "ap-tokyo": "东京",
}


def region_label(code: str | None) -> str:
    if not code:
        return "未知"
    return REGION_LABELS.get(code, code)
