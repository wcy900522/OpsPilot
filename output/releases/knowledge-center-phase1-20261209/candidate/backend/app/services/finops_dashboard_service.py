"""Read-only aggregations used by the FinOps digital cockpit.

The service deliberately derives every edge from persisted bill, CMDB and
confirmed ownership facts. It does not infer application relationships or
persist visualization-only data.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.application import Application
from app.models.cloud_resource import CloudResource
from app.models.finops import (
    ApplicationResourceBinding,
    BusinessSystem,
    CloudCostLineItem,
)


_ZERO = Decimal("0")
_ONE = Decimal("1")
_DISPLAY_MONEY = Decimal("0.01")


def _decimal(value: Any) -> Decimal:
    if value is None or value == "":
        return _ZERO
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return _ZERO


def _money(value: Decimal) -> float:
    return float(value.quantize(_DISPLAY_MONEY, rounding=ROUND_HALF_UP))


def _line_amount(line: CloudCostLineItem, amount_basis: str) -> Decimal | None:
    if amount_basis == "amount":
        return _decimal(line.amount)
    if amount_basis == "payable":
        return _decimal(line.payable_amount if line.payable_amount is not None else line.amount)
    value = line.paid_amount if amount_basis == "paid" else line.original_amount
    return _decimal(value) if value is not None else None


class FinOpsDashboardService:
    """Focused cockpit queries kept separate from mutable FinOps workflows."""

    @staticmethod
    def cost_flow(
        db: Session,
        *,
        billing_cycle: str,
        amount_basis: str = "amount",
        currency: str = "CNY",
        cloud_types: set[str] | None = None,
        system_ids: set[int] | None = None,
        application_ids: set[int] | None = None,
        environment_ids: set[int] | None = None,
    ) -> dict[str, Any]:
        """Aggregate real cost paths from bill lines to confirmed ownership."""
        if amount_basis not in {"amount", "payable", "paid", "original"}:
            raise ValueError("amount_basis不受支持")

        empty_scope = (
            system_ids is not None and not system_ids
        ) or (
            application_ids is not None and not application_ids
        ) or (
            environment_ids is not None and not environment_ids
        )
        if empty_scope:
            return FinOpsDashboardService._cost_flow_result(
                billing_cycle=billing_cycle, currency=currency, node_amounts={}, link_amounts={},
                unallocated=_ZERO, flow_total=_ZERO, excluded_non_positive=_ZERO,
            )

        conditions = [
            CloudCostLineItem.billing_cycle == billing_cycle,
            CloudCostLineItem.currency == currency.upper(),
        ]
        if cloud_types:
            conditions.append(CloudCostLineItem.cloud_type.in_(cloud_types))
        line_rows = db.execute(
            select(CloudCostLineItem, CloudResource.resource_type)
            .outerjoin(CloudResource, CloudResource.id == CloudCostLineItem.cloud_resource_id)
            .where(*conditions)
            .order_by(CloudCostLineItem.id)
        ).all()

        resource_ids = {
            line.cloud_resource_id for line, _ in line_rows if line.cloud_resource_id is not None
        }
        bindings_by_resource: dict[int, list[tuple[ApplicationResourceBinding, int | None, str | None]]] = defaultdict(list)
        if resource_ids:
            binding_conditions = [
                ApplicationResourceBinding.cloud_resource_id.in_(resource_ids),
                ApplicationResourceBinding.valid_to.is_(None),
                ApplicationResourceBinding.confidence == "confirmed",
            ]
            if system_ids is not None:
                binding_conditions.append(Application.business_system_id.in_(system_ids))
            if application_ids is not None:
                binding_conditions.append(Application.id.in_(application_ids))
            if environment_ids is not None:
                binding_conditions.append(ApplicationResourceBinding.environment_id.in_(environment_ids))
            binding_rows = db.execute(
                select(
                    ApplicationResourceBinding,
                    Application.business_system_id,
                    BusinessSystem.name,
                )
                .join(Application, Application.id == ApplicationResourceBinding.application_id)
                .outerjoin(BusinessSystem, BusinessSystem.id == Application.business_system_id)
                .where(*binding_conditions)
                .order_by(ApplicationResourceBinding.id)
            ).all()
            for binding, system_id, system_name in binding_rows:
                bindings_by_resource[binding.cloud_resource_id].append((binding, system_id, system_name))

        node_amounts: dict[tuple[str, str, str], Decimal] = defaultdict(lambda: _ZERO)
        link_amounts: dict[tuple[str, str], Decimal] = defaultdict(lambda: _ZERO)
        unallocated = _ZERO
        flow_total = _ZERO
        excluded_non_positive = _ZERO

        def add_path(
            *, cloud_type: str, product_name: str, resource_type: str,
            target_id: str, target_name: str, target_level: str, amount: Decimal,
        ) -> None:
            if amount <= 0:
                return
            cloud_id = f"cloud:{cloud_type or 'unknown'}"
            product_id = f"product:{product_name or '未分类产品'}"
            resource_id = f"resource:{resource_type or '未匹配资源'}"
            for node_id, name, level in (
                (cloud_id, cloud_type or "未知云厂商", "cloud"),
                (product_id, product_name or "未分类产品", "product"),
                (resource_id, resource_type or "未匹配资源", "resource"),
                (target_id, target_name, target_level),
            ):
                node_amounts[(node_id, name, level)] += amount
            link_amounts[(cloud_id, product_id)] += amount
            link_amounts[(product_id, resource_id)] += amount
            link_amounts[(resource_id, target_id)] += amount

        for line, resource_type in line_rows:
            amount = _line_amount(line, amount_basis)
            if amount is None:
                continue
            if amount <= 0:
                excluded_non_positive += amount
                continue
            remaining = amount
            for binding, system_id, system_name in bindings_by_resource.get(line.cloud_resource_id or -1, []):
                if remaining <= 0:
                    break
                ratio = min(max(_decimal(binding.allocation_ratio), _ZERO), _ONE)
                allocated = min(remaining, amount * ratio)
                if allocated <= 0:
                    continue
                if binding.ownership_type == "platform":
                    target_id, target_name, target_level = "platform:shared", "平台共享成本", "business_system"
                elif system_id is not None and system_name:
                    target_id, target_name, target_level = f"business:{system_id}", system_name, "business_system"
                else:
                    continue
                add_path(
                    cloud_type=line.cloud_type, product_name=line.product_name,
                    resource_type=resource_type or "未匹配资源", target_id=target_id,
                    target_name=target_name, target_level=target_level, amount=allocated,
                )
                flow_total += allocated
                remaining -= allocated

            # A scoped request only exposes the authorized allocated share. It
            # never leaks global unallocated bills that have no business owner.
            if remaining > 0 and system_ids is None and application_ids is None and environment_ids is None:
                add_path(
                    cloud_type=line.cloud_type, product_name=line.product_name,
                    resource_type=resource_type or "未匹配资源", target_id="unallocated:governance",
                    target_name="待归属成本", target_level="unallocated", amount=remaining,
                )
                unallocated += remaining
                flow_total += remaining

        return FinOpsDashboardService._cost_flow_result(
            billing_cycle=billing_cycle, currency=currency, node_amounts=node_amounts,
            link_amounts=link_amounts, unallocated=unallocated, flow_total=flow_total,
            excluded_non_positive=excluded_non_positive,
        )

    @staticmethod
    def _cost_flow_result(
        *, billing_cycle: str, currency: str,
        node_amounts: dict[tuple[str, str, str], Decimal],
        link_amounts: dict[tuple[str, str], Decimal],
        unallocated: Decimal, flow_total: Decimal, excluded_non_positive: Decimal,
    ) -> dict[str, Any]:
        level_order = {"cloud": 0, "product": 1, "resource": 2, "business_system": 3, "unallocated": 4}
        nodes = [
            {"id": node_id, "name": name, "level": level, "amount": _money(amount)}
            for (node_id, name, level), amount in sorted(
                node_amounts.items(), key=lambda item: (level_order.get(item[0][2], 9), -item[1], item[0][0])
            )
            if amount > 0
        ]
        links = [
            {"source": source, "target": target, "amount": _money(amount)}
            for (source, target), amount in sorted(link_amounts.items())
            if amount > 0
        ]
        return {
            "billing_cycle": billing_cycle,
            "currency": currency.upper(),
            "nodes": nodes,
            "links": links,
            "unallocated": _money(unallocated),
            "flow_total": _money(flow_total),
            "excluded_non_positive": _money(excluded_non_positive),
            "observed_at": datetime.now(timezone.utc).isoformat(),
        }
