"""Bill scope before pagination; fixture rows only, not a production bill export."""
from decimal import Decimal

from app.models.finops import CloudCostLineItem
from app.services.finops_service import FinOpsService
from tests.test_automation_authorization import _account


def test_bill_cycle_currency_and_providers_before_pagination(db):
    account = _account(db)
    cycle = "2024-03"
    samples = [(cycle, "aliyun", "USD"), (cycle, "tencent", "USD"),
               (cycle, "aliyun", "CNY"), (cycle, "ucloud", "USD"),
               ("2024-02", "aliyun", "USD")]
    for i, (month, cloud, denomination) in enumerate(samples):
        db.add(CloudCostLineItem(account_id=account.id, billing_cycle=month, cloud_type=cloud,
                                currency=denomination, amount=Decimal(i + 1), provider_bill_id=str(i), product_name="fixture"))
    db.flush()
    read = FinOpsService.list_cost_line_items
    query = dict(billing_cycle=cycle, currency="USD", cloud_types=["tencent", "aliyun"], limit=1)
    first, second = read(db, **query), read(db, offset=1, **query)
    assert first["total"] == second["total"] == 2
    assert [first["items"][0]["cloud_type"], second["items"][0]["cloud_type"]] == ["tencent", "aliyun"]
    assert read(db, system_ids=set(), **query)["total"] == 0
    assert read(db, billing_cycle=cycle, cloud_type="aliyun")["total"] == 2
    assert read(db, billing_cycle=cycle)["total"] == 4
