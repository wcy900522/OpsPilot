"""Pagination shared by the numbered and offset-based billing APIs."""


class BillPages:
    def __init__(self, size: int):
        self.size = size
        self.number = 1
        self.offset = 0
        self.done = False
        self._total = None
        self._previous = None

    def advance(self, rows, total=None):
        if not isinstance(rows, (list, tuple)):
            raise ValueError("账单接口缺少明细列表")
        if total is not None:
            total = int(total)
            if self._total is not None and self._total != total:
                raise ValueError("分页期间账单总数已变化，请重试")
            self._total = total
        self.offset += len(rows)
        if self._total is None:
            self.done = len(rows) < self.size
        else:
            if self.offset > self._total or (not rows and self.offset < self._total):
                raise ValueError("账单返回条数与厂商总数不一致")
            self.done = self.offset == self._total
        if rows and rows == self._previous:
            raise ValueError("账单接口重复返回同一页")
        if self.number >= 10000 and not self.done:
            raise ValueError("账期返回页数过多，尚未获取完整账单")
        self._previous = rows
        self.number += 1
