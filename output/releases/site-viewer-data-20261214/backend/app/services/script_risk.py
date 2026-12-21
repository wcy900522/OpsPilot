"""Server-side risk assessment for automation scripts.

The approval gate keys off a script's ``risk_level``. Letting the script's author
declare that level makes the gate self-defeating: marking a destructive script
``normal`` skips approval entirely. So the level is computed from the script
*content* here, and the effective level is ``max(declared, evaluated)`` — an
author may raise the risk of their own script, never lower it.

This is a heuristic, not a sandbox. It is deliberately biased toward false
positives: an over-cautious extra approval costs someone a click, while a missed
``rm -rf /`` costs a fleet. It is one layer behind object-level authorization,
not a replacement for it.
"""
from __future__ import annotations

import re

#: Ordered low → high. Used to compare and combine levels.
RISK_ORDER = ("low", "normal", "high", "critical")


def _rank(level: str | None) -> int:
    try:
        return RISK_ORDER.index(level or "normal")
    except ValueError:
        return RISK_ORDER.index("normal")


def combine(*levels: str | None) -> str:
    """Highest of the given levels."""
    return RISK_ORDER[max(_rank(level) for level in levels)] if levels else "normal"


# (compiled pattern, level, human-readable reason)
_RULES: list[tuple[re.Pattern[str], str, str]] = [
    # ---- critical: destroys data, the host, or the fleet's reachability ----
    (re.compile(r"\brm\s+(-[a-zA-Z]*\s+)*-[a-zA-Z]*[rR][a-zA-Z]*[fF]?[a-zA-Z]*\s+(/|/\*|\$\{?\w*\}?/?\s*$)"),
     "critical", "递归删除根目录"),
    (re.compile(r"\bmkfs(\.\w+)?\b"), "critical", "格式化文件系统"),
    (re.compile(r"\bwipefs\b"), "critical", "擦除文件系统签名"),
    (re.compile(r"\bdd\b[^\n]*\bof=/dev/(sd|nvme|vd|hd|xvd)"), "critical", "裸写块设备"),
    (re.compile(r">\s*/dev/(sd|nvme|vd|hd|xvd)\w*"), "critical", "重定向覆写块设备"),
    (re.compile(r":\s*\(\s*\)\s*\{.*\|.*&.*\}\s*;?\s*:"), "critical", "fork 炸弹"),
    (re.compile(r"\b(shutdown|poweroff|halt|reboot)\b"), "critical", "关机/重启主机"),
    (re.compile(r"\biptables\s+(-F|--flush)|\bnft\s+flush\b"), "critical", "清空防火墙规则"),
    (re.compile(r"\bDROP\s+(DATABASE|SCHEMA)\b", re.I), "critical", "删除数据库"),
    (re.compile(r"\bchmod\s+(-[a-zA-Z]*[rR][a-zA-Z]*\s+)?0?777\s+/\s*$", re.M), "critical", "对根目录放开全部权限"),

    # ---- high: privileged, persistent, or remotely-sourced changes ----
    (re.compile(r"\b(rm|dd|iptables|firewall-cmd)\b"), "high", "删除、磁盘写入或防火墙操作"),
    (re.compile(r"\bchmod\s+(?:-[a-zA-Z]+\s+)*0?777\b"), "high", "放开全部文件权限"),
    (re.compile(r"\bDROP\b", re.I), "high", "删除数据库对象"),
    (re.compile(r"\brm\s+(-[a-zA-Z]*\s+)*-[a-zA-Z]*[rR]"), "high", "递归删除"),
    (re.compile(r"\b(curl|wget)\b[^\n|]*\|\s*(sudo\s+)?(ba|z|k|da)?sh\b"), "high", "下载并直接执行远程脚本"),
    (re.compile(r"\bbase64\s+(-d|--decode)\b[^\n]*\|\s*(ba)?sh\b"), "high", "解码后直接执行"),
    (re.compile(r"\b(userdel|usermod|useradd|groupdel)\b"), "high", "变更系统账号"),
    (re.compile(r"\b(passwd|chpasswd)\b"), "high", "修改系统口令"),
    (re.compile(r"authorized_keys"), "high", "改动 SSH 授权公钥"),
    (re.compile(r"\bvisudo\b|/etc/sudoers"), "high", "改动 sudo 配置"),
    (re.compile(r"\bcrontab\b|/etc/cron"), "high", "改动计划任务"),
    (re.compile(r"\bsystemctl\s+(stop|disable|mask)\b|\bservice\s+\S+\s+stop\b"), "high", "停用系统服务"),
    (re.compile(r"\bkill(all)?\s+(-9|-KILL)\b"), "high", "强制终止进程"),
    (re.compile(r"\bchown\s+(-[a-zA-Z]*[rR])"), "high", "递归改属主"),
    (re.compile(r"\btruncate\b|\b>\s*/var/log/"), "high", "清空日志"),
    (re.compile(r"\bsed\s+-i\b[^\n]*\s/etc/"), "high", "原地修改 /etc 配置"),
    (re.compile(r"\b(TRUNCATE|DELETE\s+FROM)\b", re.I), "high", "批量删除数据"),
    (re.compile(r"\bdocker\s+(rm|rmi|system\s+prune)\b|\bkubectl\s+delete\b"), "high", "删除容器/编排资源"),
]


def evaluate(content: str | None, script_type: str | None = None) -> tuple[str, list[str]]:
    """Assess ``content`` and return ``(level, reasons)``.

    ``reasons`` lists every rule that matched, so the UI and the audit log can
    explain *why* a script needs approval instead of just asserting it.
    """
    if not content:
        return "normal", []

    level = "low"
    reasons: list[str] = []
    for pattern, rule_level, reason in _RULES:
        if pattern.search(content):
            level = combine(level, rule_level)
            if reason not in reasons:
                reasons.append(reason)

    # A script with no recognised dangerous construct is still not "low" unless
    # it is trivially short — unknown code is normal risk, not no risk.
    if not reasons:
        return "normal", []
    return level, reasons


def effective_level(declared: str | None, content: str | None, script_type: str | None = None) -> tuple[str, list[str]]:
    """The level the approval gate must use: the higher of declared and evaluated."""
    evaluated, reasons = evaluate(content, script_type)
    return combine(declared, evaluated), reasons
