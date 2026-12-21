"""ArgoCD 管理模型"""
from datetime import datetime
from sqlalchemy import Column, String, DateTime, Text, Boolean, JSON

from app.database.base import Base

class ArgoCDApp(Base):
    """ArgoCD 应用"""
    __tablename__ = "argocd_apps"

    id = Column(String(36), primary_key=True, index=True)
    cluster_id = Column(String(36), nullable=False, index=True)
    app_name = Column(String(100), nullable=False)
    namespace = Column(String(100), nullable=False)
    repo_url = Column(String(255), nullable=False)
    target_revision = Column(String(100))  # branch, tag, commit
    path = Column(String(255))  # 应用路径
    sync_policy = Column(JSON)  # 同步策略
    health_status = Column(String(50))  # Healthy, Degraded, Unknown
    sync_status = Column(String(50))  # Synced, OutOfSync, Unknown
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class ArgoCDSync(Base):
    """ArgoCD 同步记录"""
    __tablename__ = "argocd_syncs"

    id = Column(String(36), primary_key=True, index=True)
    app_id = Column(String(36), nullable=False, index=True)
    sync_type = Column(String(20))  # manual, auto
    status = Column(String(20))  # succeeded, failed, running
    result = Column(Text)
    start_time = Column(DateTime)
    finish_time = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)

class ArgoCDSource(Base):
    """ArgoCD 源配置"""
    __tablename__ = "argocd_sources"

    id = Column(String(36), primary_key=True, index=True)
    app_id = Column(String(36), nullable=False, index=True)
    repo_url = Column(String(255), nullable=False)
    revision = Column(String(100))
    path = Column(String(255))
    helm_values = Column(Text)
    kustomize_version = Column(String(50))
    created_at = Column(DateTime, default=datetime.utcnow)
