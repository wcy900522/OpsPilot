"""Region code helpers.

Maps provider region codes to friendly (Chinese) display names and groups them
for the dashboard's region statistics widget. Unknown regions fall back to the
raw code so nothing is hidden.
"""
from __future__ import annotations

from typing import Dict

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
    # Baidu AI Cloud
    "bj": "北京",
    "bd": "保定",
    "gz": "广州",
    "su": "苏州",
    "fsh": "上海金融",
    "fwh": "武汉",
    "hkg": "香港",
    "sin": "新加坡",
    # Volcengine / Huawei Cloud
    "cn-north-4": "华北-北京四",
    "cn-east-3": "华东-上海一",
    "cn-south-1": "华南-广州",
}


def region_label(code: str | None) -> str:
    if not code:
        return "未知"
    return REGION_LABELS.get(code, code)
