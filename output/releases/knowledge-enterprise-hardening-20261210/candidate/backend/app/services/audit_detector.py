"""Audit detection services for command and login anomalies."""
from __future__ import annotations

import re
import logging
from datetime import datetime, timedelta
from typing import List, Optional, Tuple

from sqlalchemy.orm import Session
from sqlalchemy import select, and_, func

from app.models.operations import OpsCommandLog, OpsLoginLog
from app.models.user import User
from app.models.cloud_resource import CloudResource

logger = logging.getLogger(__name__)


class RiskyCommandDetector:
    """Detects risky/dangerous commands."""

    # 预定义的高危命令模式
    DEFAULT_RISKY_PATTERNS = [
        (r"rm\s+-[a-z]*f", "danger", "递归强制删除"),
        (r"rm\s+-rf", "danger", "递归强制删除"),
        (r"mkfs(\.[a-z0-9]+)?", "danger", "格式化磁盘"),
        (r"dd\s+", "danger", "直接磁盘操作"),
        (r":()\{\|:\&\};:", "danger", "Fork炸弹"),
        (r"shutdown\s+", "danger", "系统关闭"),
        (r"reboot\s*$", "danger", "系统重启"),
        (r"poweroff\s*$", "danger", "系统断电"),
        (r"pkill\s+-9", "danger", "强制杀进程"),
        (r"killall\s+-9", "danger", "强制杀所有进程"),
        (r"chmod\s+777", "warning", "设置全权限"),
        (r"chmod\s+[0-7]{3}\s", "warning", "修改权限"),
        (r"userdel\s+", "danger", "删除用户"),
        (r"groupdel\s+", "danger", "删除组"),
        (r"iptables\s+-F", "danger", "清空防火墙规则"),
        (r"sed\s+-i", "warning", "直接编辑文件"),
        (r">/dev/sda", "danger", "直接写磁盘"),
        (r">>/dev/sda", "danger", "直接写磁盘"),
    ]

    def __init__(self, custom_patterns: Optional[List[Tuple[str, str, str]]] = None):
        """Initialize detector.

        Args:
            custom_patterns: List of (regex, severity, description) tuples
        """
        self.patterns = custom_patterns or self.DEFAULT_RISKY_PATTERNS

    def detect(self, command: str) -> Tuple[Optional[str], Optional[str]]:
        """Detect if command is risky.

        Args:
            command: Command string to check

        Returns:
            Tuple of (risk_level, risk_reason) or (None, None) if not risky
        """
        for pattern, severity, reason in self.patterns:
            if re.search(pattern, command, re.IGNORECASE):
                logger.warning(f"Risky command detected: {command} ({reason})")
                return severity, reason

        return None, None


class AnomalyLoginDetector:
    """Detects anomalous login patterns."""

    def __init__(self, db: Session):
        self.db = db

    def detect_failed_attempts(
        self, user_id: int, threshold: int = 3, minutes: int = 10
    ) -> bool:
        """Detect consecutive failed login attempts.

        Args:
            user_id: User ID
            threshold: Number of failures to trigger
            minutes: Time window in minutes

        Returns:
            True if anomaly detected
        """
        cutoff_time = datetime.utcnow() - timedelta(minutes=minutes)
        failed_count = self.db.execute(
            select(func.count()).select_from(OpsLoginLog).where(
                and_(
                    OpsLoginLog.user_id == user_id,
                    OpsLoginLog.status == "failed",
                    OpsLoginLog.login_at >= cutoff_time,
                )
            )
        ).scalar()

        return failed_count >= threshold

    def detect_unusual_location(
        self, user_id: int, client_ip: str, threshold_days: int = 30
    ) -> bool:
        """Detect login from unusual location (new IP).

        Args:
            user_id: User ID
            client_ip: Client IP address
            threshold_days: Days to check history

        Returns:
            True if IP is new/unusual
        """
        cutoff_time = datetime.utcnow() - timedelta(days=threshold_days)
        count = self.db.execute(
            select(func.count()).select_from(OpsLoginLog).where(
                and_(
                    OpsLoginLog.user_id == user_id,
                    OpsLoginLog.client_ip == client_ip,
                    OpsLoginLog.login_at >= cutoff_time,
                )
            )
        ).scalar()

        return count == 0  # IP never seen before

    def detect_high_frequency(
        self, user_id: int, threshold: int = 10, minutes: int = 60
    ) -> bool:
        """Detect high frequency logins.

        Args:
            user_id: User ID
            threshold: Number of logins to trigger
            minutes: Time window in minutes

        Returns:
            True if high frequency detected
        """
        cutoff_time = datetime.utcnow() - timedelta(minutes=minutes)
        count = self.db.execute(
            select(func.count()).select_from(OpsLoginLog).where(
                and_(
                    OpsLoginLog.user_id == user_id,
                    OpsLoginLog.status == "success",
                    OpsLoginLog.login_at >= cutoff_time,
                )
            )
        ).scalar()

        return count >= threshold

    def detect_off_hours(self, login_time: datetime) -> bool:
        """Detect login outside working hours.

        Args:
            login_time: Login timestamp

        Returns:
            True if outside working hours
        """
        hour = login_time.hour
        weekday = login_time.weekday()  # 0=Monday, 6=Sunday

        # Working hours: 9am-6pm, Monday-Friday
        working_hours = 9 <= hour < 18
        working_day = weekday < 5

        return not (working_hours and working_day)

    def detect_anomalies(
        self,
        user_id: int,
        resource_id: int,
        client_ip: str,
        login_time: datetime,
    ) -> Optional[str]:
        """Detect multiple anomalies at once.

        Args:
            user_id: User ID
            resource_id: Resource ID
            client_ip: Client IP
            login_time: Login time

        Returns:
            Anomaly type if detected
        """
        if self.detect_failed_attempts(user_id, threshold=3):
            return "failed_attempts"

        if self.detect_unusual_location(user_id, client_ip):
            return "unusual_location"

        if self.detect_high_frequency(user_id, threshold=10):
            return "high_frequency"

        if self.detect_off_hours(login_time):
            return "off_hours"

        return None
