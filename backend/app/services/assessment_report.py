"""评价报告领域服务：整合多样性评估和污染数据，生成环境质量评价报告。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.cross_module import CrossModule
from app.store import store


class AssessmentReportService(BaseModuleService):
    MODULE = "assessment_report"
    ENTITY = "报告档案"
    OPERATION_TERM = "提交报告"
    ACTION_HOLD = None
    LIST_FIELDS = ["报告标题", "监测周期", "评价海域", "环境等级", "主要结论", "编制人", "报告状态", "备注说明"]
    REQUIRED_FIELDS = ["报告标题", "监测周期", "评价海域"]
    STATUS_ORDER = ["编写中", "已提交", "已审定", "已发布"]
    ACTION_RULES = {"提交报告": "已提交", "审定通过": "已审定", "发布报告": "已发布"}
    NEGATIVE_ACTIONS = []

    def list_entries(self, *, filters=None, keyword=None, status=None, page=1, size=20):
        items, total = super().list_entries(filters=filters, keyword=keyword, status=status, page=page, size=size)
        for item in items:
            area = item.get("评价海域", "")
            biodiversity = CrossModule.biodiversity_for_area(store, area)
            pollution = CrossModule.pollution_for_area(store, area)
            chain = CrossModule.chain_bio_to_assessment(store, area)
            item["_link_biodiversity"] = len(biodiversity)
            item["_link_pollution"] = len(pollution)
            item["_bio_health"] = chain.get("health", "未知")
            item["_avg_shannon"] = chain.get("avg_shannon", 0)
        return items, total

    def _on_status_change(self, entry_id: int, action: str, target: str) -> None:
        if target == "已审定":
            entry = store.find(self.MODULE, entry_id)
            if entry:
                area = entry.get("评价海域", "")
                for r in store.rows("station_register"):
                    if area in r.get("所属海域", "") and r.get("status") == "运行中":
                        r["备注说明"] = f"已关联报告{entry_id}"