"""统计分析服务：时间序列分析、相关性计算、趋势预测、异常检测算法。"""
from __future__ import annotations

import math
from typing import Any


class StatisticsService:
    """提供海洋环境监测数据的统计分析能力，包括趋势预测、相关性分析、异常检测等。"""

    @staticmethod
    def pearson_correlation(x: list[float], y: list[float]) -> float:
        """皮尔逊相关系数计算两个变量间的线性相关程度。"""
        n = min(len(x), len(y))
        if n < 3:
            return 0.0
        mx = sum(x) / n
        my = sum(y) / n
        num = sum((x[i] - mx) * (y[i] - my) for i in range(n))
        dx = math.sqrt(sum((xi - mx) ** 2 for xi in x))
        dy = math.sqrt(sum((yi - my) ** 2 for yi in y))
        if dx == 0 or dy == 0:
            return 0.0
        return round(num / (dx * dy), 4)

    @staticmethod
    def linear_regression(x: list[float], y: list[float]) -> dict:
        """简单线性回归 y = a + b*x，返回系数a、b和R²。"""
        n = min(len(x), len(y))
        if n < 2:
            return {"a": 0, "b": 0, "r_squared": 0, "valid": False}
        mx = sum(x) / n
        my = sum(y) / n
        ss_xx = sum((xi - mx) ** 2 for xi in x)
        ss_yy = sum((yi - my) ** 2 for yi in y)
        ss_xy = sum((x[i] - mx) * (y[i] - my) for i in range(n))
        if ss_xx == 0:
            return {"a": my, "b": 0, "r_squared": 0, "valid": True}
        b = ss_xy / ss_xx
        a = my - b * mx
        y_pred = [a + b * xi for xi in x]
        ss_res = sum((y[i] - y_pred[i]) ** 2 for i in range(n))
        r_squared = 1 - ss_res / ss_yy if ss_yy > 0 else 0
        return {"a": round(a, 4), "b": round(b, 4), "r_squared": round(r_squared, 4), "valid": True}

    @staticmethod
    def moving_average(data: list[float], window: int = 3) -> list[float]:
        """移动平均平滑时间序列数据。"""
        if not data or window <= 0:
            return []
        result = []
        for i in range(len(data)):
            start = max(0, i - window + 1)
            window_data = data[start:i + 1]
            result.append(round(sum(window_data) / len(window_data), 2))
        return result

    @staticmethod
    def exponential_smoothing(data: list[float], alpha: float = 0.3) -> list[float]:
        """一次指数平滑法预测时间序列。"""
        if not data:
            return []
        result = [data[0]]
        for i in range(1, len(data)):
            result.append(round(alpha * data[i] + (1 - alpha) * result[-1], 2))
        return result

    @staticmethod
    def trend_detection(values: list[float]) -> dict:
        """时间序列趋势检测：上升、下降、稳定或周期性波动。"""
        if len(values) < 3:
            return {"direction": "稳定", "magnitude": 0, "confidence": "低"}
        indices = list(range(len(values)))
        reg = StatisticsService.linear_regression(indices, values)
        slope = reg["b"]
        direction = "上升" if slope > 0.01 else ("下降" if slope < -0.01 else "稳定")
        magnitude = abs(slope)
        confidence = "高" if reg["r_squared"] > 0.7 else ("中" if reg["r_squared"] > 0.3 else "低")
        return {
            "direction": direction, "magnitude": round(magnitude, 4),
            "r_squared": reg["r_squared"], "confidence": confidence,
            "slope": round(slope, 4),
        }

    @staticmethod
    def anomaly_z_score(values: list[float], threshold: float = 2.0) -> list[dict]:
        """Z-score异常检测：识别超出threshold标准差的数据点。"""
        if len(values) < 3:
            return []
        mean = sum(values) / len(values)
        variance = sum((v - mean) ** 2 for v in values) / len(values)
        std = math.sqrt(variance) if variance > 0 else 1
        anomalies = []
        for i, v in enumerate(values):
            z = abs(v - mean) / std
            if z > threshold:
                anomalies.append({"index": i, "value": v, "z_score": round(z, 2),
                                  "type": "高异常" if v > mean else "低异常"})
        return anomalies

    @staticmethod
    def iqr_outliers(values: list[float]) -> list[dict]:
        """IQR四分位距法检测异常值。"""
        if len(values) < 4:
            return []
        sorted_vals = sorted(values)
        n = len(sorted_vals)
        q1_idx = n // 4
        q3_idx = 3 * n // 4
        q1 = sorted_vals[q1_idx]
        q3 = sorted_vals[q3_idx]
        iqr = q3 - q1
        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr
        outliers = []
        for i, v in enumerate(values):
            if v < lower or v > upper:
                outliers.append({"index": i, "value": v,
                                 "bound": f"超出 [{lower:.1f}, {upper:.1f}]",
                                 "type": "低异常" if v < lower else "高异常"})
        return outliers

    @staticmethod
    def compute_summary(values: list[float]) -> dict:
        """计算数据集的描述性统计：均值、中位数、标准差、峰度、偏度等。"""
        n = len(values)
        if n == 0:
            return {"count": 0}
        sorted_v = sorted(values)
        mean = sum(values) / n
        median = sorted_v[n // 2] if n % 2 == 1 else (sorted_v[n // 2 - 1] + sorted_v[n // 2]) / 2
        variance = sum((v - mean) ** 2 for v in values) / n
        std = math.sqrt(variance)
        min_v = sorted_v[0]
        max_v = sorted_v[-1]
        # 偏度 skewness
        skew = sum(((v - mean) / std) ** 3 for v in values) / n if std > 0 else 0
        # 峰度 kurtosis
        kurt = sum(((v - mean) / std) ** 4 for v in values) / n - 3 if std > 0 else 0
        q1_idx = n // 4
        q3_idx = 3 * n // 4
        return {
            "count": n, "mean": round(mean, 4), "median": round(median, 4),
            "std": round(std, 4), "min": min_v, "max": max_v,
            "q1": sorted_v[q1_idx], "q3": sorted_v[q3_idx],
            "iqr": round(sorted_v[q3_idx] - sorted_v[q1_idx], 4),
            "skewness": round(skew, 4), "kurtosis": round(kurt, 4),
            "cv": round(std / mean * 100, 2) if mean != 0 else 0,  # 变异系数
        }

    @staticmethod
    def nutrient_enrichment_index(nitrate: list[float], phosphate: list[float],
                                  silicate: list[float] = None) -> dict:
        """营养盐富集指数(EI)：用于评估海水富营养化程度。"""
        n = min(len(nitrate), len(phosphate))
        if n == 0:
            return {"ei": 0, "level": "贫营养", "detail": {}}
        n_ratios = []
        for i in range(n):
            ratio = nitrate[i] / phosphate[i] if phosphate[i] > 0 else 100
            n_ratios.append(ratio)
        avg_ratio = sum(n_ratios) / len(n_ratios)
        avg_n = sum(nitrate) / n
        avg_p = sum(phosphate) / n
        # EI = (N/ref_N) * (P/ref_P) / 4500 — 简化公式
        ref_n, ref_p = 0.5, 0.03  # 参考浓度 μmol/L
        ei = (avg_n / ref_n) * (avg_p / ref_p) / 4500 * 100
        if ei > 3:
            level = "严重富营养化"
        elif ei > 1:
            level = "富营养化"
        elif ei > 0.3:
            level = "中营养"
        else:
            level = "贫营养"
        return {
            "ei": round(ei, 2), "level": level,
            "detail": {"avg_n": round(avg_n, 2), "avg_p": round(avg_p, 2),
                       "avg_np_ratio": round(avg_ratio, 1), "samples": n},
        }

    @staticmethod
    def biodiversity_shannon_wiener(species_counts: list[int]) -> dict:
        """Shannon-Wiener多样性指数计算。H' = -Σ(pi * ln(pi))"""
        total = sum(species_counts)
        if total == 0:
            return {"shannon": 0.0, "evenness": 0.0, "species": 0}
        proportions = [c / total for c in species_counts if c > 0]
        shannon = -sum(p * math.log(p) for p in proportions)
        max_shannon = math.log(len(proportions)) if proportions else 1
        evenness = shannon / max_shannon if max_shannon > 0 else 0
        return {
            "shannon": round(shannon, 4), "evenness": round(evenness, 4),
            "species": len(proportions), "max_shannon": round(max_shannon, 4),
        }

    @staticmethod
    def water_quality_index(wqi_params: dict) -> dict:
        """水质综合指数(WQI)：基于水温、溶解氧、pH、浊度等的综合评分。"""
        score = 0.0
        details = {}
        # 溶解氧 (满分25): DO >= 7.5 满分
        do_val = wqi_params.get("dissolved_oxygen", 7.5)
        do_score = min(25, do_val / 7.5 * 25)
        details["dissolved_oxygen"] = round(do_score, 1)
        score += do_score
        # pH (满分20): 7.5-8.5 满分
        ph = wqi_params.get("ph", 8.0)
        if 7.5 <= ph <= 8.5:
            ph_score = 20.0
        elif 6.5 <= ph <= 9.0:
            ph_score = 20.0 - abs(ph - 8.0) * 10
        else:
            ph_score = 0.0
        details["ph"] = round(ph_score, 1)
        score += ph_score
        # 浊度 (满分15): <5 NTU 满分
        turbidity = wqi_params.get("turbidity", 5)
        tur_score = max(0, 15 - turbidity * 3)
        details["turbidity"] = round(tur_score, 1)
        score += tur_score
        # 营养盐 (满分20): 氮磷综合
        nitrate = wqi_params.get("nitrate", 3)
        phosphate = wqi_params.get("phosphate", 0.2)
        n_score = max(0, 10 - nitrate / 3.5 * 10)
        p_score = max(0, 10 - phosphate / 0.2 * 10)
        nut_score = n_score + p_score
        details["nutrient"] = round(nut_score, 1)
        score += nut_score
        # 盐度 (满分10): 30-34 psu 满分
        salinity = wqi_params.get("salinity", 32)
        sal_score = max(0, 10 - abs(salinity - 32) * 2)
        details["salinity"] = round(sal_score, 1)
        score += sal_score
        # 温度 (满分10): 基于区域季节
        temp = wqi_params.get("temperature", 20)
        temp_score = max(0, 10 - abs(temp - 20) * 0.5)
        details["temperature"] = round(temp_score, 1)
        score += temp_score
        grade = "优秀" if score >= 80 else ("良好" if score >= 60 else ("一般" if score >= 40 else "较差"))
        return {"wqi": round(score, 1), "grade": grade, "details": details, "max_score": 100}

    @staticmethod
    def red_tide_risk_score(quality_params: dict, nutrient_params: dict) -> dict:
        """赤潮风险评估模型：基于水质、营养盐和气象数据计算赤潮发生风险。"""
        score = 0.0
        factors = {}
        # 水温因子 (25分): 20-28℃ 最适合
        temp = quality_params.get("temperature", 20)
        if 20 <= temp <= 28:
            t_score = 25
        elif 15 <= temp <= 32:
            t_score = 25 - abs(temp - 24) * 1.5
        else:
            t_score = 5
        factors["temperature"] = (round(t_score, 1), f"水温{temp}℃")
        score += t_score
        # 营养盐因子 (35分): 氮磷浓度高
        nitrate = nutrient_params.get("nitrate", 5)
        phosphate = nutrient_params.get("phosphate", 0.3)
        n_risk = min(20, nitrate / 1.5 * 5)
        p_risk = min(15, phosphate / 0.1 * 5)
        nut_score = n_risk + p_risk
        factors["nutrient"] = (round(nut_score, 1), f"NO3={nitrate:.1f}, PO4={phosphate:.2f}")
        score += nut_score
        # 溶解氧因子 (20分): 低氧更危险
        do_val = quality_params.get("dissolved_oxygen", 7)
        do_score = max(0, 20 - do_val * 2.5)
        factors["dissolved_oxygen"] = (round(do_score, 1), f"DO={do_val}mg/L")
        score += do_score
        # 浊度因子 (10分)
        turbidity = quality_params.get("turbidity", 5)
        tur_score = min(10, turbidity * 0.5)
        factors["turbidity"] = (round(tur_score, 1), f"NTU={turbidity}")
        score += tur_score
        # 盐度因子 (10分): 低盐度近岸风险高
        salinity = quality_params.get("salinity", 32)
        sal_score = max(0, 10 - (salinity - 25) * 0.5) if salinity > 25 else 10
        factors["salinity"] = (round(sal_score, 1), f"S={salinity}psu")
        score += sal_score
        level = "极高" if score > 80 else ("高" if score > 60 else ("中等" if score > 35 else ("低" if score > 15 else "极低")))
        return {"risk_score": round(score, 1), "level": level, "factors": factors, "max_score": 100}

    @staticmethod
    def seasonal_decomposition(values: list[float], period: int = 4) -> dict:
        """季节分解：将时间序列分解为趋势、季节性和残余分量。"""
        n = len(values)
        if n < period * 2:
            return {"error": "数据量不足", "values": values}
        # 移动平均获取趋势
        trend = StatisticsService.moving_average(values, period)
        # 去趋势
        detrended = [values[i] - trend[i] if i < len(trend) else 0 for i in range(n)]
        # 季节性分量
        seasonal = [0.0] * period
        counts = [0] * period
        for i in range(n):
            seasonal[i % period] += detrended[i]
            counts[i % period] += 1
        seasonal = [s / c if c > 0 else 0 for s, c in zip(seasonal, counts)]
        # 扩展季节性
        seasonal_ext = [seasonal[i % period] for i in range(n)]
        # 残余
        residual = [detrended[i] - seasonal_ext[i] if i < len(detrended) else 0 for i in range(n)]
        return {
            "original": values, "trend": [round(t, 2) for t in trend],
            "seasonal": [round(s, 2) for s in seasonal_ext],
            "residual": [round(r, 2) for r in residual],
            "period": period,
        }

    @staticmethod
    def cluster_analysis(features: list[list[float]], k: int = 3) -> dict:
        """K-Means 聚类分析：将观测站按多维特征分组。"""
        n = len(features)
        if n < k or not features or not features[0]:
            return {"error": "特征数据不足", "features": n, "required_min": k}
        dim = len(features[0])
        # 初始化质心: 均匀采样
        centroids = [features[int(i * n / k)][:] for i in range(k)]
        max_iter = 100
        for iteration in range(max_iter):
            # 分配簇
            clusters = [[] for _ in range(k)]
            assignments = []
            for feat in features:
                distances = [sum((feat[d] - centroids[c][d]) ** 2 for d in range(dim)) for c in range(k)]
                nearest = distances.index(min(distances))
                clusters[nearest].append(feat)
                assignments.append(nearest)
            # 更新质心
            new_centroids = []
            for c in range(k):
                if clusters[c]:
                    new_c = [sum(f[d] for f in clusters[c]) / len(clusters[c]) for d in range(dim)]
                    new_centroids.append(new_c)
                else:
                    new_centroids.append(centroids[c])
            # 检查收敛
            shifts = [sum((new_centroids[c][d] - centroids[c][d]) ** 2 for d in range(dim)) for c in range(k)]
            if max(shifts) < 1e-6:
                break
            centroids = new_centroids
        cluster_sizes = [len(clusters[c]) for c in range(k)]
        return {
            "k": k, "iterations": iteration + 1,
            "cluster_sizes": cluster_sizes,
            "centroids": [[round(v, 3) for v in c] for c in centroids],
            "assignments": assignments,
        }


stats = StatisticsService()