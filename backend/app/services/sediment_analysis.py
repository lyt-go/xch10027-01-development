"""沉积物分析领域服务：链接浮游生物、底栖生物和栖息地制图。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.cross_module import CrossModule
from app.store import store


class SedimentAnalysisService(BaseModuleService):
    MODULE = "sediment_analysis"
    ENTITY = "沉积物样品"
    OPERATION_TERM = "开始分析"
    ACTION_HOLD = None
    LIST_FIELDS = ["采样站点", "采样深度", "粒度组成", "有机碳含量", "重金属指标", "分析人", "分析日期", "备注说明"]
    REQUIRED_FIELDS = ["采样站点", "采样深度", "粒度组成"]
    STATUS_ORDER = ["待分析", "分析中", "已提交", "已复核"]
    ACTION_RULES = {"开始分析": "分析中", "提交结果": "已提交", "复核通过": "已复核"}
    NEGATIVE_ACTIONS = []

    def list_entries(self, *, filters=None, keyword=None, status=None, page=1, size=20):
        items, total = super().list_entries(filters=filters, keyword=keyword, status=status, page=page, size=size)
        for item in items:
            site = item.get("采样站点", "")
            plankton = CrossModule.plankton_by_station(store, site)
            benthos = CrossModule.benthos_by_station(store, site)
            habitat = CrossModule.habitat_maps(store, site)
            item["_link_plankton"] = len(plankton)
            item["_link_benthos"] = len(benthos)
            item["_link_habitat"] = len(habitat)
        return items, total