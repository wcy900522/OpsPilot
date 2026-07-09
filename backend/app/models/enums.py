"""Canonical enumerations shared by models, schemas and providers.

These normalise the heterogeneous resource catalogues of different clouds into
one vocabulary so the CMDB can store every asset in a single table and the UI
can filter/aggregate consistently. Adding a new cloud only means mapping its
native types onto these values.
"""
from __future__ import annotations

from enum import Enum


class CloudType(str, Enum):
    ALIYUN = "aliyun"
    TENCENT = "tencent"

    @property
    def label(self) -> str:
        return {"aliyun": "阿里云", "tencent": "腾讯云"}[self.value]


class AccountStatus(str, Enum):
    ACTIVE = "active"      # credentials verified / usable
    INVALID = "invalid"    # last connection test failed
    UNKNOWN = "unknown"    # never tested


class ResourceType(str, Enum):
    """Cloud-agnostic resource categories.

    Aliyun / Tencent native services map onto these as follows::

        ECS            -> Aliyun ECS        / Tencent CVM
        RDS            -> Aliyun RDS        / Tencent CDB
        REDIS          -> Aliyun KVStore    / Tencent Redis
        LB             -> Aliyun SLB        / Tencent CLB
        EIP            -> Aliyun EIP        / Tencent EIP
        OSS            -> Aliyun OSS        / Tencent COS
        VPC            -> Aliyun VPC        / Tencent VPC
    SECURITY_GROUP -> Aliyun SG         / Tencent SG
    K8S            -> Aliyun ACK        / Tencent TKE
    DISK           -> Aliyun Disk       / Tencent CBS
    SNAPSHOT       -> Aliyun Snapshot   / Tencent CBS Snapshot
    IMAGE          -> Aliyun Image      / Tencent CVM Image
    DNS            -> Aliyun DNS        / Tencent DNSPod
    """

    ECS = "ECS"
    RDS = "RDS"
    REDIS = "REDIS"
    LB = "LB"
    EIP = "EIP"
    OSS = "OSS"
    VPC = "VPC"
    SECURITY_GROUP = "SECURITY_GROUP"
    K8S = "K8S"
    DISK = "DISK"
    SNAPSHOT = "SNAPSHOT"
    IMAGE = "IMAGE"
    DNS = "DNS"

    @property
    def label(self) -> str:
        return {
            "ECS": "云服务器",
            "RDS": "关系型数据库",
            "REDIS": "Redis 缓存",
            "LB": "负载均衡",
            "EIP": "弹性公网IP",
            "OSS": "对象存储",
            "VPC": "专有网络",
            "SECURITY_GROUP": "安全组",
            "K8S": "容器集群",
            "DISK": "云盘",
            "SNAPSHOT": "快照",
            "IMAGE": "镜像",
            "DNS": "DNS",
        }[self.value]


class ResourceStatus(str, Enum):
    """Normalised lifecycle state used for dashboard running/stopped counters."""

    RUNNING = "Running"
    STOPPED = "Stopped"
    AVAILABLE = "Available"
    UNKNOWN = "Unknown"


class SyncStatus(str, Enum):
    RUNNING = "running"
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"


class SyncTrigger(str, Enum):
    MANUAL = "manual"
    AUTO = "auto"


class UserRole(str, Enum):
    ADMIN = "admin"
    OPERATOR = "operator"
    VIEWER = "viewer"
