"""发布统计模型"""
from datetime import datetime
from sqlalchemy import Column, String, DateTime, Integer, Float, Date

from app.database.base import Base

class ReleaseMetrics(Base):
    """发布指标"""
    __tablename__ = "release_metrics"

    id = Column(String(36), primary_key=True, index=True)
    metric_date = Column(Date, nullable=False, unique=True)
    total_releases = Column(Integer, default=0)  # 总发布数
    successful_releases = Column(Integer, default=0)  # 成功数
    failed_releases = Column(Integer, default=0)  # 失败数
    rollback_count = Column(Integer, default=0)  # 回滚数
    avg_release_time = Column(Float, default=0)  # 平均发布时间(秒)
    success_rate = Column(Float, default=0)  # 成功率 (0-100)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class ReleaseStats(Base):
    """发布统计"""
    __tablename__ = "release_stats"

    id = Column(String(36), primary_key=True, index=True)
    app_id = Column(String(36), index=True)
    environment = Column(String(50))
    stats_type = Column(String(50))  # daily, weekly, monthly
    stats_date = Column(Date, nullable=False)
    release_count = Column(Integer, default=0)
    success_count = Column(Integer, default=0)
    failure_count = Column(Integer, default=0)
    rollback_count = Column(Integer, default=0)
    avg_duration = Column(Float, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

class ReleaseTopStats(Base):
    """发布排行统计"""
    __tablename__ = "release_top_stats"

    id = Column(String(36), primary_key=True, index=True)
    rank_date = Column(Date, nullable=False)
    rank_type = Column(String(20))  # app, pipeline
    rank_entity_id = Column(String(36), nullable=False)  # app_id 或 pipeline_id
    rank_entity_name = Column(String(255))
    release_count = Column(Integer, default=0)
    rank_position = Column(Integer)
    created_at = Column(DateTime, default=datetime.utcnow)
