"""统计分析API：趋势预测、相关性分析、水质指数、赤潮风险评估、时空分析、生态建模。"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Path, Query
from pydantic import BaseModel

from app.store import store
from app.services.statistics import StatisticsService
from app.services.cross_module import CrossModule

router = APIRouter(prefix="/api/stats", tags=["统计分析"])


class TrendRequest(BaseModel):
    values: list[float]
    window: int = 3


class CorrelationRequest(BaseModel):
    x: list[float]
    y: list[float]


class WQIRequest(BaseModel):
    dissolved_oxygen: float = 7.5
    ph: float = 8.0
    turbidity: float = 5.0
    nitrate: float = 3.0
    phosphate: float = 0.2
    salinity: float = 32.0
    temperature: float = 20.0


class RedTideRiskRequest(BaseModel):
    temperature: float = 24.0
    dissolved_oxygen: float = 7.0
    turbidity: float = 5.0
    salinity: float = 32.0
    nitrate: float = 5.0
    phosphate: float = 0.3


class ClusterRequest(BaseModel):
    features: list[list[float]]
    k: int = 3


@router.post("/correlation")
def compute_correlation(req: CorrelationRequest) -> dict:
    """皮尔逊相关系数计算"""
    corr = StatisticsService.pearson_correlation(req.x, req.y)
    strength = "强" if abs(corr) > 0.7 else ("中等" if abs(corr) > 0.3 else "弱")
    return {"correlation": corr, "strength": strength,
            "direction": "正相关" if corr > 0 else ("负相关" if corr < 0 else "无相关")}


@router.post("/trend")
def detect_trend(req: TrendRequest) -> dict:
    """时间序列趋势检测"""
    trend = StatisticsService.trend_detection(req.values)
    ma = StatisticsService.moving_average(req.values, req.window)
    return {"trend": trend, "moving_average": ma}


@router.post("/regression")
def linear_regression_analysis(req: CorrelationRequest) -> dict:
    """线性回归分析"""
    return StatisticsService.linear_regression(req.x, req.y)


@router.post("/anomaly-zscore")
def z_score_anomaly(req: TrendRequest = None) -> dict:
    """Z-Score异常检测"""
    from app.store import store as s
    if req is None:
        vals = _extract_all_quality_values(s)
    else:
        vals = req.values
    anomalies = StatisticsService.anomaly_z_score(vals)
    return {"anomalies": anomalies, "total_values": len(vals), "anomaly_count": len(anomalies)}


@router.post("/anomaly-iqr")
def iqr_anomaly(req: TrendRequest = None) -> dict:
    """IQR异常检测"""
    if req is None:
        vals = _extract_all_quality_values(store)
    else:
        vals = req.values
    outliers = StatisticsService.iqr_outliers(vals)
    return {"outliers": outliers, "total_values": len(vals), "outlier_count": len(outliers)}


@router.post("/summary")
def descriptive_summary(req: TrendRequest) -> dict:
    """描述性统计汇总"""
    return StatisticsService.compute_summary(req.values)


@router.post("/water-quality-index")
def water_quality_index(req: WQIRequest) -> dict:
    """综合水质指数(WQI)计算"""
    params = {
        "dissolved_oxygen": req.dissolved_oxygen, "ph": req.ph,
        "turbidity": req.turbidity, "nitrate": req.nitrate,
        "phosphate": req.phosphate, "salinity": req.salinity,
        "temperature": req.temperature,
    }
    return StatisticsService.water_quality_index(params)


@router.post("/red-tide-risk")
def red_tide_risk_assessment(req: RedTideRiskRequest) -> dict:
    """赤潮风险评估"""
    quality = {
        "temperature": req.temperature, "dissolved_oxygen": req.dissolved_oxygen,
        "turbidity": req.turbidity, "salinity": req.salinity,
    }
    nutrient = {"nitrate": req.nitrate, "phosphate": req.phosphate}
    return StatisticsService.red_tide_risk_score(quality, nutrient)


@router.post("/nutrient-enrichment")
def nutrient_enrichment_index_calc(nitrate: list[float] = None,
                                   phosphate: list[float] = None,
                                   silicate: list[float] = None) -> dict:
    """营养盐富集指数计算"""
    if nitrate is None:
        nitrate = [3.5, 5.2, 8.1, 12.3, 18.5]
    if phosphate is None:
        phosphate = [0.22, 0.35, 0.48, 0.95, 1.82]
    return StatisticsService.nutrient_enrichment_index(nitrate, phosphate, silicate)


@router.post("/biodiversity-index")
def biodiversity_calc(species_counts: list[int]) -> dict:
    """生物多样性指数计算"""
    return StatisticsService.biodiversity_shannon_wiener(species_counts)


@router.post("/seasonal-decomposition")
def seasonal_decomp(req: TrendRequest) -> dict:
    """季节分解分析"""
    period = req.window if req.window >= 2 else 4
    return StatisticsService.seasonal_decomposition(req.values, period)


@router.post("/cluster")
def cluster_data(req: ClusterRequest) -> dict:
    """K-Means聚类分析"""
    return StatisticsService.cluster_analysis(req.features, req.k)


@router.post("/exponential-smoothing")
def exponential_smooth(req: TrendRequest, alpha: float = Query(default=0.3, ge=0.01, le=1.0)) -> dict:
    """指数平滑预测"""
    smoothed = StatisticsService.exponential_smoothing(req.values, alpha)
    return {"smoothed": smoothed, "original": req.values, "alpha": alpha}


@router.get("/station-trend/{station}")
def station_trend_analysis(station: str = Path(...)) -> dict:
    """某站点的水质趋势分析（自动提取数据）"""
    quality = _extract_quality_arrays(store, station)
    nutrient = _extract_nutrient_arrays(store, station)
    result = {"station": station}
    if quality["temps"]:
        result["temperature_trend"] = StatisticsService.trend_detection(quality["temps"])
        result["do_trend"] = StatisticsService.trend_detection(quality["do_vals"])
        result["quality_summary"] = StatisticsService.compute_summary(quality["temps"])
    if nutrient["nitrates"]:
        result["nutrient_trend"] = StatisticsService.trend_detection(nutrient["nitrates"])
        result["nutrient_ei"] = StatisticsService.nutrient_enrichment_index(
            nutrient["nitrates"], nutrient["phosphates"])
    return result


def _extract_all_quality_values(store) -> list[float]:
    """提取所有水质温度值用于异常检测。"""
    rows = store.rows("water_quality")
    vals = []
    for r in rows:
        try:
            vals.append(float(str(r.get("水温读数", "0")).replace("℃", "")))
        except:
            pass
    return vals


def _extract_quality_arrays(store, station: str) -> dict:
    rows = [r for r in store.rows("water_quality") if r.get("监测站点") == station]
    temps, do_vals, turb = [], [], []
    for r in rows:
        try:
            temps.append(float(str(r.get("水温读数", "0")).replace("℃", "")))
            do_vals.append(float(str(r.get("溶解氧", "0")).replace("mg/L", "")))
            turb.append(float(str(r.get("浊度", "0")).replace("NTU", "")))
        except:
            pass
    return {"temps": temps, "do_vals": do_vals, "turbidity": turb}


def _extract_nutrient_arrays(store, station: str) -> dict:
    rows = [r for r in store.rows("nutrient_monitor") if r.get("监测站点") == station]
    nitrates, phosphates, silicates = [], [], []
    for r in rows:
        try:
            nitrates.append(float(str(r.get("硝酸盐浓度", "0")).replace("μmol/L", "")))
            phosphates.append(float(str(r.get("磷酸盐浓度", "0")).replace("μmol/L", "")))
            silicates.append(float(str(r.get("硅酸盐浓度", "0")).replace("μmol/L", "")))
        except:
            pass
    return {"nitrates": nitrates, "phosphates": phosphates, "silicates": silicates}


@router.get("/ocean-health-score")
def ocean_health_score(station: str = Query(...)) -> dict:
    """海洋健康综合评分：结合水质、生物、底质等多维度评估"""
    quality = [r for r in store.rows("water_quality") if r.get("监测站点") == station]
    nutrient = [r for r in store.rows("nutrient_monitor") if r.get("监测站点") == station]
    plankton = [r for r in store.rows("plankton_survey") if station in r.get("调查站点", "")]
    benthos = [r for r in store.rows("benthos_survey") if station in r.get("调查站点", "")]
    sediment = [r for r in store.rows("sediment_analysis") if station in r.get("采样站点", "")]
    biodiversity = [r for r in store.rows("biodiversity_index") if station in r.get("评估区域", "")]
    pollution = [r for r in store.rows("pollution_source") if station in r.get("排查区域", "")]

    q_normal = sum(1 for r in quality if not r.get("abnormal"))
    n_normal = sum(1 for r in nutrient if r.get("status") != "超标预警")
    quality_score = round(q_normal / max(len(quality), 1) * 25, 1)
    nutrient_score = round(n_normal / max(len(nutrient), 1) * 15, 1)
    bio_score = min(25, (len(plankton) + len(benthos)) * 5)
    sed_score = min(10, len(sediment) * 2.5)
    biodiversity_score = min(15, len(biodiversity) * 5)
    pollution_penalty = sum(10 for p in pollution if p.get("status") == "已确认")
    total = min(100, quality_score + nutrient_score + bio_score + sed_score + biodiversity_score - pollution_penalty)
    total = max(0, total)
    return {
        "station": station,
        "total_score": round(total, 1),
        "grade": "优秀" if total >= 80 else ("良好" if total >= 60 else ("一般" if total >= 40 else "较差")),
        "sub_scores": {
            "water_quality": quality_score,
            "nutrient": nutrient_score,
            "biology": bio_score,
            "sediment": sed_score,
            "biodiversity": biodiversity_score,
            "pollution_penalty": -pollution_penalty,
        },
        "data_sources": {
            "quality": len(quality), "nutrient": len(nutrient),
            "plankton": len(plankton), "benthos": len(benthos),
            "sediment": len(sediment), "biodiversity": len(biodiversity),
            "pollution": len(pollution),
        },
    }


@router.get("/inter-station-correlation")
def inter_station_correlation() -> dict:
    """站点间相关性分析：比较不同站点水质参数的相似度"""
    all_stations = CrossModule.stations(store)
    station_avgs = {}
    for s in all_stations:
        name = s.get("站点名称", "")
        quality = CrossModule.water_quality_by_station(store, name)
        temps = []
        for q in quality:
            try:
                temps.append(float(str(q.get("水温读数", "0")).replace("℃", "")))
            except:
                pass
        station_avgs[name] = {
            "avg_temp": round(sum(temps) / max(len(temps), 1), 1) if temps else None,
            "sample_count": len(temps),
        }
    correlations = []
    names = list(station_avgs.keys())
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            ni, nj = names[i], names[j]
            ti = station_avgs[ni]["avg_temp"]
            tj = station_avgs[nj]["avg_temp"]
            if ti is not None and tj is not None:
                diff = round(abs(ti - tj), 1)
                correlations.append({
                    "station_a": ni, "station_b": nj,
                    "avg_temp_a": ti, "avg_temp_b": tj,
                    "temp_difference": diff,
                    "similarity": "相似" if diff < 2 else ("中等" if diff < 5 else "差异较大"),
                })
    correlations.sort(key=lambda x: x["temp_difference"])
    return {"total_pairs": len(correlations), "correlations": correlations[:15]}


@router.get("/system-health-summary")
def system_health_summary() -> dict:
    """系统健康总览：汇总所有监测维度的关键指标"""
    overview = CrossModule.ocean_data_overview(store)
    audit = CrossModule.cross_module_full_audit(store)
    outlier = CrossModule.outlier_detection(store)
    efficiency = CrossModule.monitoring_efficiency_metrics(store)
    quality_checklist = CrossModule.data_quality_checklist(store)
    summary = {
        "system": overview["system"],
        "version": overview["version"],
        "timestamp": overview["generated_at"],
        "health_status": "正常" if outlier["system_status"] == "正常" else "需关注",
        "key_metrics": {
            "total_stations": overview["stations"],
            "active_stations": overview["active_stations"],
            "total_records": overview["total_records"],
            "active_red_tide_alerts": overview["red_tide_active"],
            "deployed_equipment": overview["deployed_equipment"],
            "published_reports": overview["published_assessments"],
        },
        "data_chains_active": sum(1 for v in overview["data_chains"].values() if v),
        "data_chains_total": len(overview["data_chains"]),
        "audit_issues": audit["total_issues"],
        "anomaly_count": outlier["total_abnormal"],
        "pending_count": outlier["total_pending"],
        "avg_efficiency": efficiency["average_efficiency"],
        "quality_checks_passed": sum(1 for c in quality_checklist["checks"] if c["status"] == "通过"),
        "quality_checks_total": quality_checklist["total_checks"],
    }
    return summary


@router.get("/ecological-modeling/{station}")
def ecological_modeling(station: str = Path(...)) -> dict:
    """生态建模：基于多模态数据的生态系统评估建模"""
    quality = [r for r in store.rows("water_quality") if r.get("监测站点") == station]
    nutrient = [r for r in store.rows("nutrient_monitor") if r.get("监测站点") == station]
    plankton = [r for r in store.rows("plankton_survey") if station in r.get("调查站点", "")]
    benthos = [r for r in store.rows("benthos_survey") if station in r.get("调查站点", "")]
    sediment = [r for r in store.rows("sediment_analysis") if station in r.get("采样站点", "")]
    biodiversity = [r for r in store.rows("biodiversity_index") if station in r.get("评估区域", "")]
    assessment = [r for r in store.rows("assessment_report") if station in r.get("评价海域", "")]

    model = {
        "station": station,
        "ecosystem_type": "近岸" if len(sediment) > 0 else "开阔海域",
        "trophic_state": "富营养化" if len([n for n in nutrient if n.get("status") == "超标预警"]) > 0 else "中等营养化",
        "biodiversity_state": "丰富" if len(plankton) + len(benthos) > 3 else "贫乏",
        "disturbance_level": "受干扰" if len([a for a in assessment if a.get("环境等级") == "较差"]) > 0 else "相对稳定",
        "recovery_potential": "高" if len(biodiversity) > 0 else "低",
        "data_availability": {
            "physical": len(quality),
            "chemical": len(nutrient),
            "biological": len(plankton) + len(benthos),
            "geological": len(sediment),
            "ecological": len(biodiversity),
            "management": len(assessment),
        },
        "recommendations": [],
    }
    if model["trophic_state"] == "富营养化":
        model["recommendations"].append("建议加强陆源营养盐输入管控")
    if model["biodiversity_state"] == "贫乏":
        model["recommendations"].append("建议增加生物多样性补充调查")
    if model["disturbance_level"] == "受干扰":
        model["recommendations"].append("建议启动生态修复措施")
    if model["data_availability"]["biological"] == 0:
        model["recommendations"].append("缺少生物调查数据，建议尽快安排航次")
    if not model["recommendations"]:
        model["recommendations"].append("生态系统状况良好，保持常规监测即可")
    return model


@router.get("/multi-indicator-composite")
def multi_indicator_composite(station: str = Query(...)) -> dict:
    """多指标综合指数：M-AMBI生态质量综合评估"""
    all_quality = [r for r in store.rows("water_quality") if r.get("监测站点") == station]
    all_nutrient = [r for r in store.rows("nutrient_monitor") if r.get("监测站点") == station]
    all_benthos = [r for r in store.rows("benthos_survey") if station in r.get("调查站点", "")]
    all_pollution = [r for r in store.rows("pollution_source") if station in r.get("排查区域", "")]
    indicators = {}
    if all_quality:
        temps = [float(str(r.get("水温读数", "0")).replace("℃", "")) for r in all_quality
                 if str(r.get("水温读数", "")).replace("℃", "").replace(".", "").isdigit()]
        do_vals = [float(str(r.get("溶解氧", "0")).replace("mg/L", "")) for r in all_quality
                   if str(r.get("溶解氧", "")).replace("mg/L", "").replace(".", "").isdigit()]
        indicators["avg_temperature"] = round(sum(temps) / max(len(temps), 1), 1)
        indicators["avg_dissolved_oxygen"] = round(sum(do_vals) / max(len(do_vals), 1), 1)
        indicators["temperature_quality"] = "正常" if temps and all(5 <= t <= 30 for t in temps) else "异常"
    if all_nutrient:
        nitrates = [float(str(r.get("硝酸盐浓度", "0")).replace("μmol/L", "")) for r in all_nutrient
                    if str(r.get("硝酸盐浓度", "")).replace("μmol/L", "").replace(".", "").isdigit()]
        phosphates = [float(str(r.get("磷酸盐浓度", "0")).replace("μmol/L", "")) for r in all_nutrient
                      if str(r.get("磷酸盐浓度", "")).replace("μmol/L", "").replace(".", "").isdigit()]
        indicators["avg_nitrate"] = round(sum(nitrates) / max(len(nitrates), 1), 2)
        indicators["avg_phosphate"] = round(sum(phosphates) / max(len(phosphates), 1), 2)
        ratio = indicators["avg_nitrate"] / max(indicators["avg_phosphate"], 0.01)
        indicators["n_p_ratio"] = round(ratio, 1)
        indicators["eutrophication_risk"] = "高" if ratio > 30 else ("中" if ratio > 16 else "低")
    if all_benthos:
        biomasses = []
        for r in all_benthos:
            biomass_val = str(r.get("生物量", "0"))
            try:
                biomasses.append(float(biomass_val.replace("g/m²", "")))
            except:
                pass
        indicators["avg_biomass"] = round(sum(biomasses) / max(len(biomasses), 1), 1) if biomasses else 0
        indicators["benthos_species"] = len(all_benthos)
    indicators["pollution_count"] = len(all_pollution)
    indicators["pollution_confirmed"] = sum(1 for p in all_pollution if p.get("status") == "已确认")
    total_score = 100
    if indicators.get("eutrophication_risk") == "高":
        total_score -= 25
    if indicators.get("pollution_confirmed", 0) > 0:
        total_score -= 20
    if indicators.get("avg_dissolved_oxygen", 10) < 5:
        total_score -= 15
    if indicators.get("temperature_quality") == "异常":
        total_score -= 10
    indicators["composite_score"] = max(0, total_score)
    indicators["grade"] = "良好" if total_score >= 80 else ("一般" if total_score >= 60 else ("较差" if total_score >= 40 else "差"))
    return {"station": station, "indicators": indicators, "data_coverage": {
        "quality": len(all_quality) > 0, "nutrient": len(all_nutrient) > 0,
        "benthos": len(all_benthos) > 0, "pollution": len(all_pollution) > 0}}


@router.get("/long-term-trend")
def long_term_trend(station: str = Query(...), indicator: str = Query(default="temperature")) -> dict:
    """长期趋势分析：根据历史数据预测未来趋势"""
    quality = [r for r in store.rows("water_quality") if r.get("监测站点") == station]
    nutrient = [r for r in store.rows("nutrient_monitor") if r.get("监测站点") == station]
    values = []
    timestamps = []
    if indicator in ("temperature", "oxygen", "ph", "turbidity"):
        field_map = {"temperature": ("水温读数", "℃"), "oxygen": ("溶解氧", "mg/L"),
                     "ph": ("pH值", ""), "turbidity": ("浊度", "NTU")}
        field, suffix = field_map[indicator]
        for r in quality:
            try:
                v = float(str(r.get(field, "0")).replace(suffix, ""))
                values.append(v)
                timestamps.append(r.get("监测时间", ""))
            except:
                pass
    elif indicator in ("nitrate", "phosphate"):
        field = "硝酸盐浓度" if indicator == "nitrate" else "磷酸盐浓度"
        for r in nutrient:
            try:
                v = float(str(r.get(field, "0")).replace("μmol/L", ""))
                values.append(v)
                timestamps.append(r.get("监测时间", ""))
            except:
                pass
    if len(values) < 2:
        return {"station": station, "indicator": indicator, "error": "数据不足",
                "data_points": len(values)}
    trend = StatisticsService.trend_detection(values)
    indices = list(range(len(values)))
    reg = StatisticsService.linear_regression(indices, values)
    next_val = reg["a"] + reg["b"] * len(values) if reg["valid"] else values[-1]
    summary = StatisticsService.compute_summary(values)
    return {
        "station": station, "indicator": indicator, "data_points": len(values),
        "current_value": values[-1] if values else None,
        "trend": trend, "regression": reg,
        "predicted_next": round(next_val, 2) if reg["valid"] else None,
        "summary": summary,
    }


@router.get("/seasonal-profile/{station}")
def seasonal_profile(station: str = Path(...)) -> dict:
    """站点季节性剖面分析"""
    quality = [r for r in store.rows("water_quality") if r.get("监测站点") == station]
    nutrient = [r for r in store.rows("nutrient_monitor") if r.get("监测站点") == station]
    seasons = {"冬": [12, 1, 2], "春": [3, 4, 5], "夏": [6, 7, 8], "秋": [9, 10, 11]}

    def get_month(dt_str):
        try:
            return int(str(dt_str).split("-")[1])
        except:
            return 1

    def get_season(month):
        for s, months in seasons.items():
            if month in months:
                return s
        return "未知"

    quality_by_season = {s: {"temps": [], "do_vals": [], "ph_vals": []} for s in seasons}
    for r in quality:
        month = get_month(r.get("监测时间", ""))
        season = get_season(month)
        try:
            t = float(str(r.get("水温读数", "0")).replace("℃", ""))
            quality_by_season[season]["temps"].append(t)
        except:
            pass
        try:
            d = float(str(r.get("溶解氧", "0")).replace("mg/L", ""))
            quality_by_season[season]["do_vals"].append(d)
        except:
            pass
        try:
            p = float(str(r.get("pH值", "0")))
            quality_by_season[season]["ph_vals"].append(p)
        except:
            pass

    nutrient_by_season = {s: {"nitrates": [], "phosphates": []} for s in seasons}
    for r in nutrient:
        month = get_month(r.get("监测时间", ""))
        season = get_season(month)
        try:
            n = float(str(r.get("硝酸盐浓度", "0")).replace("μmol/L", ""))
            nutrient_by_season[season]["nitrates"].append(n)
        except:
            pass
        try:
            p = float(str(r.get("磷酸盐浓度", "0")).replace("μmol/L", ""))
            nutrient_by_season[season]["phosphates"].append(p)
        except:
            pass

    summary = {}
    for s in seasons:
        qs = quality_by_season[s]
        ns = nutrient_by_season[s]
        summary[s] = {
            "avg_temp": round(sum(qs["temps"]) / max(len(qs["temps"]), 1), 1) if qs["temps"] else None,
            "avg_do": round(sum(qs["do_vals"]) / max(len(qs["do_vals"]), 1), 1) if qs["do_vals"] else None,
            "avg_ph": round(sum(qs["ph_vals"]) / max(len(qs["ph_vals"]), 1), 2) if qs["ph_vals"] else None,
            "avg_nitrate": round(sum(ns["nitrates"]) / max(len(ns["nitrates"]), 1), 2) if ns["nitrates"] else None,
            "avg_phosphate": round(sum(ns["phosphates"]) / max(len(ns["phosphates"]), 1), 2) if ns["phosphates"] else None,
            "sample_count": len(qs["temps"]),
        }
    return {"station": station, "seasonal_profile": summary}


@router.get("/module-cross-coverage")
def module_cross_coverage() -> dict:
    """模块交叉覆盖率"""
    all_modules = store.module_names()
    stations = CrossModule.stations(store)
    station_names = {s.get("站点名称", "") for s in stations}
    coverage = {}
    for mod in all_modules:
        rows = store.rows(mod)
        total = len(rows)
        if total == 0:
            coverage[mod] = {"total": 0, "referenced": 0, "coverage": "0%", "status": "无数据"}
            continue
        referenced = 0
        for r in rows:
            for f in ["监测站点", "调查站点", "采样站点", "测量站点", "观测站点", "部署站点",
                      "评估区域", "排查区域", "覆盖海域", "评价海域"]:
                if r.get(f, "") in station_names:
                    referenced += 1
                    break
        pct = round(referenced / total * 100, 1) if total > 0 else 0
        coverage[mod] = {
            "total": total, "referenced": referenced,
            "coverage": f"{pct}%",
            "status": "充分" if pct > 50 else ("一般" if pct > 20 else "不足"),
        }
    fully_covered = sum(1 for m in coverage.values() if m.get("status") == "充分")
    return {"modules": coverage, "fully_covered": fully_covered, "total_modules": len(all_modules)}