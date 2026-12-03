# 采样校准核验 · 场景实现与核对报告

日期：2026-12-03 ｜ 技术栈：FastAPI + SQLite（`app/store.py`）、Vue 3 + TS + Vite

## 1. 需求与实现对照

| 任务要求 | 实现位置 | 核对方式与结果 |
| --- | --- | --- |
| 新增「采样校准核验」，分析员确认低氧结论前能拿到溶氧采纳回执 | `backend/app/services/do_verify.py`、`backend/app/routers/do_verify.py`（`/api/do-verify/samples`、`/samples/verify`、`/receipts`）；前端 `frontend/src/views/DoVerifyView.vue`（导航「采样校准核验」`/sampling-verify`，水质监测页入口横幅） | 上报样本→按采样时刻匹配校准→签发不可变回执；51 项 HTTP 核对全过 |
| 校准适用性看实际采样时间；8 点样本不能沿用 10 点后才有效的校准 | `find_applicable_calibration()` 校验 `生效时间 ≤ 采样时间 < 失效时间`；种子 `CAL-DO3-20261203-1000` 生效 `2026-12-03 10:00` | wq_18（DO-3，08:00）被拒，拒绝原因明确命中「采样 08:00 早于生效 10:00」；wq_20（DO-3，11:00）凭该 10 点校准出回执（反向佐证） |
| 同站另一台仪器通过校准也不能替 DO-3 取得资格 | 候选校准强制 `仪器编号` 完全相等；种子 DO-2 + `CAL-DO2-20261201`（覆盖 08:00） | wq_19（DO-2，08:00）出 `RCP-WQ19` 且凭据/快照均为 DO-2；DO-3 的 wq_18 候选判定中不含跨仪器借用 |
| wq_17 已用采纳回执发出低氧判定、尚未办完；DO-3 追溯更正已到；接班同批申请复测 | 种子集合 `do_sample/do_receipt/hypoxia_case/do_retest` + `data_calibration` id=5/8：`wq_17`→`RCP-WQ17`（冻结 `CAL-DO3-20261128` 与 DO 2.90mg/L）→`HD-WQ17`（已发出）；更正 `CAL-DO3-CORR-20261203`；复测 `RT-WQ17`（接班李渡，责任方接班值班组） | `GET /api/do-verify/detail/wq_17` 返回 `reconciliation.consistent=true`；28 项 jsdom 真实挂载交互全过 |
| 重开办理详情页不报错；回执、实际采用 DO、校准记录对得上；原结论不配到更正后校准 | `detail()` 防御性聚合 + `_reconcile()` 六项核对；回执内嵌 `校准快照` 且只引用原校准 id=5；更正仅追加独立校准行 | 详情接口对 wq_17 / RCP-WQ17 / HD-WQ17 / RT-WQ17 均可打开；核对项含「回执-样本读数一致」「凭据号三方一致」「采样落在原窗」「原结论未配到更正校准」「判定单与回执一致」 |
| 低氧判定与复测都按原回执办理；交班只有一边能继续拿该水样作待确认依据 | `complete_case()` 在 `store.edit("hypoxia_case")` 写事务内做状态 CAS；复测记录固定 `原校准凭据号=CAL-DO3-20261128` | 两种提交顺序（原班先/接班先）各一轮 + 真并发一轮：恰好一方 `ok`，另一方 `conflict` 且带胜出人/入口/时间；事件日志仅一条「完成本轮判定」 |
| 接班人按同一编号查询已落库回执后继续办理，或看到已由谁办完 | `GET /receipts/{code}` 与 `/detail/{code}` 支持回执号/样本号/判定单号/复测单号（大小写不敏感）；`claim` 接手；冲突响应与办结面板显示 winner | 脚本断言 `RCP-WQ17` 与 `wq_17` 查到同一张回执；DOM 双窗口测试中 B 端旧页面提交收到「已由 陆澄（原班入口）…办完」并刷新出办结人 |
| 给 DO-3 与同站另一台仪器各报一个 8 点样本，检查只有 10 点校准的样本拿不到回执 | 验收脚本 A 阶段（wq_18/wq_19） | 见下「验证结果」 |
| 追溯更正送达时判定在办，分别从原班/接班入口提交，核对谁完成本轮、谁负责复测、原校准凭据 | 脚本 C/D/E/F 阶段；前端详情卡提供 `do-case-complete-original` / `do-case-complete-successor` 双按钮 | 51 项全过；复测责任方=接班值班组（李渡），凭据始终 `CAL-DO3-20261128`；复测受理→完成流转验证通过 |

## 2. 验证结果

### 后端 HTTP 场景脚本（无第三方依赖，标准库）

```bash
cd /workspace/backend
.venv/bin/python -I scripts/verify_do_scenario.py
# 核对结果：通过 51 项，失败 0 项（exit 0）
```

覆盖：A 时间窗/跨仪器隔离（12 项）、B wq_17 三账核对与同编号查询（9 项）、C 更正幂等与凭据不变（3 项）、D 两种顺序双入口仲裁（各 10 项）、E 真并发仲裁（5 项）、F 复测幂等/责任/凭据/流转（4 项）等。完整输出：`backend/scripts/verify_report.log`。脚本首尾自动 `POST /api/do-verify/dev/reset` 复位种子状态，可重复执行。

### 前端

- `npm run typecheck`（vue-tsc --noEmit）：通过（顺带补齐了 starter 缺失的 `EntryRow/ActionResult/PageResult/OverviewResult/ModuleMeta` 类型，并修复 `WorkbenchView` 未解构 `reload` 导致筛选查询按钮运行时未定义的问题）。
- `npm run build`：通过，产物 `dist/assets/index-*.js`（148 kB）。
- Vite dev（5173）`/api` 代理到 8000 实测通过；所有改动模块经 Vite 转换无错。
- jsdom + 生产构建产物真实挂载双窗口交互冒烟：**28 项全过、无 Vue 运行时错误**，包含详情三账渲染、两入口点击仲裁、冲突文案、复位后 DO-3 8 点拒绝表单与 DO-2 8 点采纳表单。

### 顺带修复的 starter 缺陷

- `GET /api/{module}/{entry_id}` 的 `entry_id: int` 注解使资源路由以默认 str 转换器抢先匹配，导致 `/api/analysis/*`、`/api/stats/*` 两段式 GET 全部返回 422（如 `/api/analysis/dashboard`）。已将路径改为 `/{module}/{entry_id:int}`（动作路由同步），现这些接口均 200，数字详情路由不受影响。
- `Store.edit()` 原本 `yield` 空值，新增工作流以 `as records` 取用事务记录；已改为 `yield records`，旧用法完全兼容。

## 3. 种子场景时间线（2026-12-03）

| 时间 | 事件 | 凭据/单据 |
| --- | --- | --- |
| 2026-11-28 10:00 ~ 2026-12-02 18:00 | DO-3 原校准有效窗 | `CAL-DO3-20261128`（校准记录 id=5，已确认） |
| 2026-12-02 08:10 | wq_17 采样（DO-3，DO 2.90mg/L，批次 B20261202-A） | `do_sample#1` |
| 2026-12-02 08:42 | 核验通过，签发回执并冻结校准快照 | `RCP-WQ17`（`do_receipt#1`） |
| 2026-12-02 09:12 | 原班陆澄凭回执发出低氧判定（未办结） | `HD-WQ17`（已发出） |
| 2026-12-03 09:40 | DO-3 追溯更正送达（更正自原校准） | `CAL-DO3-CORR-20261203`（校准 id=8） |
| 2026-12-03 09:55 | 接班李渡持同批样本申请复测 | `RT-WQ17`（已申请，责任方接班值班组） |
| 2026-12-03 10:00 | DO-3 新校准才生效（覆盖 10 点后样本） | `CAL-DO3-20261203-1000`（id=6） |
| 2026-12-03 08:00 | 验收新报：DO-3 wq_18 → 无适用校准，**无回执**；同站 DO-2 wq_19 → 覆盖校准，`RCP-WQ19` | `CAL-DO2-20261201`（id=7，窗 12-01 09:00 ~ 12-08 18:00） |

## 4. 新增/修改文件

**后端新增**

- `backend/app/services/do_verify.py` — 核验领域服务（时间窗匹配、回执快照、判定原子仲裁、更正送达、复测流转、详情三账核对、场景复位）。
- `backend/app/routers/do_verify.py` — 18 个 `/api/do-verify/*` 接口。
- `backend/scripts/verify_do_scenario.py` — 51 项端到端验收脚本。
- `backend/scripts/verify_report.log` — 最终一次 51/51 运行记录。

**后端修改**

- `backend/app/seed.py` — 新增 DO-3/DO-2 设备与 4 条校准（含时间窗/追溯更正）、5 个工作流集合的 canonical 种子。
- `backend/app/routers/__init__.py` — 注册 do_verify 路由（优先于通用资源路由）。
- `backend/app/routers/resource.py` — 详情/动作路径使用 `{entry_id:int}` 转换器，修复路由遮蔽。
- `backend/app/store.py` — `edit()` 产出事务记录列表。

**前端新增**

- `frontend/src/views/DoVerifyView.vue` — 采样校准核验台（样本上报表单、编号查询与三账详情、更正面板、判定双入口办结、复测流转、四张清单与仪器时间窗）。
- `frontend/src/api/do-verify.ts` — 接口封装与类型。

**前端修改**

- `frontend/src/router/index.ts` — 新增 `/sampling-verify` 静态路由（置于通配模块路由之前）。
- `frontend/src/App.vue` — 侧栏新增「采样校准核验」导航。
- `frontend/src/views/WorkbenchView.vue` — 水质监测页新增核验台入口横幅；解构补 `reload`。
- `frontend/src/data/types.ts` — 补齐 starter 缺失的共享类型。
- `README.md` — 新功能说明、规则与验收命令。

## 5. 复现方式

```bash
# 终端 1：后端（首次会自动建 runtime/workbench.sqlite3 并写入种子）
cd /workspace/backend && ./run.sh          # http://127.0.0.1:8000 ，健康检查 /api/health

# 终端 2：前端
cd /workspace/frontend && npm ci && npm run dev   # http://127.0.0.1:5173/sampling-verify

# 终端 3：场景核对（可重复执行）
cd /workspace/backend && .venv/bin/python -I scripts/verify_do_scenario.py
```

也可直接浏览 `http://127.0.0.1:8000/docs` 查看 `/api/do-verify` 的 18 个接口。
