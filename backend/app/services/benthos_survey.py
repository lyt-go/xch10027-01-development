"""底栖生物调查领域服务：链接浮游生物、沉积物和生物多样性评估。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.cross_module import CrossModule
from app.store import store


class BenthosSurveyService(BaseModuleService):
    MODULE = "benthos_survey"
    ENTITY = "底栖生物记录"
    OPERATION_TERM = "开始调查"
    ACTION_HOLD = None
    LIST_FIELDS = ["调查站点", "底质类型", "采样工具", "物种组成", "生物量", "调查人", "调查日期", "备注说明"]
    REQUIRED_FIELDS = ["调查站点", "底质类型", "采样工具"]
    STATUS_ORDER = ["待调查", "已调查", "已鉴定", "已分析"]
    ACTION_RULES = {"开始调查": "已调查", "提交报告": "已鉴定", "鉴定分析": "已分析"}
    NEGATIVE_ACTIONS = []

    def list_entries(self, *, filters=None, keyword=None, status=None, page=1, size=20):
        items, total = super().list_entries(filters=filters, keyword=keyword, status=status, page=page, size=size)
        for item in items:
            site = item.get("调查站点", "")
            plankton = CrossModule.plankton_by_station(store, site)
            sediment = CrossModule.sediment_by_station(store, site)
            habitat = CrossModule.habitat_maps(store, site)
            item["_link_plankton"] = len(plankton)
            item["_link_sediment"] = len(sediment)
            item["_link_habitat"] = len(habitat)
        return items, total