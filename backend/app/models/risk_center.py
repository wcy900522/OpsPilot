"""风险中心模型"""
from datetime import datetime
from sqlalchemy import Column, String, Integer, Float, DateTime, Text, Enum as SQLEnum
import enum

from app.database.base import Base

class RiskLevel(str, enum.Enum):
    """风险等级"""
    HIGH = "high"      # 高风险
    MEDIUM = "medium"  # 中风险
    LOW = "low"        # 低风险

class RiskAsset(Base):
    """风险资产"""
    __tablename__ = "risk_assets"

    id = Column(String(36), primary_key=True, index=True)
    resource_id = Column(String(36), nullable=False, index=True)
    resource_type = Column(String(50), nullable=False)
    cloud_provider = Column(String(20), nullable=False)
    risk_level = Column(SQLEnum(RiskLevel), nullable=False)
    risk_score = Column(Float, nullable=False)
    risk_factors = Column(Text)
    description = Column(Text)
    status = Column(String(20), default="active")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class RiskAssessment(Base):
    """风险评估"""
    __tablename__ = "risk_assessments"

    id = Column(String(36), primary_key=True, index=True)
    assessment_time = Column(DateTime, default=datetime.utcnow)
    total_assets = Column(Integer)
    high_risk_count = Column(Integer)
    medium_risk_count = Column(Integer)
    low_risk_count = Column(Integer)
    avg_risk_score = Column(Float)
    assessment_summary = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

class RiskHistory(Base):
    """风险历史"""
    __tablename__ = "risk_histories"

    id = Column(String(36), primary_key=True, index=True)
    asset_id = Column(String(36), nullable=False, index=True)
    old_level = Column(SQLEnum(RiskLevel))
    new_level = Column(SQLEnum(RiskLevel))
    change_reason = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
