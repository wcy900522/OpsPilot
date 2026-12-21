"""Command audit service for tracking and analyzing command execution."""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Optional, List, Tuple

from sqlalchemy import and_, case, desc, func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.operations import OpsCommandLog
from app.models.user import User
from app.models.cloud_resource import CloudResource
from app.schemas.common import Page


# 高危命令规则
RISKY_RULES = [
    {
        "id": "rule_001",
        "pattern": r"rm\s+-rf\s+/",
        "description": "删除根目录",
        "severity": "danger",
    },
    {
        "id": "rule_002",
        "pattern": r"mkfs|dd\s+if=.*of=/dev",
        "description": "格式化磁盘",
        "severity": "danger",
    },
    {
        "id": "rule_003",
        "pattern": r"shutdown|halt|poweroff",
        "description": "系统关闭",
        "severity": "warning",
    },
    {
        "id": "rule_004",
        "pattern": r"reboot",
        "description": "系统重启",
        "severity": "warning",
    },
    {
        "id": "rule_005",
        "pattern": r"userdel|groupdel",
        "description": "删除用户或用户组",
        "severity": "warning",
    },
    {
        "id": "rule_006",
        "pattern": r"chmod\s+777",
        "description": "设置全部权限",
        "severity": "warning",
    },
    {
        "id": "rule_007",
        "pattern": r"iptables\s+-F|ufw\s+disable",
        "description": "清空防火墙规则",
        "severity": "warning",
    },
    {
        "id": "rule_008",
        "pattern": r"passwd\s+root|visudo",
        "description": "修改系统敏感配置",
        "severity": "warning",
    },
]


class CommandAuditService:
    """Service for command audit operations."""

    def __init__(self, db: Session):
        self.db = db

    def detect_risk(self, command: str) -> Tuple[str, Optional[str]]:
        """Detect if command is risky.

        Args:
            command: Command string

        Returns:
            Tuple of (risk_level, reason)
        """
        for rule in RISKY_RULES:
            if re.search(rule["pattern"], command, re.IGNORECASE):
                return rule["severity"], rule["description"]
        return "normal", None

    def log_command(
        self,
        session_id: Optional[int],
        user_id: int,
        resource_id: int,
        command: str,
        result: Optional[str] = None,
        exit_code: Optional[int] = None,
        client_ip: Optional[str] = None,
    ) -> OpsCommandLog:
        """Log command execution.

        Args:
            session_id: SSH session ID
            user_id: User ID
            resource_id: Resource ID
            command: Command string
            result: Command output
            exit_code: Exit code
            client_ip: Client IP address

        Returns:
            Created OpsCommandLog record
        """
        risk_level, risk_reason = self.detect_risk(command)

        log = OpsCommandLog(
            session_id=session_id,
            user_id=user_id,
            resource_id=resource_id,
            command=command,
            result=result,
            exit_code=exit_code,
            client_ip=client_ip,
            risk_level=risk_level,
            risk_reason=risk_reason,
        )

        self.db.add(log)
        self.db.commit()
        self.db.refresh(log)

        return log

    def list_command_logs(
        self,
        page: int = 1,
        page_size: int = 20,
        resource_ids: set[int] | None = None,
        keyword: Optional[str] = None,
        user_id: Optional[int] = None,
        resource_id: Optional[int] = None,
        risk_level: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        sort_by: str = "created_at",
        order: str = "desc",
    ) -> Page:
        """List command logs with filtering.

        Returns:
            Page of OpsCommandLog
        """
        query = select(OpsCommandLog)

        # Apply filters
        if resource_ids is not None:
            query = query.where(OpsCommandLog.resource_id.in_(resource_ids))
        if keyword:
            query = query.where(OpsCommandLog.command.ilike(f"%{keyword}%"))
        if user_id:
            query = query.where(OpsCommandLog.user_id == user_id)
        if resource_id:
            query = query.where(OpsCommandLog.resource_id == resource_id)
        if risk_level:
            query = query.where(OpsCommandLog.risk_level == risk_level)
        if start_time:
            query = query.where(OpsCommandLog.created_at >= start_time)
        if end_time:
            query = query.where(OpsCommandLog.created_at <= end_time)

        # Count total
        count_query = select(func.count()).select_from(OpsCommandLog)
        if resource_ids is not None:
            count_query = count_query.where(OpsCommandLog.resource_id.in_(resource_ids))
        if keyword:
            count_query = count_query.where(
                OpsCommandLog.command.ilike(f"%{keyword}%")
            )
        if user_id:
            count_query = count_query.where(OpsCommandLog.user_id == user_id)
        if resource_id:
            count_query = count_query.where(OpsCommandLog.resource_id == resource_id)
        if risk_level:
            count_query = count_query.where(OpsCommandLog.risk_level == risk_level)
        if start_time:
            count_query = count_query.where(OpsCommandLog.created_at >= start_time)
        if end_time:
            count_query = count_query.where(OpsCommandLog.created_at <= end_time)

        total = self.db.execute(count_query).scalar()

        # Apply sorting
        sort_column = getattr(OpsCommandLog, sort_by, OpsCommandLog.created_at)
        if order.lower() == "asc":
            query = query.order_by(sort_column.asc())
        else:
            query = query.order_by(sort_column.desc())

        # Apply pagination
        offset = (page - 1) * page_size
        query = query.offset(offset).limit(page_size)

        logs = self.db.execute(query).scalars().all()

        return Page.create(
            items=logs,
            total=total,
            page=page,
            page_size=page_size,
        )

    def get_command_log(self, log_id: int) -> OpsCommandLog:
        """Get command log by ID.

        Args:
            log_id: Log ID

        Returns:
            OpsCommandLog or raises AppException
        """
        log = self.db.get(OpsCommandLog, log_id)
        if not log:
            raise AppException("Command log not found", status_code=404)
        return log

    def mark_risky(
        self, log_id: int, risk_level: str, risk_reason: str
    ) -> OpsCommandLog:
        """Mark command as risky.

        Args:
            log_id: Log ID
            risk_level: Risk level ('warning' or 'danger')
            risk_reason: Reason for marking

        Returns:
            Updated OpsCommandLog
        """
        if risk_level not in ("warning", "danger"):
            raise AppException("Invalid risk level", status_code=400)

        log = self.get_command_log(log_id)
        log.risk_level = risk_level
        log.risk_reason = risk_reason
        self.db.commit()
        self.db.refresh(log)

        return log

    def unmark_risky(self, log_id: int) -> OpsCommandLog:
        """Remove risky marking.

        Args:
            log_id: Log ID

        Returns:
            Updated OpsCommandLog
        """
        log = self.get_command_log(log_id)
        log.risk_level = "normal"
        log.risk_reason = None
        self.db.commit()
        self.db.refresh(log)

        return log

    def get_risky_rules(self) -> List[dict]:
        """Get risky command detection rules.

        Returns:
            List of rules
        """
        return RISKY_RULES

    def get_statistics(
        self,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        resource_ids: set[int] | None = None,
    ) -> dict:
        """Get command statistics.

        Returns:
            Statistics dictionary
        """
        if not end_time:
            end_time = datetime.utcnow()
        if not start_time:
            start_time = end_time - timedelta(days=30)

        filters = [
            OpsCommandLog.created_at >= start_time,
            OpsCommandLog.created_at <= end_time,
        ]
        if resource_ids is not None:
            filters.append(OpsCommandLog.resource_id.in_(resource_ids))
        total_count, risky_count, danger_count = self.db.execute(
            select(
                func.count(OpsCommandLog.id),
                func.count(case((OpsCommandLog.risk_level != "normal", OpsCommandLog.id))),
                func.count(case((OpsCommandLog.risk_level == "danger", OpsCommandLog.id))),
            ).where(*filters)
        ).one()
        total_count = total_count or 0
        risky_count = risky_count or 0
        danger_count = danger_count or 0

        return {
            "total_commands": total_count,
            "risky_commands": risky_count,
            "danger_commands": danger_count,
            "normal_percentage": (
                ((total_count - risky_count) / total_count * 100) if total_count > 0 else 0
            ),
        }
