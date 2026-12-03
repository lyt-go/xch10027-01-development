#!/usr/bin/env python3
"""采样校准核验场景验收脚本（纯标准库，对运行中的后端发 HTTP 请求）。

用法：
    # 先启动后端：cd backend && ./run.sh   （默认 127.0.0.1:8000）
    python3 scripts/verify_do_scenario.py
    BASE_URL=http://127.0.0.1:8012 python3 scripts/verify_do_scenario.py

覆盖任务要求的全部核对点：
  A. 给 DO-3 与同站 DO-2 各报一个 2026-12-03 08:00 样本：
     - DO-3 只有 10:00 才生效的校准（原校准已过期）→ 拿不到回执；
     - DO-2 校准覆盖 8 点 → 拿到回执，且不能借用 DO-3 的校准（反之亦然）；
     - 反向佐证：DO-3 11:00 样本可使用 10:00 校准拿到回执（适用性看实际采样时间）。
  B. wq_17 凭原回执 RCP-WQ17 发出的低氧判定 HD-WQ17 尚未办结；
     按回执编号 / 样本编号都能查到已落库回执；详情三账一致且未配到更正校准。
  C. DO-3 追溯更正送达（幂等），更正记录独立存在，回执/判定仍锚定 CAL-DO3-20261128。
  D. 分别从原班、接班入口提交办结：原子仲裁，仅一方完成本轮，另一方看到已由谁办完；
     两种提交顺序各跑一轮，再加一轮真并发。
  E. 复测 RT-WQ17 由接班责任方办理，凭据始终是原校准 CAL-DO3-20261128；
     复测流转（受理→完成）可用。
"""
from __future__ import annotations

import json
import os
import sys
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:8000").rstrip("/")

PASS = 0
FAIL = 0
FAILURES: list[str] = []
PRINT_LOCK = threading.Lock()


def check(name: str, condition: bool, detail: str = "") -> bool:
    global PASS, FAIL
    with PRINT_LOCK:
        if condition:
            PASS += 1
            print(f"  ✅ {name}" + (f" — {detail}" if detail else ""))
        else:
            FAIL += 1
            FAILURES.append(f"{name} :: {detail}")
            print(f"  ❌ {name}" + (f" — {detail}" if detail else ""))
    return condition


def call(method: str, path: str, body: dict | None = None, *, expect_http_error: bool = False):
    url = f"{BASE_URL}{path}"
    data = None
    headers = {"Content-Type": "application/json"}
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            payload = {"raw": raw}
        if expect_http_error:
            return exc.code, payload
        raise AssertionError(f"{method} {path} -> HTTP {exc.code}: {raw[:400]}")


def reset_scenario() -> None:
    status, body = call("POST", "/api/do-verify/dev/reset")
    assert status == 200 and body.get("ok"), body
    print("  ↺ 场景已复位为种子初始状态（wq_17 判定恢复为已发出）")


def report_detail(code: str) -> dict:
    _, body = call("GET", f"/api/do-verify/detail/{code}")
    return body


def phase_a_time_window() -> None:
    print("\n=== A. 8 点样本的校准时间窗与跨仪器隔离 ===")
    _, inst_body = call("GET", "/api/do-verify/instruments?at=2026-12-03%2008:00")
    instruments = {i["equipment_id"]: i for i in inst_body["items"]}
    check("同站存在 DO-3 与另一台溶氧仪 DO-2",
          {"DO-3", "DO-2"} <= set(instruments),
          f"仪器={sorted(instruments)}")
    do3_at8 = instruments.get("DO-3", {}).get("applicable_credential_at")
    do2_at8 = instruments.get("DO-2", {}).get("applicable_credential_at")
    check("DO-3 在 08:00 无适用校准（10点校准未生效、原校准已过期、更正不作凭据）",
          do3_at8 is None, f"applicable={do3_at8}")
    check("DO-2 在 08:00 适用 CAL-DO2-20261201",
          do2_at8 == "CAL-DO2-20261201", f"applicable={do2_at8}")

    # A1. DO-3 的 8 点样本 wq_18：上报 + 核验 → 必须拿不到回执
    s, reg = call("POST", "/api/do-verify/samples", {
        "样本编号": "wq_18", "监测站点": "黄海监测站A1", "仪器编号": "DO-3",
        "采样时间": "2026-12-03 08:00", "溶解氧读数": "3.60mg/L",
        "采样人": "陆澄", "备注说明": "DO-3 早8点样本，仅有10点生效校准",
    })
    check("wq_18(DO-3,08:00) 上报成功", reg.get("ok") and reg["entry"]["样本编号"] == "wq_18",
          reg.get("message", ""))
    _, ver = call("POST", "/api/do-verify/samples/verify",
                  {"sample_no": "wq_18", "operator": "秦精度"})
    check("wq_18 核验不予采纳且无回执", ver.get("ok") is False and ver.get("receipt") is None,
          ver.get("message", "")[:160])
    cand = {d.get("校准凭据号"): d for d in (ver.get("verification") or {}).get("候选校准", [])}
    c10 = cand.get("CAL-DO3-20261203-1000")
    check("拒绝原因明确指出 10 点校准在采样后才生效",
          bool(c10 and not c10["适用"] and "早于校准生效时间" in c10.get("不适用原因", "")
               and "10:00" in c10["不适用原因"]),
          c10.get("不适用原因", "") if c10 else "缺少 10 点校准候选判定")
    code404, rc404 = call("GET", "/api/do-verify/receipts/RCP-WQ18", expect_http_error=True)
    check("RCP-WQ18 未落库（按回执号查询 404）", code404 == 404, f"HTTP {code404}")

    # A2. 同站 DO-2 的 8 点样本 wq_19：校准通过 → 必须拿到回执，且凭据属于 DO-2
    _, reg2 = call("POST", "/api/do-verify/samples", {
        "样本编号": "wq_19", "监测站点": "黄海监测站A1", "仪器编号": "DO-2",
        "采样时间": "2026-12-03 08:00", "溶解氧读数": "7.42mg/L",
        "采样人": "江澈", "备注说明": "同站另一台仪器 DO-2 早8点样本，校准覆盖采样时刻",
    })
    check("wq_19(DO-2,08:00) 上报成功", reg2.get("ok"), reg2.get("message", ""))
    _, ver2 = call("POST", "/api/do-verify/samples/verify",
                   {"sample_no": "wq_19", "operator": "秦精度"})
    rc19 = ver2.get("receipt") or {}
    check("wq_19 取得溶氧采纳回执 RCP-WQ19",
          ver2.get("ok") and rc19.get("回执编号") == "RCP-WQ19", ver2.get("message", ""))
    check("RCP-WQ19 绑定 DO-2 自己的原校准 CAL-DO2-20261201（未借用 DO-3）",
          rc19.get("仪器编号") == "DO-2"
          and rc19.get("校准凭据号") == "CAL-DO2-20261201"
          and (rc19.get("校准快照") or {}).get("仪器编号") == "DO-2",
          f"仪器={rc19.get('仪器编号')} 凭据={rc19.get('校准凭据号')}")
    check("RCP-WQ19 冻结的采用读数为 7.42mg/L",
          rc19.get("溶解氧读数") == "7.42mg/L", rc19.get("溶解氧读数", ""))

    # A3. 时间规则反向佐证：DO-3 11:00 样本可使用 10:00 生效的校准
    _, reg3 = call("POST", "/api/do-verify/samples", {
        "样本编号": "wq_20", "监测站点": "黄海监测站A1", "仪器编号": "DO-3",
        "采样时间": "2026-12-03 11:00", "溶解氧读数": "6.88mg/L", "采样人": "陆澄",
    })
    check("wq_20(DO-3,11:00) 上报成功", reg3.get("ok"), reg3.get("message", ""))
    _, ver3 = call("POST", "/api/do-verify/samples/verify", {"sample_no": "wq_20"})
    rc20 = ver3.get("receipt") or {}
    check("DO-3 11:00 样本可沿用 10:00 生效校准取得 RCP-WQ20",
          ver3.get("ok") and rc20.get("校准凭据号") == "CAL-DO3-20261203-1000",
          f"凭据={rc20.get('校准凭据号')}")


def phase_b_wq17_receipt_reconcile() -> dict:
    print("\n=== B. wq_17 原回执落库与三账核对 ===")
    _, by_receipt = call("GET", "/api/do-verify/receipts/RCP-WQ17")
    _, by_sample = call("GET", "/api/do-verify/receipts/wq_17")
    r1 = by_receipt.get("receipt") or {}
    r2 = by_sample.get("receipt") or {}
    check("按回执编号 RCP-WQ17 查到已落库回执", r1.get("回执编号") == "RCP-WQ17")
    check("接班人按同一编号 wq_17（样本号）查到同一张回执",
          r2.get("回执编号") == "RCP-WQ17" and r2.get("id") == r1.get("id"))

    detail = report_detail("wq_17")
    rec = detail.get("reconciliation") or {}
    check("详情聚合 found=true 且三账核对 consistent=true",
          detail.get("found") is True and rec.get("consistent") is True,
          json.dumps([c for c in rec.get("checks", []) if not c["通过"]], ensure_ascii=False))
    check("回执实际采用溶氧 = 样本读数 = 2.90mg/L",
          rec.get("used_do_reading") == "2.90mg/L", rec.get("used_do_reading"))
    check("回执绑定原校准凭据 CAL-DO3-20261128（校准记录id=5）",
          rec.get("original_calibration_credential") == "CAL-DO3-20261128"
          and rec.get("original_calibration_id") == 5)
    check("追溯更正 CAL-DO3-CORR-20261203 独立存在但未配到原结论",
          rec.get("correction_credentials") == ["CAL-DO3-CORR-20261203"]
          and all(c["通过"] for c in rec["checks"] if c["项"] == "原结论未配到更正后校准"))
    case = detail.get("case") or {}
    check("HD-WQ17 低氧判定处于已发出/未办结，结论低氧且采用 2.90mg/L",
          case.get("判定单号") == "HD-WQ17" and case.get("状态") == "已发出"
          and case.get("判定结论") == "低氧" and case.get("采用溶氧读数") == "2.90mg/L"
          and case.get("办结人") is None,
          f"状态={case.get('状态')} 办结人={case.get('办结人')}")
    rt = detail.get("retest") or {}
    check("RT-WQ17 复测已由接班值班组（李渡）申请，锚定原校准凭据",
          rt.get("复测单号") == "RT-WQ17"
          and "接班" in str(rt.get("责任方", "")) and "李渡" in str(rt.get("申请人", ""))
          and rt.get("原校准凭据号") == "CAL-DO3-20261128",
          f"责任方={rt.get('责任方')} 凭据={rt.get('原校准凭据号')}")
    return detail


def phase_c_correction() -> None:
    print("\n=== C. DO-3 追溯更正送达（幂等，不改写原回执） ===")
    payload = {
        "更正凭据号": "CAL-DO3-CORR-20261203",
        "仪器编号": "DO-3",
        "更正自校准id": 5,
        "更正自凭据号": "CAL-DO3-20261128",
        "校准人": "秦精度",
        "生效时间": "2026-12-03 09:40",
        "更正说明": "验收脚本重复送达：应幂等返回已有更正记录",
    }
    s, body = call("POST", "/api/do-verify/corrections", payload)
    check("追溯更正送达接口 ok 且返回既有更正凭据",
          body.get("ok") and (body.get("correction") or {}).get("校准凭据号") == "CAL-DO3-CORR-20261203",
          body.get("message", ""))
    detail = report_detail("HD-WQ17")
    rc = (detail.get("receipt") or {})
    check("更正送达后 RCP-WQ17 仍冻结原校准 id=5 / CAL-DO3-20261128",
          rc.get("校准记录id") == 5 and rc.get("校准凭据号") == "CAL-DO3-20261128"
          and (rc.get("校准快照") or {}).get("校准凭据号") == "CAL-DO3-20261128")
    check("判定单收到更正通知且处理原则写明不替换原凭据",
          bool((detail.get("case") or {}).get("追溯更正通知")),
          json.dumps((detail.get("case") or {}).get("追溯更正通知"), ensure_ascii=False)[:160])


def arbitration_round(order: list[str], label: str) -> None:
    """按给定入口顺序提交办结，断言第一个成功、第二个冲突并看到胜出方。"""
    print(f"\n=== D. 双入口办结仲裁（{label}：提交顺序 {' → '.join(order)}） ===")
    reset_scenario()
    # 接班人先按同一编号查询已落库回执并接手
    detail = report_detail("wq_17")
    check(f"[{label}] 接班人按 wq_17 查到回执与在办判定",
          (detail.get("receipt") or {}).get("回执编号") == "RCP-WQ17"
          and (detail.get("case") or {}).get("状态") == "已发出")
    _, claim = call("POST", "/api/do-verify/cases/HD-WQ17/claim",
                    {"operator": "李渡（接班值班分析员）", "entry": "接班入口"})
    check(f"[{label}] 接班入口接手办理成功", claim.get("ok") is True, claim.get("message", ""))

    winners = {}
    for entry in order:
        if entry == "原班入口":
            operator = "陆澄（原班分析员）"
        else:
            operator = "李渡（接班值班分析员）"
        _, res = call("POST", "/api/do-verify/cases/HD-WQ17/complete",
                      {"operator": operator, "entry": entry,
                       "remark": f"{label} 轮次：按原回执确认低氧结论"})
        winners[entry] = res
        if len(winners) == 1:
            check(f"[{label}] 首个提交（{entry}）完成本轮",
                  res.get("ok") is True and (res.get("case") or {}).get("状态") == "已办结",
                  res.get("message", "")[:180])
            check(f"[{label}] 胜出方记录为 {operator}",
                  (res.get("winner") or {}).get("person") == operator
                  and (res.get("winner") or {}).get("entry") == entry)
        else:
            first_entry = order[0]
            first_operator = "陆澄（原班分析员）" if first_entry == "原班入口" else "李渡（接班值班分析员）"
            check(f"[{label}] 第二个提交（{entry}）被仲裁拒绝（conflict）",
                  res.get("ok") is False and res.get("conflict") is True,
                  res.get("message", "")[:200])
            win = res.get("winner") or {}
            check(f"[{label}] 冲突响应明确显示已由 {first_operator} 办完",
                  win.get("person") == first_operator and win.get("entry") == first_entry
                  and bool(win.get("at")), json.dumps(win, ensure_ascii=False))
            final_case = res.get("case") or {}
            check(f"[{label}] 落库判定单办结人保持为先提交方",
                  final_case.get("办结人") == first_operator and final_case.get("办结入口") == first_entry
                  and final_case.get("状态") == "已办结")

    detail = report_detail("wq_17")
    rec = detail.get("reconciliation") or {}
    check(f"[{label}] 办结后详情三账仍一致，原结论未配到更正校准",
          rec.get("consistent") is True
          and rec.get("original_calibration_credential") == "CAL-DO3-20261128",
          json.dumps([c for c in rec.get("checks", []) if not c["通过"]], ensure_ascii=False))
    case = detail.get("case") or {}
    expected_winner = "陆澄（原班分析员）" if order[0] == "原班入口" else "李渡（接班值班分析员）"
    check(f"[{label}] 详情页可见最终办结人 = {expected_winner}",
          case.get("办结人") == expected_winner and case.get("办结时间") is not None,
          f"办结人={case.get('办结人')} 时间={case.get('办结时间')}")


def concurrency_round() -> None:
    print("\n=== E. 真并发：原班/接班同时提交办结，仅一方生效 ===")
    reset_scenario()
    results: dict[str, dict] = {}

    def submit(entry: str, operator: str) -> tuple[str, dict]:
        _, body = call("POST", "/api/do-verify/cases/HD-WQ17/complete",
                       {"operator": operator, "entry": entry})
        return entry, body

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(submit, "原班入口", "陆澄（原班分析员）"),
            pool.submit(submit, "接班入口", "李渡（接班值班分析员）"),
        ]
        for fut in futures:
            entry, body = fut.result()
            results[entry] = body

    oks = [e for e, b in results.items() if b.get("ok")]
    conflicts = [e for e, b in results.items() if b.get("conflict")]
    check("并发下恰好一个入口办结成功、另一个收到冲突",
          len(oks) == 1 and len(conflicts) == 1,
          f"成功={oks} 冲突={conflicts}")
    winner_entry = oks[0] if oks else None
    winner_op = "陆澄（原班分析员）" if winner_entry == "原班入口" else "李渡（接班值班分析员）"
    win_body = results.get(winner_entry, {})
    check("成功响应的胜出方与提交入口一致",
          (win_body.get("winner") or {}).get("person") == winner_op,
          json.dumps(win_body.get("winner"), ensure_ascii=False))
    _, detail_body = call("GET", "/api/do-verify/detail/wq_17")
    case = detail_body.get("case") or {}
    check("落库最终办结人与并发胜出方一致（无重复办结）",
          case.get("状态") == "已办结" and case.get("办结人") == winner_op,
          f"办结人={case.get('办结人')} 入口={case.get('办结入口')}")
    event_count = sum(1 for e in case.get("事件日志", []) if e.get("动作") == "完成本轮判定")
    check("事件日志中只有一条「完成本轮判定」", event_count == 1, f"count={event_count}")
    check("并发办结后三账核对仍一致且锚定原凭据",
          (detail_body.get("reconciliation") or {}).get("consistent") is True
          and (detail_body.get("receipt") or {}).get("校准凭据号") == "CAL-DO3-20261128")


def retest_phase() -> None:
    print("\n=== F. 复测按原回执办理与责任归属 ===")
    reset_scenario()
    # 重复申请应幂等返回种子 RT-WQ17（接班人已持同批样本申请）
    _, body = call("POST", "/api/do-verify/retests", {
        "样本编号": "wq_17", "entry": "接班入口", "applicant": "李渡（接班值班分析员）",
        "reason": "验收脚本：重复申请应幂等",
    })
    rt = body.get("retest") or {}
    check("复测申请按 wq_17 幂等返回 RT-WQ17",
          body.get("ok") and rt.get("复测单号") == "RT-WQ17" and body.get("already_exists") is True,
          body.get("message", ""))
    check("复测对应原校准凭据 CAL-DO3-20261128 与原回执 RCP-WQ17",
          rt.get("回执编号") == "RCP-WQ17" and rt.get("原校准凭据号") == "CAL-DO3-20261128"
          and rt.get("原校准记录id") == 5)
    _, a1 = call("POST", "/api/do-verify/retests/RT-WQ17/actions",
                 {"action": "受理复测", "operator": "何复测（水质复测组）"})
    check("复测受理 → 已受理", a1.get("ok") and (a1.get("retest") or {}).get("状态") == "已受理",
          a1.get("message", ""))
    _, a2 = call("POST", "/api/do-verify/retests/RT-WQ17/actions",
                 {"action": "完成复测", "operator": "何复测（水质复测组）", "reading": "3.05mg/L"})
    rt2 = a2.get("retest") or {}
    check("复测完成并登记复测读数 3.05mg/L，凭据仍为原校准",
          a2.get("ok") and rt2.get("状态") == "已完成" and rt2.get("复测读数") == "3.05mg/L"
          and rt2.get("原校准凭据号") == "CAL-DO3-20261128", a2.get("message", ""))


def main() -> int:
    print(f"采样校准核验场景验收 → {BASE_URL}")
    try:
        status, health = call("GET", "/api/health")
        if status != 200 or not health.get("ok"):
            raise RuntimeError(f"健康检查异常: {health}")
        print(f"后端健康：modules={health.get('modules')}")
    except Exception as exc:  # noqa: BLE001
        print(f"❌ 无法连接后端 {BASE_URL}：{exc}\n请先启动：cd /workspace/backend && ./run.sh")
        return 2

    reset_scenario()
    phase_a_time_window()
    phase_b_wq17_receipt_reconcile()
    phase_c_correction()
    arbitration_round(["原班入口", "接班入口"], "顺序一")
    arbitration_round(["接班入口", "原班入口"], "顺序二")
    concurrency_round()
    retest_phase()

    print("\n" + "=" * 72)
    print(f"核对结果：通过 {PASS} 项，失败 {FAIL} 项")
    if FAILURES:
        print("失败明细：")
        for item in FAILURES:
            print(f"  - {item}")
    print("=" * 72)
    # 复位回初始叙事状态，方便人工打开前端看到“已发出未办结”的 wq_17。
    try:
        reset_scenario()
        print("已复位场景至初始状态（HD-WQ17 已发出、RT-WQ17 已申请）。")
    except Exception:  # noqa: BLE001
        pass
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
