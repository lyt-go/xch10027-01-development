"""设备部署领域服务：链接各监测模块和数据校准。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.cross_module import CrossModule
from app.store import store


class EquipmentDeployService(BaseModuleService):
    MODULE = "equipment_deploy"
    ENTITY = "设备记录"
    OPERATION_TERM = "确认部署"
    ACTION_HOLD = None
    LIST_FIELDS = ["设备编号", "设备类型", "部署站点", "部署深度", "回收日期", "负责人", "设备状态", "备注说明"]
    REQUIRED_FIELDS = ["设备编号", "设备类型", "部署站点"]
    STATUS_ORDER = ["待部署", "已部署", "运行中", "已回收"]
    ACTION_RULES = {"确认部署": "已部署", "标记运行": "运行中", "回收设备": "已回收"}
    NEGATIVE_ACTIONS = []

    def list_entries(self, *, filters=None, keyword=None, status=None, page=1, size=20):
        items, total = super().list_entries(filters=filters, keyword=keyword, status=status, page=page, size=size)
        for item in items:
            station = item.get("部署站点", "")
            equipment_id = item.get("设备编号", "")
            calibrations = [r for r in store.rows("data_calibration")
                            if r.get("仪器编号") == equipment_id]
            quality = CrossModule.water_quality_by_station(store, station)
            nutrient = CrossModule.nutrients_by_station(store, station)
            item["_link_calibration"] = len(calibrations)
            item["_link_quality"] = len(quality)
            item["_link_nutrient"] = len(nutrient)
        return items, total

    def cross_module_snapshot(self) -> dict:
        return CrossModule.equipment_calibration_status(store)

    def _on_status_change(self, entry_id: int, action: str, target: str) -> None:
        if target == "运行中":
            entry = store.find(self.MODULE, entry_id)
            if entry:
                station = entry.get("部署站点", "")
                equipment_id = entry.get("设备编号", "")
                for r in store.rows("data_calibration"):
                    if r.get("仪器编号") == equipment_id and r.get("status") == "待校准":
                        r["status"] = "已校准"
                        r["pending"] = False