"""浮游生物调查领域服务：链接底栖生物、沉积物和生物多样性评估。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.cross_module import CrossModule
from app.store import store


class PlanktonSurveyService(BaseModuleService):
    MODULE = "plankton_survey"
    ENTITY = "浮游生物记录"
    OPERATION_TERM = "开始调查"
    ACTION_HOLD = None
    LIST_FIELDS = ["调查站点", "网具型号", "采样深度", "优势物种", "个体密度", "调查人", "调查日期", "备注说明"]
    REQUIRED_FIELDS = ["调查站点", "网具型号", "采样深度"]
    STATUS_ORDER = ["待调查", "已调查", "已鉴定", "已归档"]
    ACTION_RULES = {"开始调查": "已调查", "提交记录": "已鉴定", "鉴定物种": "已归档"}
    NEGATIVE_ACTIONS = []

    def list_entries(self, *, filters=None, keyword=None, status=None, page=1, size=20):
        items, total = super().list_entries(filters=filters, keyword=keyword, status=status, page=page, size=size)
        for item in items:
            site = item.get("调查站点", "")
            benthos = CrossModule.benthos_by_station(store, site)
            sediment = CrossModule.sediment_by_station(store, site)
            biodiversity = CrossModule.biodiversity_for_area(store, site)
            item["_link_benthos"] = len(benthos)
            item["_link_sediment"] = len(sediment)
            item["_link_biodiversity"] = len(biodiversity)
        return items, total