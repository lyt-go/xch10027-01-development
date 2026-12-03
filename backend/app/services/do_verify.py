"""采样校准核验领域服务。

业务主线（水质监测 · 溶氧采纳回执）：

    DO 样本（实际采样时间 + 仪器编号 + 溶氧读数）
        → 按“采样时刻”匹配该仪器在有效窗内、且已通过的常规校准
        → 签发不可变的《溶氧采纳回执》，冻结当时采用的校准记录快照与读数
        → 分析员凭回执发出低氧判定（已发出 / 待办结）
        → DO-3 追溯更正送达：只新增更正校准记录，绝不改写回执与原结论凭据
        → 接班人按同一编号查询已落库回执，可接手并提交办结
        → 低氧判定与复测都锚定原回执/原校准凭据；办结按落库状态原子仲裁，
          原班与接班两个入口只有一方能完成本轮。

所有跨实体核对由 ``detail`` / ``reconciliation`` 统一装配，
重开办理详情页时回执、实际采用读数、校准记录三者必须对得上。
"""
from __future__ import annotations

import copy
import re
from datetime import datetime
from typing import Any

from app.seed import SEED_ROWS
from app.store import store

# 本工作流拥有的落库集合（均在 seed.SEED_ROWS 中登记，Store 启动时建表）。
DO_COLLECTIONS = ["do_sample", "do_receipt", "do_check", "hypoxia_case", "do_retest"]

# 只有这些状态的校准记录算“通过校准”，可作为采纳凭据。
VALID_CAL_STATUS = {"已校准", "已确认"}
# 追溯更正是审计链记录，不能当作新样本的常规采纳凭据，也不能替换已冻结回执。
CORRECTION_KIND = "追溯更正"

LOW_OXYGEN_THRESHOLD = 5.0  # mg/L，海水低氧判定工作阈值

ENTRY_ORIGINAL = "原班入口"
ENTRY_SUCCESSOR = "接班入口"


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def parse_dt(value: Any) -> datetime | None:
    """宽松解析采样/校准时间；纯日期按当天 00:00 处理。"""
    if value is None:
        return None
    text = str(value).strip()
    if not text or text in ("待测", "—", "-"):
        return None
    text = text.replace("T", " ").replace("/", "-")
    # 去掉秒以后的时区尾巴（如 +08:00），本系统全部使用本地标称时间。
    text = re.sub(r"[+-]\d{2}:\d{2}$", "", text).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def extract_do_value(value: Any) -> float | None:
    """从 '2.90mg/L' / 2.9 / '2.90' 中提取溶氧数值。"""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    match = re.search(r"-?\d+(?:\.\d+)?", str(value).replace(",", ""))
    return float(match.group(0)) if match else None


def doc_suffix(sample_no: str) -> str:
    """样本编号 → 单据号后缀：wq_17 / wq-17 / WQ17 统一为 WQ17。"""
    return re.sub(r"[^A-Z0-9]+", "", str(sample_no).upper())


def normalize_entry(entry: str | None) -> str:
    text = (entry or "").strip()
    if "接班" in text or "接替" in text or "继任" in text:
        return ENTRY_SUCCESSOR
    if "原班" in text or "本班" in text or "原值班" in text:
        return ENTRY_ORIGINAL
    return text or ENTRY_ORIGINAL


def _next_id(rows: list[dict[str, Any]]) -> int:
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1


class DoVerifyService:
    """采样校准核验 + 溶氧采纳回执 + 低氧判定/复测办理。"""

    # ──────────────────────────────────────────────────────────────
    # 查询与看板
    # ──────────────────────────────────────────────────────────────

    def board(self) -> dict[str, Any]:
        samples = store.rows("do_sample")
        receipts = store.rows("do_receipt")
        checks = store.rows("do_check")
        cases = store.rows("hypoxia_case")
        retests = store.rows("do_retest")
        calibrations = store.rows("data_calibration")
        corrections = [c for c in calibrations if c.get("校准类型") == CORRECTION_KIND]
        return {
            "threshold_mg_l": LOW_OXYGEN_THRESHOLD,
            "counts": {
                "samples": len(samples),
                "receipts": len(receipts),
                "checks": len(checks),
                "adopted": sum(1 for s in samples if s.get("核验状态") == "采纳"),
                "rejected": sum(1 for c in checks if c.get("核验结果") == "不予采纳"),
                "hypoxia_cases": len(cases),
                "cases_open": sum(1 for c in cases if c.get("状态") == "已发出"),
                "cases_closed": sum(1 for c in cases if c.get("状态") == "已办结"),
                "retests": len(retests),
                "retests_open": sum(1 for r in retests if r.get("状态") in ("已申请", "已受理", "复测中")),
                "corrections": len(corrections),
            },
            "cases": cases,
            "retests": retests,
            "receipts": receipts,
            "corrections": corrections,
        }

    def instruments(self, at: str | None = None, station: str | None = None) -> list[dict[str, Any]]:
        """列出溶氧类仪器及其校准时间窗；可按某一采样时刻给出当前适用校准。"""
        moment = parse_dt(at) if at else None
        result: list[dict[str, Any]] = []
        for eq in store.rows("equipment_deploy"):
            eid = str(eq.get("设备编号", ""))
            etype = str(eq.get("设备类型", ""))
            if not (eid.startswith("DO") or "溶解氧" in etype or "溶氧" in etype):
                continue
            if station and station not in str(eq.get("部署站点", "")):
                continue
            cals = [c for c in store.rows("data_calibration") if c.get("仪器编号") == eid]
            cal_views = []
            for c in sorted(cals, key=lambda x: str(x.get("生效时间") or x.get("校准日期") or "")):
                vf = parse_dt(c.get("生效时间") or c.get("校准日期"))
                vt = parse_dt(c.get("失效时间"))
                cal_views.append({
                    "id": c.get("id"),
                    "校准凭据号": c.get("校准凭据号", ""),
                    "校准项目": c.get("校准项目", ""),
                    "校准类型": c.get("校准类型", "常规校准"),
                    "status": c.get("status", ""),
                    "校准人": c.get("校准人", ""),
                    "校准日期": c.get("校准日期", ""),
                    "生效时间": c.get("生效时间") or c.get("校准日期", ""),
                    "失效时间": c.get("失效时间") or "",
                    "valid_from": vf.strftime("%Y-%m-%d %H:%M") if vf else "",
                    "valid_to": vt.strftime("%Y-%m-%d %H:%M") if vt else "",
                    "window_text": self._window_text(c),
                    "passed": c.get("status") in VALID_CAL_STATUS,
                })
            applicable = None
            if moment is not None:
                cal, _ = self.find_applicable_calibration(eid, moment)
                applicable = None if cal is None else cal.get("校准凭据号")
            result.append({
                "equipment_id": eid,
                "equipment_type": etype,
                "station": eq.get("部署站点", ""),
                "status": eq.get("status", ""),
                "owner": eq.get("负责人", ""),
                "calibrations": cal_views,
                "applicable_credential_at": applicable,
            })
        return result

    @staticmethod
    def _window_text(cal: dict[str, Any]) -> str:
        start = cal.get("生效时间") or cal.get("校准日期") or "?"
        end = cal.get("失效时间") or "长期有效"
        return f"{start} ~ {end}"

    def list_receipts(self) -> list[dict[str, Any]]:
        return list(store.rows("do_receipt"))

    def list_samples(self) -> list[dict[str, Any]]:
        return list(store.rows("do_sample"))

    def list_checks(self) -> list[dict[str, Any]]:
        return list(store.rows("do_check"))

    def list_cases(self) -> list[dict[str, Any]]:
        return list(store.rows("hypoxia_case"))

    def list_retests(self) -> list[dict[str, Any]]:
        return list(store.rows("do_retest"))

    # ──────────────────────────────────────────────────────────────
    # 校准适用性：只认真实采样时间 + 同一仪器 + 已通过常规校准
    # ──────────────────────────────────────────────────────────────

    def find_applicable_calibration(
        self, instrument_id: str, sample_dt: datetime
    ) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
        """返回（最贴近采样时刻且覆盖该时刻的校准, 全部候选判定明细）。

        规则：
        1. 仪器编号必须完全一致——同站另一台仪器通过校准也不能借用；
        2. 校准状态必须是已校准/已确认（通过）；
        3. 追溯更正记录不作为采纳凭据；
        4. 采样时刻必须落在 [生效时间, 失效时间) 内——8 点样本不能沿用 10 点才生效的校准。
        多个候选时取生效时间最晚（最近一次）的一条。
        """
        debug: list[dict[str, Any]] = []
        candidates: list[dict[str, Any]] = []
        for cal in store.rows("data_calibration"):
            if cal.get("仪器编号") != instrument_id:
                continue
            kind = cal.get("校准类型", "常规校准")
            vf = parse_dt(cal.get("生效时间") or cal.get("校准日期"))
            vt = parse_dt(cal.get("失效时间"))
            status_ok = cal.get("status") in VALID_CAL_STATUS
            kind_ok = kind != CORRECTION_KIND
            after_start = vf is None or sample_dt >= vf
            before_end = vt is None or sample_dt < vt
            time_ok = after_start and before_end
            reasons = []
            if not status_ok:
                reasons.append(f"校准状态为「{cal.get('status')}」，未通过")
            if not kind_ok:
                reasons.append("追溯更正记录仅作审计链，不作为样本采纳凭据")
            if vf is not None and sample_dt < vf:
                reasons.append(
                    f"采样时间 {sample_dt:%Y-%m-%d %H:%M} 早于校准生效时间 "
                    f"{vf:%Y-%m-%d %H:%M}（该校准 {vf:%H:%M} 后才有效）"
                )
            if vt is not None and sample_dt >= vt:
                reasons.append(
                    f"采样时间 {sample_dt:%Y-%m-%d %H:%M} 已晚于校准失效时间 {vt:%Y-%m-%d %H:%M}"
                )
            row = {
                "校准记录id": cal.get("id"),
                "校准凭据号": cal.get("校准凭据号", ""),
                "校准类型": kind,
                "状态": cal.get("status", ""),
                "有效窗": self._window_text(cal),
                "适用": bool(status_ok and kind_ok and time_ok),
                "不适用原因": "；".join(reasons),
            }
            debug.append(row)
            if row["适用"]:
                candidates.append(cal)
        candidates.sort(
            key=lambda c: parse_dt(c.get("生效时间") or c.get("校准日期")) or datetime.min,
            reverse=True,
        )
        return (candidates[0] if candidates else None), debug

    # ──────────────────────────────────────────────────────────────
    # 样本上报与采样校准核验
    # ──────────────────────────────────────────────────────────────

    def register_sample(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        sample_no = str(values.get("样本编号") or "").strip()
        station = str(values.get("监测站点") or "").strip()
        instrument = str(values.get("仪器编号") or "").strip()
        sample_time_raw = str(values.get("采样时间") or "").strip()
        do_raw = str(values.get("溶解氧读数") or "").strip()
        if not station:
            return None, "缺少必填字段：监测站点"
        if not instrument:
            return None, "缺少必填字段：仪器编号（必须是实际采样所用溶氧仪，如 DO-3）"
        sample_dt = parse_dt(sample_time_raw)
        if sample_dt is None:
            return None, "采样时间格式无法识别，请使用 YYYY-MM-DD HH:MM（如 2026-12-03 08:00）"
        if extract_do_value(do_raw) is None:
            return None, "缺少或无法识别溶解氧读数（如 2.90mg/L）"
        with store.edit("do_sample") as records:
            if not sample_no:
                sample_no = f"wq_{_next_id(records) + 16:02d}"
            if any(row.get("样本编号") == sample_no for row in records):
                return None, f"样本编号 {sample_no} 已上报，请勿重复登记；可直接按该编号核验"
            do_value = extract_do_value(do_raw)
            entry = {
                "id": _next_id(records),
                "status": "待核验", "pending": True, "abnormal": do_value < LOW_OXYGEN_THRESHOLD,
                "样本编号": sample_no,
                "监测站点": station,
                "仪器编号": instrument,
                "采样时间": sample_dt.strftime("%Y-%m-%d %H:%M"),
                "采样日期": sample_dt.strftime("%Y-%m-%d"),
                "采样时刻": sample_dt.strftime("%H:%M"),
                "溶解氧读数": do_raw if re.search(r"mg/L", do_raw, re.I) else f"{do_value:.2f}mg/L",
                "溶解氧数值": round(do_value, 2),
                "水温读数": str(values.get("水温读数") or ""),
                "盐度读数": str(values.get("盐度读数") or ""),
                "pH值": str(values.get("pH值") or ""),
                "浊度": str(values.get("浊度") or ""),
                "批次编号": str(values.get("批次编号") or f"B{sample_dt.strftime('%Y%m%d')}"),
                "采样人": str(values.get("采样人") or values.get("分析人") or ""),
                "分析人": str(values.get("分析人") or values.get("采样人") or ""),
                "回执编号": None,
                "核验状态": "待核验",
                "备注说明": str(values.get("备注说明") or ""),
            }
            records.append(entry)
            return entry, ""

    def verify_sample(self, sample_no: str, operator: str = "采样校准核验台") -> dict[str, Any]:
        """对样本执行采样校准核验；通过则签发回执，否则落一条不予采纳记录。"""
        sample_no = str(sample_no or "").strip()
        sample = next((r for r in store.rows("do_sample") if r.get("样本编号") == sample_no), None)
        if sample is None:
            return {"ok": False, "message": f"水质样本 {sample_no} 不存在，请先上报样本",
                    "receipt": None, "verification": None}
        # 已签发回执的样本重复核验：直接返回已落库回执，保证同一编号凭据唯一。
        existing_rc = next(
            (r for r in store.rows("do_receipt") if r.get("样本编号") == sample_no), None
        )
        if existing_rc is not None:
            return {"ok": True, "message": f"样本 {sample_no} 已有落库回执 {existing_rc['回执编号']}，原样返回",
                    "receipt": existing_rc, "verification": self._verification_view(sample, existing_rc)}

        sample_dt = parse_dt(sample.get("采样时间"))
        cal, debug = self.find_applicable_calibration(sample["仪器编号"], sample_dt)  # type: ignore[arg-type]
        do_value = extract_do_value(sample.get("溶解氧读数"))

        if cal is None:
            reason = self._reject_reason(sample, debug)
            check = {
                "id": _next_id(store.rows("do_check")),
                "样本编号": sample_no, "仪器编号": sample["仪器编号"],
                "采样时间": sample.get("采样时间"),
                "核验结果": "不予采纳", "回执编号": None, "校准凭据号": None,
                "适用校准窗": "", "原因": reason,
                "候选校准判定": debug, "核验人": operator, "核验时间": now_text(),
            }
            with store.edit("do_check") as records:
                check["id"] = _next_id(records)
                records.append(check)
            with store.edit("do_sample") as records:
                for row in records:
                    if row.get("样本编号") == sample_no:
                        row["status"] = "核验不通过"
                        row["核验状态"] = "不予采纳"
                        row["pending"] = False
                        break
            return {
                "ok": False,
                "message": f"样本 {sample_no} 未取得溶氧采纳回执：{reason}",
                "receipt": None,
                "verification": {
                    "样本编号": sample_no, "核验结果": "不予采纳", "原因": reason,
                    "采样时间": sample.get("采样时间"), "仪器编号": sample["仪器编号"],
                    "候选校准": debug,
                },
            }

        receipt_no = f"RCP-{doc_suffix(sample_no)}"
        snapshot = copy.deepcopy(cal)
        receipt = {
            "id": _next_id(store.rows("do_receipt")),
            "状态": "已签发", "pending": False, "abnormal": bool(do_value is not None and do_value < LOW_OXYGEN_THRESHOLD),
            "不可变": True,
            "回执编号": receipt_no,
            "样本编号": sample_no,
            "监测站点": sample.get("监测站点", ""),
            "仪器编号": sample["仪器编号"],
            "采样时间": sample.get("采样时间"),
            "溶解氧读数": sample.get("溶解氧读数", ""),
            "溶解氧数值": do_value,
            "低氧阈值": f"{LOW_OXYGEN_THRESHOLD:.1f}mg/L",
            "判定提示": (
                f"实际采用溶氧 {do_value:.2f}mg/L 低于 {LOW_OXYGEN_THRESHOLD:.1f}mg/L 阈值，具备低氧判定依据"
                if do_value is not None and do_value < LOW_OXYGEN_THRESHOLD
                else f"实际采用溶氧 {do_value:.2f}mg/L 不低于 {LOW_OXYGEN_THRESHOLD:.1f}mg/L 低氧阈值"
                if do_value is not None else ""
            ),
            "校准记录id": cal.get("id"),
            "校准凭据号": cal.get("校准凭据号", ""),
            "校准快照": snapshot,
            "核验结论": (
                f"仪器编号一致，实际采样时间 {sample.get('采样时间')} 处于 "
                f"{cal.get('校准凭据号')} 有效窗内，校准适用，溶氧读数 {sample.get('溶解氧读数')} 采纳"
            ),
            "核验人": operator, "签发人": operator, "签发时间": now_text(),
            "备注说明": "回执落库即冻结所采用的校准记录快照；后续追溯更正不覆盖本回执",
        }
        check = {
            "id": 0,
            "样本编号": sample_no, "仪器编号": sample["仪器编号"],
            "采样时间": sample.get("采样时间"),
            "核验结果": "采纳", "回执编号": receipt_no,
            "校准记录id": cal.get("id"), "校准凭据号": cal.get("校准凭据号", ""),
            "适用校准窗": self._window_text(cal),
            "原因": "仪器编号一致且实际采样时间在校准有效窗内",
            "核验人": operator, "核验时间": receipt["签发时间"],
        }
        # 回执与核验记录分别落库（顺序事务；同一请求内无嵌套写事务）。
        with store.edit("do_receipt") as records:
            receipt["id"] = _next_id(records)
            records.append(receipt)
        with store.edit("do_check") as records:
            check["id"] = _next_id(records)
            records.append(check)
        with store.edit("do_sample") as records:
            for row in records:
                if row.get("样本编号") == sample_no:
                    row["status"] = "已采纳"
                    row["核验状态"] = "采纳"
                    row["回执编号"] = receipt_no
                    row["pending"] = False
                    break
        return {"ok": True, "message": f"采样校准核验通过，已签发溶氧采纳回执 {receipt_no}",
                "receipt": receipt, "verification": self._verification_view(sample, receipt)}

    @staticmethod
    def _verification_view(sample: dict[str, Any], receipt: dict[str, Any]) -> dict[str, Any]:
        return {
            "样本编号": sample.get("样本编号"),
            "核验结果": "采纳",
            "回执编号": receipt.get("回执编号"),
            "校准凭据号": receipt.get("校准凭据号"),
            "采样时间": sample.get("采样时间"),
            "仪器编号": sample.get("仪器编号"),
            "采用溶氧读数": receipt.get("溶解氧读数"),
        }

    @staticmethod
    def _reject_reason(sample: dict[str, Any], debug: list[dict[str, Any]]) -> str:
        instrument = sample.get("仪器编号", "")
        sample_time = sample.get("采样时间", "")
        if not debug:
            return f"仪器 {instrument} 没有任何校准记录，{sample_time} 采样无法通过采样校准核验，不予签发回执"
        time_mismatch = [d for d in debug if "早于校准生效时间" in d.get("不适用原因", "")]
        expired = [d for d in debug if "晚于校准失效时间" in d.get("不适用原因", "")]
        if time_mismatch and not expired:
            d = time_mismatch[0]
            return (
                f"{instrument} 在 {sample_time} 的样本找不到覆盖采样时刻的有效校准："
                f"仅有校准 {d['校准凭据号']}（{d['有效窗']}）在采样之后才生效，"
                f"8 点样本不能沿用 10 点后才有效的校准；同站其他仪器的校准也不能跨仪器借用"
            )
        if expired and not time_mismatch:
            d = expired[0]
            return (
                f"{instrument} 的校准 {d['校准凭据号']}（{d['有效窗']}）在采样前已失效，"
                f"且无覆盖 {sample_time} 的有效校准，不予签发回执"
            )
        summaries = "；".join(
            f"{d['校准凭据号'] or d['校准记录id']}（{d['有效窗']}）：{d['不适用原因']}"
            for d in debug if d.get("不适用原因")
        )
        return f"{instrument} 在 {sample_time} 无适用校准，不予签发回执。{summaries}"

    # ──────────────────────────────────────────────────────────────
    # 回执查询（接班人按同一编号查已落库回执）
    # ──────────────────────────────────────────────────────────────

    def find_receipt(self, code: str) -> dict[str, Any] | None:
        code = str(code or "").strip()
        if not code:
            return None
        folded = code.casefold()
        return next(
            (r for r in store.rows("do_receipt")
             if str(r.get("回执编号", "")).casefold() == folded
             or str(r.get("样本编号", "")).casefold() == folded),
            None,
        )

    def get_receipt(self, code: str) -> dict[str, Any] | None:
        return self.find_receipt(code)

    # ──────────────────────────────────────────────────────────────
    # 低氧判定：发出 / 接手 / 办结（原子仲裁）
    # ──────────────────────────────────────────────────────────────

    def issue_case(self, payload: dict[str, Any]) -> dict[str, Any]:
        code = str(payload.get("receipt_no") or payload.get("样本编号") or payload.get("sample_no") or "").strip()
        receipt = self.find_receipt(code)
        if receipt is None:
            return {"ok": False, "message": f"找不到编号 {code} 对应的已落库采纳回执，不能发出低氧判定",
                    "case": None}
        sample_no = receipt["样本编号"]
        existing = next((c for c in store.rows("hypoxia_case") if c.get("样本编号") == sample_no), None)
        if existing is not None:
            return {"ok": True, "message": f"样本 {sample_no} 的低氧判定 {existing['判定单号']} 已存在，按原回执办理，不重复发出",
                    "case": existing, "already_issued": True}
        operator = str(payload.get("operator") or "原班分析员").strip()
        entry = normalize_entry(payload.get("entry") or ENTRY_ORIGINAL)
        do_value = receipt.get("溶解氧数值")
        conclusion = str(payload.get("conclusion") or ("低氧" if (do_value or 99) < LOW_OXYGEN_THRESHOLD else "正常"))
        case_no = f"HD-{doc_suffix(sample_no)}"
        ts = now_text()
        case = {
            "id": 0, "状态": "已发出", "pending": True, "abnormal": conclusion == "低氧",
            "判定单号": case_no, "样本编号": sample_no, "回执编号": receipt["回执编号"],
            "监测站点": receipt.get("监测站点", ""), "仪器编号": receipt.get("仪器编号", ""),
            "事项": f"{sample_no} 溶解氧{'低氧' if conclusion == '低氧' else '水质'}判定",
            "判定结论": conclusion, "低氧阈值": receipt.get("低氧阈值", f"{LOW_OXYGEN_THRESHOLD:.1f}mg/L"),
            "采用溶氧读数": receipt.get("溶解氧读数", ""),
            "原校准凭据号": receipt.get("校准凭据号", ""),
            "发出人": operator, "发出入口": entry, "发出时间": ts,
            "当前办理人": operator, "当前入口": entry, "接手时间": None,
            "办结人": None, "办结入口": None, "办结时间": None, "办结备注": None,
            "追溯更正通知": None, "复测单号": None,
            "事件日志": [
                {"时间": receipt.get("签发时间", ts), "动作": "回执签发",
                 "操作人": receipt.get("签发人", "采样校准核验台"), "入口": "核验台",
                 "说明": f"回执 {receipt['回执编号']} 绑定原校准 {receipt.get('校准凭据号')} 与采用读数 {receipt.get('溶解氧读数')}"},
                {"时间": ts, "动作": "发出低氧判定", "操作人": operator, "入口": entry,
                 "说明": f"凭 {receipt['回执编号']} 发出{conclusion}判定 {case_no}，等待确认办结"},
            ],
            "备注说明": "判定已发出尚未办结；原班/接班入口提交办结时按落库状态原子仲裁，仅一方完成本轮",
        }
        with store.edit("hypoxia_case") as records:
            case["id"] = _next_id(records)
            records.append(case)
        with store.edit("do_sample") as records:
            for row in records:
                if row.get("样本编号") == sample_no:
                    row["status"] = "判定待办结"
                    row["pending"] = True
                    break
        return {"ok": True, "message": f"低氧判定 {case_no} 已凭回执 {receipt['回执编号']} 发出（状态：已发出）",
                "case": case}

    def claim_case(self, case_no: str, operator: str, entry: str) -> dict[str, Any]:
        entry = normalize_entry(entry)
        operator = operator or ("李渡（接班值班分析员）" if entry == ENTRY_SUCCESSOR else "陆澄（原班分析员）")
        with store.edit("hypoxia_case") as records:
            case = next((c for c in records if str(c.get("判定单号", "")).casefold() == str(case_no).strip().casefold()), None)
            if case is None:
                return {"ok": False, "message": f"低氧判定单 {case_no} 不存在", "case": None}
            if case.get("状态") == "已办结":
                return {"ok": False, "conflict": True,
                        "message": f"{case_no} 已由 {case.get('办结人')}（{case.get('办结入口')}）于 {case.get('办结时间')} 办结，无需接手",
                        "case": case}
            case["当前办理人"] = operator
            case["当前入口"] = entry
            case["接手时间"] = now_text()
            case.setdefault("事件日志", []).append(
                {"时间": now_text(), "动作": "接手办理", "操作人": operator, "入口": entry,
                 "说明": f"{entry}按同一回执编号 {case.get('回执编号')} 查询落库回执后接手 {case_no} 继续办理"}
            )
            return {"ok": True, "message": f"{operator} 已从{entry}接手 {case_no}", "case": case}

    def complete_case(self, case_no: str, operator: str, entry: str, remark: str | None = None) -> dict[str, Any]:
        """完成本轮判定。事务内检查状态并置位：并发/双入口提交时只有第一个生效。"""
        entry = normalize_entry(entry)
        operator = operator or ("陆澄（原班分析员）" if entry == ENTRY_ORIGINAL else "李渡（接班值班分析员）")
        with store.edit("hypoxia_case") as records:
            case = next((c for c in records if str(c.get("判定单号", "")).casefold() == str(case_no).strip().casefold()), None)
            if case is None:
                return {"ok": False, "message": f"低氧判定单 {case_no} 不存在", "case": None}
            if case.get("状态") == "已办结":
                winner = {
                    "person": case.get("办结人"), "entry": case.get("办结入口"),
                    "at": case.get("办结时间"), "remark": case.get("办结备注"),
                }
                return {
                    "ok": False, "conflict": True, "case": case, "winner": winner,
                    "message": (
                        f"本轮低氧判定已由 {case.get('办结人')}（{case.get('办结入口')}）"
                        f"于 {case.get('办结时间')} 完成办结；同一份水样作为待确认依据只有一方能完成本轮，"
                        f"本次从{entry}提交未重复生效。可按编号查看已由谁办完。"
                    ),
                }
            ts = now_text()
            case["状态"] = "已办结"
            case["pending"] = False
            case["abnormal"] = case.get("判定结论") == "低氧"
            case["办结人"] = operator
            case["办结入口"] = entry
            case["办结时间"] = ts
            case["办结备注"] = remark or f"按原回执 {case.get('回执编号')} 与原校准凭据 {case.get('原校准凭据号')} 确认{case.get('判定结论')}结论"
            case["当前办理人"] = operator
            case["当前入口"] = entry
            case.setdefault("事件日志", []).append(
                {"时间": ts, "动作": "完成本轮判定", "操作人": operator, "入口": entry,
                 "说明": case["办结备注"]}
            )
            result_case = copy.deepcopy(case)
        # 同步样本状态（独立事务，失败不影响判定仲裁结果）。
        try:
            with store.edit("do_sample") as records:
                for row in records:
                    if row.get("样本编号") == result_case.get("样本编号"):
                        row["status"] = "低氧判定已办结"
                        row["pending"] = False
                        break
        except Exception:  # noqa: BLE001 - 样本回写是派生状态，不影响主流程
            pass
        return {"ok": True, "conflict": False, "case": result_case,
                "winner": {"person": operator, "entry": entry, "at": ts},
                "message": f"{operator}（{entry}）已完成 {case_no} 本轮{case.get('判定结论')}判定，结论仍锚定原回执与原校准凭据"}

    # ──────────────────────────────────────────────────────────────
    # DO-3 追溯更正送达
    # ──────────────────────────────────────────────────────────────

    def deliver_correction(self, payload: dict[str, Any]) -> dict[str, Any]:
        instrument = str(payload.get("仪器编号") or "DO-3").strip()
        credential = str(payload.get("更正凭据号") or payload.get("校准凭据号") or "").strip()
        existing = next(
            (c for c in store.rows("data_calibration")
             if c.get("校准类型") == CORRECTION_KIND and c.get("校准凭据号") == credential and credential),
            None,
        )
        if existing is not None:
            correction = existing
            created = False
        else:
            original = None
            origin_id = payload.get("更正自校准id")
            origin_cred = str(payload.get("更正自凭据号") or "").strip()
            cals = store.rows("data_calibration")
            if origin_id is not None:
                original = next((c for c in cals if c.get("id") == int(origin_id)), None)
            if original is None and origin_cred:
                original = next((c for c in cals if c.get("校准凭据号") == origin_cred), None)
            arrived_dt = datetime.now()
            arrived = arrived_dt.strftime("%Y-%m-%d %H:%M")
            correction = {
                "id": 0, "status": payload.get("status") or "已确认",
                "pending": False, "abnormal": False,
                "仪器编号": instrument,
                "校准项目": str(payload.get("校准项目") or "溶解氧校准追溯更正"),
                "标准值": str(payload.get("标准值") or (original or {}).get("标准值", "8.00mg/L")),
                "实测值": str(payload.get("实测值") or ""),
                "偏差分析": str(payload.get("偏差分析") or ""),
                "校准人": str(payload.get("校准人") or "秦精度"),
                "校准日期": arrived[:10],
                "校准凭据号": credential or f"CAL-{instrument}-CORR-{arrived_dt.strftime('%Y%m%d%H%M')}",
                "校准类型": CORRECTION_KIND,
                "更正自校准id": (original or {}).get("id", payload.get("更正自校准id")),
                "更正自凭据号": origin_cred or (original or {}).get("校准凭据号", ""),
                "生效时间": str(payload.get("生效时间") or arrived),
                "失效时间": str(payload.get("失效时间") or ""),
                "更正说明": str(payload.get("更正说明") or ""),
                "备注说明": str(payload.get("备注说明") or "追溯更正只进入更正后校准链，不覆盖已签发回执冻结的原凭据"),
            }
            with store.edit("data_calibration") as records:
                correction["id"] = _next_id(records)
                records.append(correction)
            created = True
        # 把更正通知挂到该仪器所有仍在办理的判定单上，并追加事件；不动回执/原校准快照。
        notice = {
            "更正凭据号": correction.get("校准凭据号"),
            "送达时间": correction.get("生效时间") or now_text(),
            "状态": "已送达",
            "处理原则": "更正只进入更正后校准链，不替换回执冻结的原校准凭据；在办判定与复测仍按原回执办理",
        }
        touched = []
        with store.edit("hypoxia_case") as records:
            for case in records:
                if case.get("仪器编号") != instrument:
                    continue
                case["追溯更正通知"] = notice
                case.setdefault("事件日志", []).append(
                    {"时间": notice["送达时间"], "动作": "追溯更正送达",
                     "操作人": correction.get("校准人", "校准台"), "入口": "校准台",
                     "说明": f"{instrument} 追溯更正 {notice['更正凭据号']} 到达；原回执 {case.get('回执编号')} 凭据不变"}
                )
                touched.append(case.get("判定单号"))
        return {
            "ok": True, "created": created,
            "message": f"{instrument} 追溯更正 {correction.get('校准凭据号')} 已送达"
                       + (f"，已通知在办判定 {('、'.join(touched))}" if touched else "（无在办判定单）"),
            "correction": correction, "notified_cases": touched,
        }

    # ──────────────────────────────────────────────────────────────
    # 复测申请（同批样本，锚定原回执）
    # ──────────────────────────────────────────────────────────────

    def apply_retest(self, payload: dict[str, Any]) -> dict[str, Any]:
        code = str(payload.get("receipt_no") or payload.get("样本编号") or payload.get("sample_no") or "").strip()
        receipt = self.find_receipt(code)
        if receipt is None:
            return {"ok": False, "message": f"找不到编号 {code} 对应的采纳回执，复测必须按已落库的原溶氧采纳回执办理",
                    "retest": None}
        sample_no = receipt["样本编号"]
        existing = next((r for r in store.rows("do_retest") if r.get("样本编号") == sample_no
                         and r.get("状态") in ("已申请", "已受理", "复测中")), None)
        if existing is not None:
            return {"ok": True, "already_exists": True,
                    "message": f"样本 {sample_no} 已有在办复测 {existing['复测单号']}，仍按原回执 {receipt['回执编号']} 办理",
                    "retest": existing}
        applicant = str(payload.get("applicant") or payload.get("operator") or "接班值班分析员").strip()
        entry = normalize_entry(payload.get("entry") or ENTRY_SUCCESSOR)
        ts = now_text()
        retest_no = f"RT-{doc_suffix(sample_no)}"
        retest = {
            "id": 0, "状态": "已申请", "pending": True, "abnormal": False,
            "复测单号": retest_no, "样本编号": sample_no,
            "批次编号": str(payload.get("batch_no") or payload.get("批次编号") or ""),
            "回执编号": receipt["回执编号"],
            "原校准记录id": receipt.get("校准记录id"),
            "原校准凭据号": receipt.get("校准凭据号"),
            "监测站点": receipt.get("监测站点", ""), "仪器编号": receipt.get("仪器编号", ""),
            "复测原因": str(payload.get("reason") or payload.get("复测原因")
                            or f"按原回执 {receipt['回执编号']} 对同批样本申请复测，原校准凭据 {receipt.get('校准凭据号')}"),
            "申请人": applicant, "申请入口": entry, "申请时间": ts,
            "责任方": str(payload.get("responsible_party") or f"接班值班组（{applicant}）"),
            "复测负责人": str(payload.get("owner") or payload.get("复测负责人") or "何复测（水质复测组）"),
            "受理人": None, "受理时间": None, "复测读数": None, "完成时间": None,
            "事件日志": [
                {"时间": ts, "动作": "申请复测", "操作人": applicant, "入口": entry,
                 "说明": f"同批样本按原回执 {receipt['回执编号']} 申请复测，原校准凭据 {receipt.get('校准凭据号')}"}
            ],
            "备注说明": "复测与低氧判定共用原采纳回执；不得改用追溯更正后的校准凭据",
        }
        with store.edit("do_retest") as records:
            retest["id"] = _next_id(records)
            records.append(retest)
        with store.edit("hypoxia_case") as records:
            for case in records:
                if case.get("样本编号") == sample_no:
                    case["复测单号"] = retest_no
                    case.setdefault("事件日志", []).append(
                        {"时间": ts, "动作": "复测申请登记", "操作人": applicant, "入口": entry,
                         "说明": f"同批样本申请复测 {retest_no}，按原回执 {receipt['回执编号']} 办理"}
                    )
                    break
        return {"ok": True, "message": f"复测申请 {retest_no} 已登记，责任方 {retest['责任方']}，凭据 {retest['原校准凭据号']}",
                "retest": retest}

    def transition_retest(self, retest_no: str, action: str, operator: str, reading: str | None = None) -> dict[str, Any]:
        with store.edit("do_retest") as records:
            rt = next((r for r in records if str(r.get("复测单号", "")).casefold() == str(retest_no).strip().casefold()), None)
            if rt is None:
                return {"ok": False, "message": f"复测单 {retest_no} 不存在", "retest": None}
            flow = {"受理复测": ("已受理", "受理人"), "开始复测": ("复测中", "受理人"),
                    "完成复测": ("已完成", "完成时间")}
            if action not in flow:
                return {"ok": False, "message": f"复测动作「{action}」不可用", "retest": rt}
            target, field = flow[action]
            ts = now_text()
            if action == "完成复测":
                rt["状态"] = "已完成"
                rt["pending"] = False
                rt["完成时间"] = ts
                if reading:
                    rt["复测读数"] = reading
            else:
                rt["状态"] = target
                rt["pending"] = True
                rt[field] = operator or rt.get("复测负责人")
                if action == "受理复测":
                    rt["受理时间"] = ts
            rt.setdefault("事件日志", []).append(
                {"时间": ts, "动作": action, "操作人": operator or rt.get("复测负责人", ""),
                 "入口": "复测组", "说明": reading or f"复测单状态 → {target}"}
            )
            return {"ok": True, "message": f"复测单 {retest_no} 已{action}（状态：{target}）", "retest": rt}

    # ──────────────────────────────────────────────────────────────
    # 办理详情聚合：回执 / 实际读数 / 校准记录三账核对
    # ──────────────────────────────────────────────────────────────

    def detail(self, code: str) -> dict[str, Any]:
        """按回执编号 / 样本编号 / 判定单号 / 复测单号装配办理详情，任何缺失都不抛错。"""
        code = str(code or "").strip()
        folded = code.casefold()

        def by_code(rows: list[dict[str, Any]], field: str) -> dict[str, Any] | None:
            return next((r for r in rows if str(r.get(field, "")).casefold() == folded), None)

        receipt = self.find_receipt(code)
        case = by_code(store.rows("hypoxia_case"), "判定单号")
        retest = by_code(store.rows("do_retest"), "复测单号")
        sample = by_code(store.rows("do_sample"), "样本编号")

        if receipt is None and case is not None:
            receipt = self.find_receipt(case.get("回执编号", ""))
        if sample is None and receipt is not None:
            sample = next((s for s in store.rows("do_sample") if s.get("样本编号") == receipt.get("样本编号")), None)
        sample_no = (receipt or {}).get("样本编号") or (case or {}).get("样本编号") or (retest or {}).get("样本编号") or code

        if case is None:
            case = next((c for c in store.rows("hypoxia_case") if c.get("样本编号") == sample_no), None)
        if retest is None:
            retest = next((r for r in store.rows("do_retest") if r.get("样本编号") == sample_no), None)
        checks = [c for c in store.rows("do_check") if c.get("样本编号") == sample_no]

        cal = None
        if receipt and receipt.get("校准记录id") is not None:
            cal = store.find("data_calibration", int(receipt["校准记录id"]))
        instrument = (receipt or {}).get("仪器编号") or (sample or {}).get("仪器编号")
        corrections = [c for c in store.rows("data_calibration")
                       if c.get("仪器编号") == instrument and c.get("校准类型") == CORRECTION_KIND]

        reconciliation = self._reconcile(sample, receipt, cal, case, corrections)
        return {
            "found": bool(receipt or case or retest or sample),
            "code": code,
            "sample_no": sample_no,
            "sample": sample,
            "receipt": receipt,
            "calibration": cal,
            "corrections": corrections,
            "case": case,
            "retest": retest,
            "checks": checks,
            "reconciliation": reconciliation,
            "generated_at": now_text(),
        }

    @staticmethod
    def _reconcile(
        sample: dict[str, Any] | None,
        receipt: dict[str, Any] | None,
        cal: dict[str, Any] | None,
        case: dict[str, Any] | None,
        corrections: list[dict[str, Any]],
    ) -> dict[str, Any]:
        checks: list[dict[str, Any]] = []

        def add(name: str, ok: bool, detail: str) -> None:
            checks.append({"项": name, "通过": bool(ok), "说明": detail})

        if receipt is None:
            return {"consistent": False, "checks": [{"项": "回执存在", "通过": False, "说明": "未找到落库回执"}],
                    "checks_detail": checks}

        sample_do = extract_do_value(sample.get("溶解氧读数")) if sample else None
        receipt_do = extract_do_value(receipt.get("溶解氧读数"))
        add("回执-样本读数一致", sample_do is not None and receipt_do is not None and abs(sample_do - receipt_do) < 1e-9,
            f"样本读数={sample.get('溶解氧读数') if sample else '—'}；回执实际采用={receipt.get('溶解氧读数')}")

        snap = receipt.get("校准快照") or {}
        add("回执凭据号与校准记录一致",
            bool(cal) and receipt.get("校准凭据号") == cal.get("校准凭据号") == snap.get("校准凭据号"),
            f"回执凭据={receipt.get('校准凭据号')}；校准记录={cal.get('校准凭据号') if cal else '缺失'}；快照={snap.get('校准凭据号')}")

        add("仪器三方一致",
            bool(sample) and receipt.get("仪器编号") == sample.get("仪器编号") == (cal or {}).get("仪器编号"),
            f"样本={sample.get('仪器编号') if sample else '—'}；回执={receipt.get('仪器编号')}；校准={ (cal or {}).get('仪器编号') }")

        sample_dt = parse_dt(sample.get("采样时间")) if sample else parse_dt(receipt.get("采样时间"))
        vf = parse_dt((cal or {}).get("生效时间") or (cal or {}).get("校准日期"))
        vt = parse_dt((cal or {}).get("失效时间"))
        time_ok = bool(sample_dt and vf and sample_dt >= vf and (vt is None or sample_dt < vt))
        sample_text = sample_dt.strftime("%Y-%m-%d %H:%M") if sample_dt else "—"
        window_text = f"{(cal or {}).get('生效时间') or (cal or {}).get('校准日期') or '—'} ~ {(cal or {}).get('失效时间') or '长期'}"
        add("采样时刻落在原校准有效窗", time_ok,
            f"采样={sample_text}；窗={window_text}")

        corr_ids = {c.get("id") for c in corrections}
        corr_creds = {c.get("校准凭据号") for c in corrections}
        not_corrected = receipt.get("校准记录id") not in corr_ids and receipt.get("校准凭据号") not in corr_creds
        add("原结论未配到更正后校准", not_corrected,
            f"回执绑定原凭据 {receipt.get('校准凭据号')}（校准id={receipt.get('校准记录id')}）；"
            f"追溯更正={sorted(c for c in corr_creds if c)}")

        if case is not None:
            add("判定单与回执凭据/读数一致",
                case.get("回执编号") == receipt.get("回执编号")
                and case.get("原校准凭据号") == receipt.get("校准凭据号")
                and extract_do_value(case.get("采用溶氧读数")) == receipt_do,
                f"判定采用={case.get('采用溶氧读数')} / {case.get('原校准凭据号')}；回执采用={receipt.get('溶解氧读数')} / {receipt.get('校准凭据号')}")
        if case is not None and case.get("状态") == "已办结":
            add("办结信息完整", bool(case.get("办结人") and case.get("办结入口") and case.get("办结时间")),
                f"办结人={case.get('办结人')}；入口={case.get('办结入口')}；时间={case.get('办结时间')}")

        consistent = all(item["通过"] for item in checks)
        return {
            "consistent": consistent,
            "receipt_no": receipt.get("回执编号"),
            "sample_no": receipt.get("样本编号"),
            "used_do_reading": receipt.get("溶解氧读数"),
            "original_calibration_id": receipt.get("校准记录id"),
            "original_calibration_credential": receipt.get("校准凭据号"),
            "correction_credentials": sorted(c for c in corr_creds if c),
            "case_status": (case or {}).get("状态"),
            "case_completed_by": (case or {}).get("办结人"),
            "checks": checks,
        }

    # ──────────────────────────────────────────────────────────────
    # 场景复位（验收脚本/重复演示用：把五个工作流集合恢复为种子 canonical 状态）
    # ──────────────────────────────────────────────────────────────

    def reset_scenario(self) -> dict[str, Any]:
        for key in DO_COLLECTIONS:
            with store.edit(key) as records:
                records.clear()
                records.extend(copy.deepcopy(SEED_ROWS[key]))
        return self.board()


do_verify_service = DoVerifyService()
