"""数据校准领域服务：校准各监测设备的测量精度。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.cross_module import CrossModule
from app.store import store


class DataCalibrationService(BaseModuleService):
    MODULE = "data_calibration"
    ENTITY = "校准记录"
    OPERATION_TERM = "执行校准"
    ACTION_HOLD = None
    LIST_FIELDS = ["仪器编号", "校准项目", "标准值", "实测值", "偏差分析", "校准人", "校准日期", "备注说明"]
    REQUIRED_FIELDS = ["仪器编号", "校准项目", "标准值"]
    STATUS_ORDER = ["待校准", "已校准", "已确认", "不合格"]
    ACTION_RULES = {"执行校准": "已校准", "确认结果": "已确认", "标记不合格": "不合格"}
    NEGATIVE_ACTIONS = ["标记不合格"]

    def list_entries(self, *, filters=None, keyword=None, status=None, page=1, size=20):
        items, total = super().list_entries(filters=filters, keyword=keyword, status=status, page=page, size=size)
        for item in items:
            equipment_id = item.get("仪器编号", "")
            equipment = [r for r in store.rows("equipment_deploy")
                         if r.get("设备编号") == equipment_id]
            item["_link_equipment"] = len(equipment)
            item["_equipment_status"] = equipment[0].get("status", "未部署") if equipment else "未部署"
        return items, total

    def cross_module_snapshot(self) -> dict:
        return CrossModule.equipment_calibration_status(store)