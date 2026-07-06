"""日志中心模型"""
from datetime import datetime
from sqlalchemy import Column, String, DateTime, Text, Enum as SQLEnum
import enum

from app.database.base import Base

class LogLevel(str, enum.Enum):
    """日志级别"""
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"

class LogSource(str, enum.Enum):
    """日志来源"""
    JENKINS = "jenkins"
    GITLAB = "gitlab"
    GITHUB = "github"
    KUBERNETES = "kubernetes"
    HELM = "helm"
    ARGOCD = "argocd"

class LogEntry(Base):
    """日志条目"""
    __tablename__ = "log_entries"

    id = Column(String(36), primary_key=True, index=True)
    source = Column(SQLEnum(LogSource), nullable=False)
    level = Column(SQLEnum(LogLevel), default=LogLevel.INFO)
    module = Column(String(100))  # 日志来源模块
    message = Column(Text, nullable=False)
    context = Column(Text)  # JSON 格式上下文
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

class LogAggregate(Base):
    """日志聚合"""
    __tablename__ = "log_aggregates"

    id = Column(String(36), primary_key=True, index=True)
    release_id = Column(String(36), index=True)  # 关联发布
    source = Column(SQLEnum(LogSource), nullable=False)
    log_type = Column(String(50))  # build, deploy, sync
    log_url = Column(String(500))  # 原始日志 URL
    status = Column(String(20))  # success, failed, running
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
