"""水质监测领域服务：链接站点登记和营养盐监测，为赤潮预警提供水质基础数据。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.cross_module import CrossModule
from app.store import store


class WaterQualityService(BaseModuleService):
    MODULE = "water_quality"
    ENTITY = "水质数据"
    OPERATION_TERM = "采集数据"
    ACTION_HOLD = None
    LIST_FIELDS = ["监测站点", "水温读数", "盐度读数", "溶解氧", "pH值", "浊度", "监测时间", "备注说明"]
    REQUIRED_FIELDS = ["监测站点", "水温读数", "盐度读数"]
    STATUS_ORDER = ["待采集", "已采集", "已上传", "异常数据"]
    ACTION_RULES = {"采集数据": "已采集", "上传数据": "已上传", "标记异常": "异常数据"}
    NEGATIVE_ACTIONS = []

    def list_entries(self, *, filters=None, keyword=None, status=None, page=1, size=20):
        items, total = super().list_entries(filters=filters, keyword=keyword, status=status, page=page, size=size)
        for item in items:
            station_name = item.get("监测站点", "")
            nutrients = CrossModule.nutrients_by_station(store, station_name)
            stations = [s for s in CrossModule.stations(store) if s.get("站点名称") == station_name]
            item["_link_nutrient"] = len(nutrients)
            item["_link_station"] = stations[0].get("status", "未知") if stations else "未登记"
            item["_station_active"] = any(s.get("status") == "运行中" for s in stations)
        return items, total

    def cross_module_snapshot(self) -> dict:
        rows = store.rows(self.MODULE)
        all_stations = CrossModule.stations(store, active_only=True)
        quality_dist = {}
        for s in all_stations:
            name = s.get("站点名称", "")
            quality_dist[name] = len(CrossModule.water_quality_by_station(store, name))
        return {
            "total_quality": len(rows),
            "stations_with_data": sum(1 for v in quality_dist.values() if v > 0),
            "station_breakdown": quality_dist,
        }

    def _on_status_change(self, entry_id: int, action: str, target: str) -> None:
        if target == "异常数据":
            entry = store.find(self.MODULE, entry_id)
            if entry:
                station = entry.get("监测站点", "")
                nutrients = CrossModule.nutrients_by_station(store, station)
                for n in nutrients:
                    if n.get("status") not in ("超标预警",):
                        n["status"] = "超标预警"
                        n["abnormal"] = True