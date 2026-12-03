# 海洋环境监测数据分析系统

海洋学家、监测工程师和数据分析师共同管理海洋监测站点，记录水质与生物多样性数据，分析生态环境变化趋势后按监测周期编制评估报告。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/views/DoVerifyView.vue      采样校准核验台（回执/三账详情/双入口办理）
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装（含 do-verify.ts）
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/routers/do_verify.py  采样校准核验/回执/判定/复测专用接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/do_verify.py 时间窗适用性、回执快照、双入口仲裁、更正/复测
│   ├── app/services/base.py     共享服务骨架
│   ├── app/store.py          SQLite 持久化数据仓库与示例数据
│   └── scripts/verify_do_scenario.py  场景验收脚本（51 项核对）
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 站点登记 | `station_register` | 监测站点 | 站点编号、站点名称、所属海域 |
| 水质监测 | `water_quality` | 水质数据 | 监测站点、水温读数、盐度读数 |
| 浮游生物调查 | `plankton_survey` | 浮游生物记录 | 调查站点、网具型号、采样深度 |
| 底栖生物调查 | `benthos_survey` | 底栖生物记录 | 调查站点、底质类型、采样工具 |
| 沉积物分析 | `sediment_analysis` | 沉积物样品 | 采样站点、采样深度、粒度组成 |
| 营养盐监测 | `nutrient_monitor` | 营养盐数据 | 监测站点、硝酸盐浓度、磷酸盐浓度 |
| 赤潮预警 | `red_tide_alert` | 赤潮记录 | 发生海域、优势藻种、藻密度 |
| 海气观测 | `meteorological_obs` | 气象数据 | 观测站点、风速读数、风向数据 |
| 海流测量 | `current_measure` | 海流数据 | 测量站点、流速数据、流向数据 |
| 生物多样性评估 | `biodiversity_index` | 评估记录 | 评估区域、Shannon指数、Simpson指数 |
| 污染源排查 | `pollution_source` | 排查记录 | 排查区域、污染类型、疑似来源 |
| 栖息地制图 | `habitat_map` | 栖息地图层 | 图层名称、覆盖海域、底质类型 |
| 设备部署 | `equipment_deploy` | 设备记录 | 设备编号、设备类型、部署站点 |
| 数据校准 | `data_calibration` | 校准记录 | 仪器编号、校准项目、标准值 |
| 调查航次 | `research_voyage` | 航次档案 | 航次编号、调查海域、起止日期 |
| 模型模拟 | `model_simulation` | 模拟记录 | 模拟主题、模型类型、输入参数 |
| 评价报告 | `assessment_report` | 报告档案 | 报告标题、监测周期、评价海域 |
| 协作单位 | `cooperation_unit` | 协作档案 | 单位名称、协作内容、协作周期 |

## 采样校准核验（溶氧采纳回执）

水质样本在确认低氧结论前，必须先通过「采样时仪器校准核验」并取得**溶氧采纳回执**。该能力是跨 `water_quality`、`data_calibration`、`equipment_deploy` 的专用工作流，前端入口为左侧导航「采样校准核验」（路由 `/sampling-verify`，水质监测页顶部也有入口横幅），后端接口前缀 `/api/do-verify`（OpenAPI 见 `/docs`）。

核心规则（全部在 `backend/app/services/do_verify.py` 内实现）：

- **适用性看实际采样时间**：校准记录必须满足 `生效时间 ≤ 采样时间 < 失效时间`；`2026-12-03 08:00` 的样本不能沿用当天 `10:00` 才生效的校准（`CAL-DO3-20261203-1000`）。
- **仪器严格同号**：只匹配样本所用仪器（如 `DO-3`）的校准；同站另一台仪器 `DO-2` 校准通过（`CAL-DO2-20261201`，覆盖 8 点）也不能替 DO-3 样本取得采纳资格。
- **回执快照不可变**：签发回执 `RCP-<样本号>` 时冻结当时采用的校准记录快照与实际采用的溶氧读数；DO-3 的追溯更正 `CAL-DO3-CORR-20261203` 只新增更正校准记录，不覆盖 `RCP-WQ17` 与原凭据 `CAL-DO3-20261128`。
- **低氧判定双入口仲裁**：`HD-WQ17` 凭 `RCP-WQ17` 发出后处于「已发出」；原班入口（陆澄）与接班入口（李渡）提交办结时在同一写事务内按落库状态原子仲裁，仅一方完成本轮，另一方收到 `conflict` 并看到已由谁、在何时办完。接班人可按 `wq_17` / `RCP-WQ17` / `HD-WQ17` 同一编号查询已落库回执后继续办理。
- **复测按原回执办理**：接班登记的同批复测 `RT-WQ17`（责任方：接班值班组李渡）锚定 `RCP-WQ17` 与原校准 `CAL-DO3-20261128`，不得改用更正后校准。
- **详情三账核对**：`GET /api/do-verify/detail/{code}` 聚合样本、回执、原校准（含快照）、追溯更正、判定单、复测与核验记录，并返回 `reconciliation.consistent`；重开办理详情页不会因更正记录而把原结论配到新校准上。

种子场景（首次启动自动建库）：黄海监测站A1 同站两台溶氧仪 `DO-3`、`DO-2`；`wq_17`（DO-3，2026-12-02 08:10，DO 2.90mg/L）已有回执 `RCP-WQ17`、在办判定 `HD-WQ17`、接班复测 `RT-WQ17` 与 DO-3 追溯更正。验收脚本会新报两个 `2026-12-03 08:00` 样本（DO-3 的 `wq_18` 被拒、DO-2 的 `wq_19` 出回执），并跑完两种提交顺序与真并发仲裁。

```bash
# 先启动后端（默认 127.0.0.1:8000），然后：
cd backend
.venv/bin/python -I scripts/verify_do_scenario.py            # 51 项 HTTP 核对
BASE_URL=http://127.0.0.1:8000 .venv/bin/python -I scripts/verify_do_scenario.py
```

脚本开始/结束会调用 `POST /api/do-verify/dev/reset` 把工作流集合复位为种子初始状态，可重复执行；完整运行记录见 `backend/scripts/verify_report.log`。

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
