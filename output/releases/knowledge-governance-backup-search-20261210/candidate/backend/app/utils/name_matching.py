"""Validated, timeout-bounded resource-name matching primitives."""
from __future__ import annotations

import fnmatch
from dataclasses import dataclass
from typing import Any

import regex


MAX_NAME_PATTERNS = 50
MAX_NAME_PATTERN_LENGTH = 256
REGEX_MATCH_TIMEOUT_SECONDS = 0.02


class NamePatternValidationError(ValueError):
    """Raised when an application ownership pattern is unsafe or malformed."""


@dataclass(frozen=True)
class _CompiledPattern:
    raw: str
    regex_pattern: regex.Pattern[str] | None = None

    def matches(self, name: str) -> bool:
        if self.regex_pattern is not None:
            return self.regex_pattern.search(
                name,
                timeout=REGEX_MATCH_TIMEOUT_SECONDS,
            ) is not None
        return fnmatch.fnmatchcase(name.casefold(), self.raw.casefold())


@dataclass(frozen=True)
class NameMatchResult:
    application: Any | None = None
    matched_pattern: str | None = None
    ambiguous_application_ids: tuple[int, ...] = ()

    @property
    def is_ambiguous(self) -> bool:
        return bool(self.ambiguous_application_ids)

    @property
    def is_unique(self) -> bool:
        return self.application is not None and not self.is_ambiguous


def _compile_pattern(pattern: str) -> _CompiledPattern:
    if pattern[:3].casefold() != "re:":
        if not any(character not in "*?" for character in pattern):
            raise NamePatternValidationError("名称匹配规则不能是全量通配符")
        return _CompiledPattern(raw=pattern)

    expression = pattern[3:]
    if not expression:
        raise NamePatternValidationError("正则规则 re: 后不能为空")
    try:
        compiled = regex.compile(expression, regex.IGNORECASE | regex.VERSION1)
        # Rules matching the empty string effectively claim nearly every resource.
        if compiled.search("", timeout=REGEX_MATCH_TIMEOUT_SECONDS) is not None:
            raise NamePatternValidationError("正则规则不能匹配空字符串")
    except TimeoutError as exc:
        raise NamePatternValidationError("正则规则复杂度过高") from exc
    except regex.error as exc:
        raise NamePatternValidationError(f"正则规则格式错误：{exc}") from exc
    return _CompiledPattern(raw=pattern, regex_pattern=compiled)


def normalize_name_patterns(value: Any) -> list[str]:
    """Validate and normalize the public ``name_patterns`` payload."""
    if value is None:
        return []
    if not isinstance(value, (list, tuple)):
        raise NamePatternValidationError("name_patterns 必须是字符串数组")
    if len(value) > MAX_NAME_PATTERNS:
        raise NamePatternValidationError(
            f"每个应用最多配置 {MAX_NAME_PATTERNS} 条名称匹配规则"
        )

    normalized: list[str] = []
    seen: set[str] = set()
    for raw in value:
        if not isinstance(raw, str):
            raise NamePatternValidationError("名称匹配规则必须是字符串")
        pattern = raw.strip()
        if not pattern:
            raise NamePatternValidationError("名称匹配规则不能为空")
        if len(pattern) > MAX_NAME_PATTERN_LENGTH:
            raise NamePatternValidationError(
                f"单条名称匹配规则不能超过 {MAX_NAME_PATTERN_LENGTH} 个字符"
            )
        key = pattern.casefold()
        if key in seen:
            continue
        _compile_pattern(pattern)
        normalized.append(pattern)
        seen.add(key)
    return normalized


def normalize_application_tags(value: Any) -> dict[str, Any] | None:
    """Preserve free-form tags while enforcing the ownership-rule contract."""
    if value is None:
        return None
    if not isinstance(value, dict):
        raise NamePatternValidationError("应用 tags 必须是对象")
    normalized = dict(value)
    if "name_patterns" in normalized:
        patterns = normalize_name_patterns(normalized["name_patterns"])
        if patterns:
            normalized["name_patterns"] = patterns
        else:
            normalized.pop("name_patterns", None)
    return normalized or None


class PreparedNameMatcher:
    """Compile application patterns once and safely reuse them for a batch."""

    def __init__(self, applications: list[Any]):
        self._applications: list[tuple[Any, tuple[_CompiledPattern, ...]]] = []
        self.invalid_patterns: list[dict[str, Any]] = []
        self.timed_out_patterns: list[dict[str, Any]] = []
        self._timed_out_keys: set[tuple[int, str]] = set()

        for application in applications:
            raw_patterns = (
                (application.tags or {}).get("name_patterns") or []
                if isinstance(application.tags or {}, dict)
                else []
            )
            if not isinstance(raw_patterns, (list, tuple)):
                self.invalid_patterns.append({
                    "application_id": application.id,
                    "pattern": None,
                    "reason": "name_patterns 不是数组",
                })
                continue
            if len(raw_patterns) > MAX_NAME_PATTERNS:
                self.invalid_patterns.append({
                    "application_id": application.id,
                    "pattern": None,
                    "reason": f"规则数量超过 {MAX_NAME_PATTERNS} 条，超出部分已忽略",
                })
            compiled_patterns: list[_CompiledPattern] = []
            for raw in raw_patterns[:MAX_NAME_PATTERNS]:
                if not isinstance(raw, str):
                    self.invalid_patterns.append({
                        "application_id": application.id,
                        "pattern": str(raw)[:MAX_NAME_PATTERN_LENGTH],
                        "reason": "规则不是字符串",
                    })
                    continue
                pattern = raw.strip()
                try:
                    if not pattern or len(pattern) > MAX_NAME_PATTERN_LENGTH:
                        raise NamePatternValidationError("规则为空或过长")
                    compiled_patterns.append(_compile_pattern(pattern))
                except NamePatternValidationError as exc:
                    self.invalid_patterns.append({
                        "application_id": application.id,
                        "pattern": pattern[:MAX_NAME_PATTERN_LENGTH],
                        "reason": str(exc),
                    })
            if compiled_patterns:
                self._applications.append((application, tuple(compiled_patterns)))

    def match(self, instance_name: str | None) -> NameMatchResult:
        name = (instance_name or "").strip()
        if not name:
            return NameMatchResult()

        matches: dict[int, tuple[Any, str]] = {}
        for application, patterns in self._applications:
            for pattern in patterns:
                key = (application.id, pattern.raw)
                if key in self._timed_out_keys:
                    continue
                try:
                    hit = pattern.matches(name)
                except TimeoutError:
                    if key not in self._timed_out_keys:
                        self._timed_out_keys.add(key)
                        self.timed_out_patterns.append({
                            "application_id": application.id,
                            "pattern": pattern.raw,
                        })
                    continue
                if hit:
                    matches[application.id] = (application, pattern.raw)
                    break

        if len(matches) > 1:
            return NameMatchResult(
                ambiguous_application_ids=tuple(sorted(matches)),
            )
        if not matches:
            return NameMatchResult()
        application, pattern = next(iter(matches.values()))
        return NameMatchResult(application=application, matched_pattern=pattern)
