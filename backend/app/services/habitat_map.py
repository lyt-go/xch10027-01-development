"""栖息地制图领域服务：基于各调查数据绘制海底栖息地分布图。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.cross_module import CrossModule
from app.store import store


class HabitatMapService(BaseModuleService):
    MODULE = "habitat_map"
    ENTITY = "栖息地图层"
    OPERATION_TERM = "提交图层"
    ACTION_HOLD = None
    LIST_FIELDS = ["图层名称", "覆盖海域", "底质类型", "植被分布", "地形特征", "制图人", "更新日期", "备注说明"]
    REQUIRED_FIELDS = ["图层名称", "覆盖海域", "底质类型"]
    STATUS_ORDER = ["待绘制", "已绘制", "已发布", "待更新"]
    ACTION_RULES = {"提交图层": "已绘制", "发布图层": "已发布", "更新图层": "待更新"}
    NEGATIVE_ACTIONS = []

    def list_entries(self, *, filters=None, keyword=None, status=None, page=1, size=20):
        items, total = super().list_entries(filters=filters, keyword=keyword, status=status, page=page, size=size)
        for item in items:
            area = item.get("覆盖海域", "")
            plankton = [r for r in store.rows("plankton_survey") if area in r.get("调查站点", "")]
            benthos = [r for r in store.rows("benthos_survey") if area in r.get("调查站点", "")]
            sediment = [r for r in store.rows("sediment_analysis") if area in r.get("采样站点", "")]
            item["_link_plankton"] = len(plankton)
            item["_link_benthos"] = len(benthos)
            item["_link_sediment"] = len(sediment)
            item["_survey_basis"] = "充足" if len(plankton) + len(benthos) + len(sediment) > 3 else "数据不足"
        return items, total

    def cross_module_snapshot(self) -> dict:
        return CrossModule.habitat_overview(store)