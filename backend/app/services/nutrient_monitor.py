"""营养盐监测领域服务：链接水质监测，为赤潮预警提供营养盐富集化分析。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.cross_module import CrossModule
from app.store import store


class NutrientMonitorService(BaseModuleService):
    MODULE = "nutrient_monitor"
    ENTITY = "营养盐数据"
    OPERATION_TERM = "采集水样"
    ACTION_HOLD = None
    LIST_FIELDS = ["监测站点", "硝酸盐浓度", "磷酸盐浓度", "硅酸盐浓度", "氨氮浓度", "采样深度", "监测时间", "备注说明"]
    REQUIRED_FIELDS = ["监测站点", "硝酸盐浓度", "磷酸盐浓度"]
    STATUS_ORDER = ["待采集", "已采集", "已分析", "超标预警"]
    ACTION_RULES = {"采集水样": "已采集", "提交数据": "已分析", "标记预警": "超标预警"}
    NEGATIVE_ACTIONS = []

    def list_entries(self, *, filters=None, keyword=None, status=None, page=1, size=20):
        items, total = super().list_entries(filters=filters, keyword=keyword, status=status, page=page, size=size)
        for item in items:
            station_name = item.get("监测站点", "")
            quality = CrossModule.water_quality_by_station(store, station_name)
            area = station_name
            redtide = CrossModule.red_tide_alerts_by_sea(store, area)
            item["_link_quality"] = len(quality)
            item["_link_redtide"] = len(redtide)
            item["_eutrophication_risk"] = "高" if item.get("status") == "超标预警" else "中"
        return items, total

    def cross_module_snapshot(self) -> dict:
        return {
            "nutrient_warning": len([r for r in store.rows(self.MODULE) if r.get("status") == "超标预警"]),
            "total_nutrients": len(store.rows(self.MODULE)),
        }