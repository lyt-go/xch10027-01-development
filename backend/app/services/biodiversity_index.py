"""生物多样性评估领域服务：整合浮游生物、底栖生物、沉积物数据计算多样性指数。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.cross_module import CrossModule
from app.store import store


class BiodiversityIndexService(BaseModuleService):
    MODULE = "biodiversity_index"
    ENTITY = "评估记录"
    OPERATION_TERM = "提交评估"
    ACTION_HOLD = None
    LIST_FIELDS = ["评估区域", "Shannon指数", "Simpson指数", "物种丰富度", "均匀度指数", "评估人", "评估日期", "备注说明"]
    REQUIRED_FIELDS = ["评估区域", "Shannon指数", "Simpson指数"]
    STATUS_ORDER = ["待评估", "已评估", "已复核", "需重算"]
    ACTION_RULES = {"提交评估": "已评估", "复核通过": "已复核", "申请重算": "需重算"}
    NEGATIVE_ACTIONS = []

    def list_entries(self, *, filters=None, keyword=None, status=None, page=1, size=20):
        items, total = super().list_entries(filters=filters, keyword=keyword, status=status, page=page, size=size)
        for item in items:
            area = item.get("评估区域", "")
            plankton = [r for r in store.rows("plankton_survey") if area in r.get("调查站点", "")]
            benthos = [r for r in store.rows("benthos_survey") if area in r.get("调查站点", "")]
            sediment = [r for r in store.rows("sediment_analysis") if area in r.get("采样站点", "")]
            assessment = [r for r in store.rows("assessment_report") if area in r.get("评价海域", "")]
            item["_link_plankton"] = len(plankton)
            item["_link_benthos"] = len(benthos)
            item["_link_sediment"] = len(sediment)
            item["_link_assessment"] = len(assessment)
            item["_input_ready"] = len(plankton) > 0 and len(benthos) > 0 and len(sediment) > 0
        return items, total

    def cross_module_snapshot(self) -> dict:
        return {
            "regions": [r.get("评估区域") for r in store.rows(self.MODULE)],
            "regions_with_full_data": len([r for r in store.rows(self.MODULE)
                                           if r.get("Shannon指数") and float(str(r.get("Shannon指数", "0") or "0")) > 0]),
        }

    def _on_status_change(self, entry_id: int, action: str, target: str) -> None:
        if target == "已复核":
            entry = store.find(self.MODULE, entry_id)
            if entry:
                area = entry.get("评估区域", "")
                for r in store.rows("assessment_report"):
                    if r.get("评价海域") == area and r.get("status") in ("编写中",):
                        r["status"] = "已提交"
                        r["pending"] = False