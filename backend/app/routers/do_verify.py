"""采样校准核验接口：样本上报、校准适用性核验、溶氧采纳回执、
低氧判定双入口办结仲裁、DO-3 追溯更正送达与同批样本复测。

所有业务判定都在 app.services.do_verify 中完成，路由层只做参数收发。
接口返回沿用系统约定：业务失败也返回 HTTP 200 + ``ok:false``，
冲突办结额外带 ``conflict:true`` 与胜出方信息。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, HTTPException, Query

from app.services.do_verify import do_verify_service

router = APIRouter(prefix="/api/do-verify", tags=["采样校准核验"])


@router.get("/board", summary="核验工作台看板：样本/回执/判定/复测/更正计数与明细")
def board() -> dict[str, Any]:
    return do_verify_service.board()


@router.get("/instruments", summary="溶氧仪器清单及其校准时间窗（可按采样时刻查适用凭据）")
def instruments(
    at: str | None = Query(default=None, description="采样时刻，如 2026-12-03 08:00"),
    station: str | None = Query(default=None, description="站点名称过滤"),
) -> dict[str, Any]:
    return {"items": do_verify_service.instruments(at=at, station=station)}


@router.get("/samples", summary="DO 样本列表")
def list_samples() -> dict[str, Any]:
    return {"items": do_verify_service.list_samples()}


@router.post("/samples", summary="上报一个水质 DO 样本（含实际采样时间与所用仪器）")
def register_sample(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    entry, message = do_verify_service.register_sample(body)
    if entry is None:
        return {"ok": False, "message": message, "entry": None}
    return {"ok": True, "message": f"样本 {entry['样本编号']} 已上报，状态：待核验", "entry": entry}


@router.post("/samples/verify", summary="对样本执行采样校准核验，通过则签发溶氧采纳回执")
def verify_sample(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    sample_no = str(body.get("sample_no") or body.get("样本编号") or "").strip()
    operator = str(body.get("operator") or body.get("核验人") or "采样校准核验台")
    if not sample_no:
        return {"ok": False, "message": "缺少 sample_no / 样本编号", "receipt": None}
    return do_verify_service.verify_sample(sample_no, operator=operator)


@router.get("/receipts", summary="已落库的溶氧采纳回执清单")
def list_receipts() -> dict[str, Any]:
    return {"items": do_verify_service.list_receipts()}


@router.get("/receipts/{code}", summary="按回执编号或样本编号查询已落库回执（接班人同编号查询）")
def get_receipt(code: str) -> dict[str, Any]:
    receipt = do_verify_service.get_receipt(code)
    if receipt is None:
        raise HTTPException(status_code=404, detail=f"未找到编号 {code} 对应的溶氧采纳回执")
    return {"ok": True, "receipt": receipt}


@router.get("/detail/{code}", summary="办理详情聚合：回执+实际采用读数+原校准记录+更正+判定+复测三账核对")
def detail(code: str) -> dict[str, Any]:
    # 详情页重开必须可用：聚合层对缺失关联做防御，不抛 500。
    return do_verify_service.detail(code)


@router.get("/checks", summary="采样校准核验记录（含不予采纳记录与候选校准判定）")
def list_checks() -> dict[str, Any]:
    return {"items": do_verify_service.list_checks()}


@router.get("/cases", summary="低氧判定办理单列表")
def list_cases() -> dict[str, Any]:
    return {"items": do_verify_service.list_cases()}


@router.post("/cases", summary="凭采纳回执发出低氧判定（已发出/待办结）")
def issue_case(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    return do_verify_service.issue_case(body)


@router.post("/cases/{case_no}/claim", summary="原班/接班入口接手在办判定")
def claim_case(case_no: str, body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    return do_verify_service.claim_case(
        case_no,
        operator=str(body.get("operator") or body.get("操作人") or ""),
        entry=str(body.get("entry") or body.get("入口") or ""),
    )


@router.post("/cases/{case_no}/complete", summary="从原班或接班入口提交完成本轮判定（原子仲裁，仅一方生效）")
def complete_case(case_no: str, body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    return do_verify_service.complete_case(
        case_no,
        operator=str(body.get("operator") or body.get("操作人") or ""),
        entry=str(body.get("entry") or body.get("入口") or ""),
        remark=body.get("remark") or body.get("备注"),
    )


@router.get("/retests", summary="复测申请列表")
def list_retests() -> dict[str, Any]:
    return {"items": do_verify_service.list_retests()}


@router.post("/retests", summary="持同批样本按原采纳回执申请复测")
def apply_retest(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    return do_verify_service.apply_retest(body)


@router.post("/retests/{retest_no}/actions", summary="复测单流转：受理复测 / 开始复测 / 完成复测")
def retest_action(retest_no: str, body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    return do_verify_service.transition_retest(
        retest_no,
        action=str(body.get("action") or "").strip(),
        operator=str(body.get("operator") or body.get("操作人") or ""),
        reading=body.get("reading") or body.get("复测读数"),
    )


@router.post("/corrections", summary="送达仪器校准追溯更正（新增更正记录，不改写已冻结回执）")
def deliver_correction(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    return do_verify_service.deliver_correction(body)


@router.post("/dev/reset", summary="将采样校准核验场景复位为种子初始状态（验收/演示重复执行用）")
def reset_scenario() -> dict[str, Any]:
    return {"ok": True, "message": "采样校准核验场景已复位", "board": do_verify_service.reset_scenario()}
