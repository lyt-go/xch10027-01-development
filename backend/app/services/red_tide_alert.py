"""赤潮预警领域服务：整合水质和营养盐数据，提供赤潮风险等级评估。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.cross_module import CrossModule
from app.store import store


class RedTideAlertService(BaseModuleService):
    MODULE = "red_tide_alert"
    ENTITY = "赤潮记录"
    OPERATION_TERM = "上报赤潮"
    ACTION_HOLD = None
    LIST_FIELDS = ["发生海域", "优势藻种", "藻密度", "影响面积", "持续天数", "记录人", "发现日期", "备注说明"]
    REQUIRED_FIELDS = ["发生海域", "优势藻种", "藻密度"]
    STATUS_ORDER = ["已发现", "已上报", "持续中", "已消散"]
    ACTION_RULES = {"上报赤潮": "已上报", "更新状态": "持续中", "确认消散": "已消散"}
    NEGATIVE_ACTIONS = []

    def list_entries(self, *, filters=None, keyword=None, status=None, page=1, size=20):
        items, total = super().list_entries(filters=filters, keyword=keyword, status=status, page=page, size=size)
        for item in items:
            area = item.get("发生海域", "")
            quality = [r for r in store.rows("water_quality") if area in r.get("监测站点", "")]
            nutrient = [r for r in store.rows("nutrient_monitor") if area in r.get("监测站点", "")]
            item["_link_quality"] = len(quality)
            item["_link_nutrient"] = len(nutrient)
            item["_risk_score"] = min(100, len(quality) * 10 + len(nutrient) * 15)
        return items, total

    def cross_module_snapshot(self) -> dict:
        return CrossModule.red_tide_panel(store)