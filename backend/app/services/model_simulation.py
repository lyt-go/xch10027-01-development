"""模型模拟领域服务：整合海流和海气数据，运行海洋数值模型并输出模拟结果。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.cross_module import CrossModule
from app.store import store


class ModelSimulationService(BaseModuleService):
    MODULE = "model_simulation"
    ENTITY = "模拟记录"
    OPERATION_TERM = "开始模拟"
    ACTION_HOLD = None
    LIST_FIELDS = ["模拟主题", "模型类型", "输入参数", "模拟结果", "验证状态", "操作人", "模拟日期", "备注说明"]
    REQUIRED_FIELDS = ["模拟主题", "模型类型", "输入参数"]
    STATUS_ORDER = ["待模拟", "模拟中", "已提交", "已验证"]
    ACTION_RULES = {"开始模拟": "模拟中", "提交结果": "已提交", "验证结果": "已验证"}
    NEGATIVE_ACTIONS = []

    def list_entries(self, *, filters=None, keyword=None, status=None, page=1, size=20):
        items, total = super().list_entries(filters=filters, keyword=keyword, status=status, page=page, size=size)
        for item in items:
            theme = item.get("模拟主题", "")
            stations = CrossModule.stations(store)
            linked = [s.get("站点名称") for s in stations if theme in s.get("站点名称", "")]
            meteo_count = sum(len(CrossModule.meteo_by_station(store, s.get("站点名称", "")))
                              for s in stations if theme in s.get("站点名称", ""))
            item["_linked_stations"] = len(linked)
            item["_meteo_data"] = meteo_count
        return items, total

    def cross_module_snapshot(self) -> dict:
        rows = store.rows(self.MODULE)
        verified = len([r for r in rows if r.get("status") == "已验证"])
        return {"model_count": len(rows), "verified": verified}