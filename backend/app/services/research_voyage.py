"""调查航次领域服务：链接各调查模块和协作单位。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.cross_module import CrossModule
from app.store import store


class ResearchVoyageService(BaseModuleService):
    MODULE = "research_voyage"
    ENTITY = "航次档案"
    OPERATION_TERM = "确认出航"
    ACTION_HOLD = None
    LIST_FIELDS = ["航次编号", "调查海域", "起止日期", "调查目标", "参与人员", "船舶名称", "航次状态", "备注说明"]
    REQUIRED_FIELDS = ["航次编号", "调查海域", "起止日期"]
    STATUS_ORDER = ["策划中", "已确认", "执行中", "已完成"]
    ACTION_RULES = {"确认出航": "已确认", "开始执行": "执行中", "完成航次": "已完成"}
    NEGATIVE_ACTIONS = []

    def list_entries(self, *, filters=None, keyword=None, status=None, page=1, size=20):
        items, total = super().list_entries(filters=filters, keyword=keyword, status=status, page=page, size=size)
        for item in items:
            area = item.get("调查海域", "")
            voyage = item.get("航次编号", "")
            plankton = [r for r in store.rows("plankton_survey") if voyage in r.get("备注说明", "")]
            benthos = [r for r in store.rows("benthos_survey") if voyage in r.get("备注说明", "")]
            sediment = [r for r in store.rows("sediment_analysis") if voyage in r.get("备注说明", "")]
            cooperation = store.rows("cooperation_unit")
            item["_link_plankton"] = len(plankton)
            item["_link_benthos"] = len(benthos)
            item["_link_sediment"] = len(sediment)
            item["_link_cooperation"] = len(cooperation)
        return items, total

    def _on_status_change(self, entry_id: int, action: str, target: str) -> None:
        if target == "执行中":
            entry = store.find(self.MODULE, entry_id)
            if entry:
                voyage = entry.get("航次编号", "")
                for r in store.rows("cooperation_unit"):
                    if r.get("status") == "待确认" and voyage in r.get("协作内容", ""):
                        r["status"] = "已确认"
                        r["pending"] = False