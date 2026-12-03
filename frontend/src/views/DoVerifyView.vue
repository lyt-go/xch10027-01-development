<template>
  <section class="page do-verify-page" data-testid="do-verify-view">
    <header class="page-head">
      <div>
        <h2>采样校准核验 · 溶氧采纳回执</h2>
        <p class="page-desc">
          水质样本按<b>实际采样时间</b>匹配<b>同一仪器</b>的有效校准；核验通过才签发不可变的溶氧采纳回执，
          分析员凭回执确认低氧结论。DO-3 追溯更正只进更正链，不覆盖原回执凭据；原班与接班入口的办结提交按落库状态仲裁，仅一方完成本轮。
        </p>
      </div>
      <div class="page-actions dv-head-actions">
        <div class="entry-switch" role="group" aria-label="当前办理入口">
          <button
            type="button"
            class="entry-btn"
            :class="{ active: entry === ENTRY_ORIGINAL }"
            data-testid="do-entry-original"
            @click="setEntry(ENTRY_ORIGINAL)"
          >
            原班入口 · 陆澄
          </button>
          <button
            type="button"
            class="entry-btn"
            :class="{ active: entry === ENTRY_SUCCESSOR }"
            data-testid="do-entry-successor"
            @click="setEntry(ENTRY_SUCCESSOR)"
          >
            接班入口 · 李渡
          </button>
        </div>
        <button class="btn ghost" type="button" data-testid="do-reset" :disabled="busy" @click="resetScenario">
          复位场景
        </button>
        <button class="btn" type="button" @click="reloadAll">刷新清单</button>
      </div>
    </header>

    <div class="stat-row">
      <article class="stat-card"><span class="stat-label">DO 样本</span><strong class="stat-value">{{ board?.counts?.samples ?? 0 }}</strong></article>
      <article class="stat-card"><span class="stat-label">溶氧采纳回执</span><strong class="stat-value">{{ board?.counts?.receipts ?? 0 }}</strong></article>
      <article class="stat-card"><span class="stat-label">核验拒绝</span><strong class="stat-value warn">{{ board?.counts?.rejected ?? 0 }}</strong></article>
      <article class="stat-card"><span class="stat-label">低氧判定 · 未办结</span><strong class="stat-value">{{ board?.counts?.cases_open ?? 0 }}</strong></article>
      <article class="stat-card"><span class="stat-label">低氧判定 · 已办结</span><strong class="stat-value ok">{{ board?.counts?.cases_closed ?? 0 }}</strong></article>
      <article class="stat-card"><span class="stat-label">复测单 · 在办</span><strong class="stat-value">{{ board?.counts?.retests_open ?? 0 }}</strong></article>
      <article class="stat-card"><span class="stat-label">追溯更正</span><strong class="stat-value warn">{{ board?.counts?.corrections ?? 0 }}</strong></article>
    </div>

    <div class="dv-grid">
      <div class="dv-col dv-left">
        <article class="dv-card">
          <h3>① 上报样本并执行采样校准核验</h3>
          <form class="dv-form" data-testid="do-sample-form" @submit.prevent="submitSample">
            <label class="dv-field">
              <span>样本编号 <em>留空自动编号</em></span>
              <input v-model="sampleForm.sampleNo" data-testid="do-sample-no" placeholder="如 wq_18" />
            </label>
            <label class="dv-field">
              <span>监测站点</span>
              <input v-model="sampleForm.station" list="station-list" data-testid="do-station" placeholder="选择或输入站点名称" />
              <datalist id="station-list">
                <option v-for="s in stations" :key="String(s['站点编号'])" :value="String(s['站点名称'] ?? '')"></option>
              </datalist>
            </label>
            <label class="dv-field">
              <span>采样仪器（必须与校准记录同号）</span>
              <select v-model="sampleForm.instrument" data-testid="do-instrument">
                <option value="" disabled>选择实际采样的溶氧仪</option>
                <option v-for="ins in instruments" :key="ins.equipment_id" :value="ins.equipment_id">
                  {{ ins.equipment_id }} · {{ ins.station }} · {{ ins.calibrations.length }} 条校准
                </option>
              </select>
            </label>
            <label class="dv-field">
              <span>实际采样时间（适用性以此为准）</span>
              <input v-model="sampleForm.sampleTime" type="datetime-local" data-testid="do-sample-time" />
            </label>
            <label class="dv-field">
              <span>溶解氧读数</span>
              <input v-model="sampleForm.doValue" data-testid="do-do-value" placeholder="如 3.60mg/L" />
            </label>
            <label class="dv-field">
              <span>采样 / 分析人</span>
              <input v-model="sampleForm.operator" data-testid="do-sampler" placeholder="如 陆澄" />
            </label>
            <button class="btn primary dv-submit" type="submit" data-testid="do-submit-sample" :disabled="submittingSample">
              {{ submittingSample ? '核验中…' : '上报并签发/拒绝回执' }}
            </button>
          </form>
          <p v-if="instrumentHint" class="dv-hint" data-testid="do-instrument-hint">{{ instrumentHint }}</p>

          <div v-if="sampleResult" class="dv-result" :class="sampleResult.ok ? 'result-ok' : 'result-bad'" data-testid="do-sample-result">
            <strong>{{ sampleResult.ok ? '✅ 采样校准核验通过，溶氧采纳回执已落库' : '⛔ 采样校准核验未通过，不签发回执' }}</strong>
            <p>{{ sampleResult.message }}</p>
            <div v-if="sampleResult.receipt" class="rc-mini">
              <span>回执编号：<b data-testid="sample-receipt-no">{{ sampleResult.receipt['回执编号'] }}</b></span>
              <span>原校准凭据：<b>{{ sampleResult.receipt['校准凭据号'] }}</b></span>
              <span>实际采用 DO：<b>{{ sampleResult.receipt['溶解氧读数'] }}</b></span>
              <button class="link" type="button" data-testid="sample-view-detail" @click="lookup(String(sampleResult.receipt!['样本编号']))">
                打开办理详情 →
              </button>
            </div>
            <div v-if="candidateRows.length" class="table-scroll candidate-scroll">
              <table class="data-table mini">
                <thead>
                  <tr><th>校准凭据</th><th>有效窗</th><th>判定</th><th>不适用原因</th></tr>
                </thead>
                <tbody>
                  <tr v-for="c in candidateRows" :key="String(c['校准记录id'])">
                    <td>{{ c['校准凭据号'] || c['校准记录id'] }}</td>
                    <td class="nowrap">{{ c['有效窗'] }}</td>
                    <td><span class="tag" :class="c['适用'] ? 'tag-ok' : 'tag-bad'">{{ c['适用'] ? '适用' : '不适用' }}</span></td>
                    <td class="reason-cell">{{ c['不适用原因'] || '—' }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </article>

        <article class="dv-card">
          <h3>② 按同一编号查询已落库回执</h3>
          <form class="lookup-bar" @submit.prevent="lookup(lookupCode)">
            <input v-model="lookupCode" data-testid="do-lookup-input"
              placeholder="wq_17 / RCP-WQ17 / HD-WQ17 / RT-WQ17" />
            <button class="btn primary" type="submit" data-testid="do-lookup-btn" :disabled="loadingDetail">
              {{ loadingDetail ? '查询中…' : '查询 / 打开详情' }}
            </button>
          </form>
          <div class="quick-codes">
            <button class="link" type="button" data-testid="quick-wq17" @click="lookup('wq_17')">wq_17 场景</button>
            <button class="link" type="button" @click="lookup('RCP-WQ17')">RCP-WQ17</button>
            <button class="link" type="button" @click="lookup('HD-WQ17')">HD-WQ17</button>
          </div>
          <p v-if="lookupError" class="error-text" role="alert" data-testid="do-lookup-error">{{ lookupError }}</p>
        </article>
      </div>

      <div class="dv-col dv-right">
        <article v-if="detail" class="dv-card detail-card" data-testid="do-detail">
          <div class="detail-head">
            <h3>办理详情：{{ detail.code }}</h3>
            <span
              class="recon-badge"
              :class="detail.reconciliation?.consistent ? 'tag-ok' : 'tag-bad'"
              data-testid="do-reconcile-badge"
            >
              {{ detail.reconciliation?.consistent ? '✓ 回执 · 读数 · 校准三账一致' : '✗ 三账核对不一致' }}
            </span>
          </div>
          <p v-if="!detail.found" class="error-text">未找到该编号关联的样本/回执/判定/复测记录。</p>

          <ul class="check-list" data-testid="do-recon-checks">
            <li v-for="chk in detail.reconciliation?.checks ?? []" :key="chk['项']" :class="chk['通过'] ? 'check-pass' : 'check-fail'">
              <span class="check-icon">{{ chk['通过'] ? '✓' : '✗' }}</span>
              <span class="check-name">{{ chk['项'] }}</span>
              <span class="check-detail">{{ chk['说明'] }}</span>
            </li>
          </ul>

          <div class="trio-grid">
            <section class="trio-card">
              <h4>水质样本</h4>
              <dl v-if="detail.sample" class="kv">
                <dt>样本编号</dt><dd data-testid="detail-sample-no">{{ detail.sample['样本编号'] }}</dd>
                <dt>监测站点</dt><dd>{{ detail.sample['监测站点'] }}</dd>
                <dt>采样仪器</dt><dd><b>{{ detail.sample['仪器编号'] }}</b></dd>
                <dt>实际采样时间</dt><dd data-testid="detail-sample-time">{{ detail.sample['采样时间'] }}</dd>
                <dt>溶解氧读数</dt><dd data-testid="detail-sample-do">{{ detail.sample['溶解氧读数'] }}</dd>
                <dt>批次</dt><dd>{{ detail.sample['批次编号'] || '—' }}</dd>
                <dt>采样人</dt><dd>{{ detail.sample['采样人'] || '—' }}</dd>
              </dl>
              <p v-else class="muted">无样本记录</p>
            </section>

            <section class="trio-card receipt-card">
              <h4>溶氧采纳回执 <span class="lock-tag">落库 · 不可变</span></h4>
              <dl v-if="detail.receipt" class="kv">
                <dt>回执编号</dt><dd data-testid="detail-receipt-no"><b>{{ detail.receipt['回执编号'] }}</b></dd>
                <dt>状态</dt><dd><span class="tag tag-ok">{{ detail.receipt['状态'] }}</span></dd>
                <dt>签发时间</dt><dd>{{ detail.receipt['签发时间'] }}</dd>
                <dt>实际采用 DO</dt><dd data-testid="detail-receipt-do"><b>{{ detail.receipt['溶解氧读数'] }}</b></dd>
                <dt>低氧阈值</dt><dd>{{ detail.receipt['低氧阈值'] }}</dd>
                <dt>原校准凭据</dt><dd data-testid="detail-receipt-cal">{{ detail.receipt['校准凭据号'] }}（记录#{{ detail.receipt['校准记录id'] }}）</dd>
                <dt>核验结论</dt><dd class="kv-long">{{ detail.receipt['核验结论'] }}</dd>
              </dl>
              <p v-else class="muted">该样本尚未取得回执（核验拒绝或未核验）。</p>
            </section>

            <section class="trio-card cal-card">
              <h4>采用时的校准记录（回执冻结快照）</h4>
              <dl v-if="detail.receipt?.['校准快照']" class="kv">
                <dt>校准凭据号</dt><dd><b>{{ detail.receipt['校准快照']['校准凭据号'] }}</b></dd>
                <dt>仪器编号</dt><dd>{{ detail.receipt['校准快照']['仪器编号'] }}</dd>
                <dt>校准项目</dt><dd>{{ detail.receipt['校准快照']['校准项目'] }}</dd>
                <dt>标准值 / 实测值</dt><dd>{{ detail.receipt['校准快照']['标准值'] }} / {{ detail.receipt['校准快照']['实测值'] }}</dd>
                <dt>偏差分析</dt><dd class="kv-long">{{ detail.receipt['校准快照']['偏差分析'] }}</dd>
                <dt>校准人</dt><dd>{{ detail.receipt['校准快照']['校准人'] }}</dd>
                <dt>有效窗</dt><dd>{{ detail.receipt['校准快照']['生效时间'] }} ~ {{ detail.receipt['校准快照']['失效时间'] || '长期' }}</dd>
              </dl>
              <p v-else-if="detail.calibration" class="muted">
                {{ detail.calibration['校准凭据号'] }}（{{ detail.calibration['生效时间'] }} ~ {{ detail.calibration['失效时间'] || '长期' }}）
              </p>
              <p v-else class="muted">无原校准记录</p>
            </section>
          </div>

          <section v-if="detail.corrections?.length" class="corr-panel" data-testid="do-corrections">
            <h4>DO-3 追溯更正（独立更正链，不替换上方原凭据）</h4>
            <article v-for="c in detail.corrections" :key="String(c['id'])" class="corr-card">
              <div class="corr-head">
                <span class="tag tag-warn">{{ c['校准类型'] }}</span>
                <b>{{ c['校准凭据号'] }}</b>
                <span class="muted">{{ c['生效时间'] }}</span>
              </div>
              <p>{{ c['更正说明'] || c['偏差分析'] }}</p>
              <p class="muted">更正自：{{ c['更正自凭据号'] || c['更正自校准id'] || '—' }}；校准人：{{ c['校准人'] }}</p>
            </article>
            <p class="corr-rule">规则：原低氧结论与复测始终按回执冻结的 <b>{{ detail.receipt?.['校准凭据号'] }}</b> 办理，不得配到更正后的校准上。</p>
          </section>

          <section v-if="detail.case" class="work-panel" data-testid="do-case-panel">
            <div class="work-head">
              <h4>低氧判定单 {{ detail.case['判定单号'] }}</h4>
              <span class="tag" :class="detail.case['状态'] === '已办结' ? 'tag-ok' : 'tag-warn'" data-testid="do-case-status">
                {{ detail.case['状态'] }}
              </span>
            </div>
            <div class="kv-grid">
              <span><label>结论</label><b>{{ detail.case['判定结论'] }}</b>（阈值 {{ detail.case['低氧阈值'] }}，采用 {{ detail.case['采用溶氧读数'] }}）</span>
              <span><label>发出</label>{{ detail.case['发出人'] }} · {{ detail.case['发出入口'] }} · {{ detail.case['发出时间'] }}</span>
              <span><label>当前办理</label>{{ detail.case['当前办理人'] }} · {{ detail.case['当前入口'] }}</span>
              <span v-if="detail.case['状态'] === '已办结'" data-testid="do-case-winner">
                <label>本轮办结</label>
                <b class="winner-text">{{ detail.case['办结人'] }}（{{ detail.case['办结入口'] }}）</b>
                · {{ detail.case['办结时间'] }}
              </span>
            </div>

            <ol class="timeline">
              <li v-for="(ev, i) in detail.case['事件日志'] ?? []" :key="i">
                <span class="tl-time">{{ ev['时间'] }}</span>
                <span class="tl-action">{{ ev['动作'] }}</span>
                <span class="tl-who">{{ ev['操作人'] }} · {{ ev['入口'] }}</span>
                <span class="tl-desc">{{ ev['说明'] }}</span>
              </li>
            </ol>

            <div v-if="caseAction" class="dv-result" :class="caseAction.ok ? 'result-ok' : (caseAction.conflict ? 'result-conflict' : 'result-bad')" data-testid="do-case-action-result">
              <strong>{{ caseAction.ok ? '✅ 提交生效' : (caseAction.conflict ? '⛔ 入口冲突：本轮已由一方办完' : '⚠️ 提交未生效') }}</strong>
              <p>{{ caseAction.message }}</p>
              <p v-if="caseAction.winner" class="winner-line">
                胜出方：{{ caseAction.winner.person }}（{{ caseAction.winner.entry }}）@ {{ caseAction.winner.at }}
              </p>
            </div>

            <div v-if="detail.case['状态'] !== '已办结'" class="action-bar">
              <button class="btn" type="button" data-testid="do-case-claim" @click="claimCase">
                以当前入口（{{ entry === ENTRY_ORIGINAL ? '原班' : '接班' }}）接手办理
              </button>
              <button class="btn primary" type="button" data-testid="do-case-complete-original" @click="completeFrom(ENTRY_ORIGINAL)">
                从原班入口提交完成本轮
              </button>
              <button class="btn primary" type="button" data-testid="do-case-complete-successor" @click="completeFrom(ENTRY_SUCCESSOR)">
                从接班入口提交完成本轮
              </button>
            </div>
            <p v-else class="closed-note" data-testid="do-case-closed-note">
              本轮已办结：接班人按同一编号查询后，可见已由 <b>{{ detail.case['办结人'] }}</b>（{{ detail.case['办结入口'] }}）于 {{ detail.case['办结时间'] }} 办完。
            </p>
          </section>

          <section v-else-if="detail.receipt" class="work-panel">
            <div class="work-head"><h4>低氧判定</h4></div>
            <p class="muted">该回执尚未发出低氧判定，可凭回执发起。</p>
            <button class="btn primary" type="button" data-testid="do-case-issue" @click="issueFromReceipt">
              凭 {{ detail.receipt['回执编号'] }} 发出低氧判定（{{ entry === ENTRY_ORIGINAL ? '原班' : '接班' }}入口）
            </button>
          </section>

          <section v-if="detail.retest" class="work-panel retest-panel" data-testid="do-retest-panel">
            <div class="work-head">
              <h4>同批样本复测 {{ detail.retest['复测单号'] }}</h4>
              <span class="tag" :class="detail.retest['状态'] === '已完成' ? 'tag-ok' : 'tag-warn'" data-testid="do-retest-status">{{ detail.retest['状态'] }}</span>
            </div>
            <div class="kv-grid">
              <span><label>申请人 / 入口</label>{{ detail.retest['申请人'] }} · {{ detail.retest['申请入口'] }} · {{ detail.retest['申请时间'] }}</span>
              <span><label>复测责任方</label><b data-testid="do-retest-owner">{{ detail.retest['责任方'] }}</b>；执行人 {{ detail.retest['复测负责人'] }}</span>
              <span><label>办理凭据</label>回执 {{ detail.retest['回执编号'] }} ＋ 原校准 <b data-testid="do-retest-cal">{{ detail.retest['原校准凭据号'] }}</b></span>
              <span v-if="detail.retest['复测读数']"><label>复测读数</label>{{ detail.retest['复测读数'] }}（{{ detail.retest['完成时间'] }}）</span>
            </div>
            <ol class="timeline">
              <li v-for="(ev, i) in detail.retest['事件日志'] ?? []" :key="i">
                <span class="tl-time">{{ ev['时间'] }}</span>
                <span class="tl-action">{{ ev['动作'] }}</span>
                <span class="tl-who">{{ ev['操作人'] }} · {{ ev['入口'] }}</span>
                <span class="tl-desc">{{ ev['说明'] }}</span>
              </li>
            </ol>
            <p v-if="retestActionMsg" class="dv-result result-ok" data-testid="do-retest-result">{{ retestActionMsg }}</p>
            <div v-if="['已申请', '已受理', '复测中'].includes(String(detail.retest['状态']))" class="action-bar">
              <button class="btn" type="button" data-testid="do-retest-apply" @click="applyRetest">按原回执再次登记复测</button>
              <button class="btn" type="button" data-testid="do-retest-accept" @click="retestTransition('受理复测')">受理复测</button>
              <input v-model="retestReading" class="retest-reading" data-testid="do-retest-reading" placeholder="复测 DO 读数" />
              <button class="btn primary" type="button" data-testid="do-retest-complete" @click="retestTransition('完成复测')">完成复测</button>
            </div>
          </section>
        </article>

        <article v-else class="dv-card dv-empty">
          <h3>办理详情</h3>
          <p>输入 <b>wq_17</b> 或点击下方清单行，即可打开办理详情：回执、实际采用的溶氧读数与校准记录三账对齐，并可分别从原班 / 接班入口提交办结。</p>
        </article>
      </div>
    </div>

    <section class="dv-card">
      <h3>已落库溶氧采纳回执（点击行打开详情）</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>回执编号</th><th>样本</th><th>站点</th><th>仪器</th><th>采样时间</th><th>采用 DO</th><th>校准凭据</th><th>签发时间</th><th></th></tr>
          </thead>
          <tbody>
            <tr v-for="rc in receipts" :key="String(rc['id'])" class="clickable-row" :data-testid="`receipt-row-${rc['样本编号']}`" @click="lookup(String(rc['样本编号']))">
              <td><b>{{ rc['回执编号'] }}</b></td>
              <td>{{ rc['样本编号'] }}</td>
              <td>{{ rc['监测站点'] }}</td>
              <td>{{ rc['仪器编号'] }}</td>
              <td class="nowrap">{{ rc['采样时间'] }}</td>
              <td>{{ rc['溶解氧读数'] }}</td>
              <td>{{ rc['校准凭据号'] }}</td>
              <td class="nowrap">{{ rc['签发时间'] }}</td>
              <td><button class="link" type="button">打开</button></td>
            </tr>
            <tr v-if="!receipts.length"><td colspan="9" class="empty-state">暂无回执</td></tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="dv-card">
      <h3>低氧判定办理单（双入口仲裁）</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>判定单号</th><th>样本</th><th>回执</th><th>结论</th><th>状态</th><th>发出人 / 入口</th><th>办结人 / 入口 / 时间</th><th></th></tr>
          </thead>
          <tbody>
            <tr v-for="c in cases" :key="String(c['id'])" :data-testid="`case-row-${c['判定单号']}`">
              <td><b>{{ c['判定单号'] }}</b></td>
              <td>{{ c['样本编号'] }}</td>
              <td>{{ c['回执编号'] }}</td>
              <td>{{ c['判定结论'] }}（{{ c['采用溶氧读数'] }}）</td>
              <td><span class="tag" :class="c['状态'] === '已办结' ? 'tag-ok' : 'tag-warn'">{{ c['状态'] }}</span></td>
              <td>{{ c['发出人'] }}<br /><span class="muted">{{ c['发出入口'] }} · {{ c['发出时间'] }}</span></td>
              <td v-if="c['状态'] === '已办结'">
                {{ c['办结人'] }}<br /><span class="muted">{{ c['办结入口'] }} · {{ c['办结时间'] }}</span>
              </td>
              <td v-else><span class="muted">待办结（当前：{{ c['当前办理人'] }}）</span></td>
              <td><button class="link" type="button" :data-testid="`case-open-${c['判定单号']}`" @click="lookup(String(c['判定单号']))">打开详情</button></td>
            </tr>
            <tr v-if="!cases.length"><td colspan="8" class="empty-state">暂无低氧判定单</td></tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="dv-card">
      <h3>复测申请（与低氧判定共用原回执凭据）</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>复测单号</th><th>样本 / 批次</th><th>状态</th><th>责任方</th><th>申请人 / 入口</th><th>原校准凭据</th><th>复测读数</th><th></th></tr>
          </thead>
          <tbody>
            <tr v-for="r in retests" :key="String(r['id'])" :data-testid="`retest-row-${r['复测单号']}`">
              <td><b>{{ r['复测单号'] }}</b></td>
              <td>{{ r['样本编号'] }}<br /><span class="muted">{{ r['批次编号'] }}</span></td>
              <td><span class="tag" :class="r['状态'] === '已完成' ? 'tag-ok' : 'tag-warn'">{{ r['状态'] }}</span></td>
              <td>{{ r['责任方'] }}<br /><span class="muted">{{ r['复测负责人'] }}</span></td>
              <td>{{ r['申请人'] }}<br /><span class="muted">{{ r['申请入口'] }} · {{ r['申请时间'] }}</span></td>
              <td>{{ r['原校准凭据号'] }}</td>
              <td>{{ r['复测读数'] || '—' }}</td>
              <td><button class="link" type="button" @click="lookup(String(r['复测单号']))">打开详情</button></td>
            </tr>
            <tr v-if="!retests.length"><td colspan="8" class="empty-state">暂无复测申请</td></tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="dv-card">
      <h3>同站 DO 仪器校准时间窗（适用性看实际采样时间，跨仪器不借用）</h3>
      <div class="instrument-grid" data-testid="do-instrument-grid">
        <article v-for="ins in instruments" :key="ins.equipment_id" class="instrument-card" :data-testid="`instrument-${ins.equipment_id}`">
          <div class="inst-head">
            <b>{{ ins.equipment_id }}</b>
            <span class="tag tag-ok">{{ ins.status }}</span>
            <span class="muted">{{ ins.equipment_type }} · {{ ins.station }}</span>
          </div>
          <ul class="cal-list">
            <li v-for="c in ins.calibrations" :key="String(c.id)" :class="{ 'cal-future': String(c['校准凭据号']).includes('1000'), 'cal-correction': c['校准类型'] === '追溯更正' }">
              <div class="cal-line1">
                <span class="tag" :class="c['校准类型'] === '追溯更正' ? 'tag-warn' : (c.passed ? 'tag-ok' : 'tag-bad')">{{ c['校准类型'] || '常规校准' }}</span>
                <b>{{ c['校准凭据号'] || c.id }}</b>
                <span class="muted">{{ c.status }}</span>
              </div>
              <div class="cal-window">有效窗：{{ c['window_text'] }}</div>
              <div class="cal-project">{{ c['校准项目'] }} · {{ c['校准人'] }}</div>
            </li>
          </ul>
        </article>
      </div>
    </section>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  doApi,
  ENTRY_OPERATOR,
  ENTRY_ORIGINAL,
  ENTRY_SUCCESSOR,
  type ActionResult,
  type DoDetail,
  type Row,
} from '@/api/do-verify'

const ENTRY_KEY = 'do-verify-entry'
const entry = ref<string>(localStorage.getItem(ENTRY_KEY) || ENTRY_SUCCESSOR)
const busy = ref(false)

const board = ref<Row | null>(null)
const stations = ref<Row[]>([])
const instruments = ref<Row[]>([])
const receipts = ref<Row[]>([])
const cases = ref<Row[]>([])
const retests = ref<Row[]>([])

const detail = ref<DoDetail | null>(null)
const lookupCode = ref('wq_17')
const lookupError = ref('')
const loadingDetail = ref(false)

const sampleForm = ref({
  sampleNo: '',
  station: '黄海监测站A1',
  instrument: 'DO-3',
  sampleTime: '2026-12-03T08:00',
  doValue: '3.60mg/L',
  operator: '陆澄',
})
const submittingSample = ref(false)
const sampleResult = ref<ActionResult | null>(null)

const caseAction = ref<ActionResult | null>(null)
const retestActionMsg = ref('')
const retestReading = ref('3.05mg/L')

const candidateRows = computed<Row[]>(() => {
  const rows = sampleResult.value?.verification?.['候选校准']
  return Array.isArray(rows) ? (rows as Row[]) : []
})

const instrumentHint = computed(() => {
  const ins = instruments.value.find((item) => item.equipment_id === sampleForm.value.instrument)
  if (!ins) return ''
  const windows = (ins.calibrations as Row[])
    .map((c) => `${c['校准凭据号'] || c.id}（${c['window_text']}，${c['status']}${c['校准类型'] === '追溯更正' ? '，追溯更正' : ''}）`)
    .join('；')
  return `${ins.equipment_id} 的校准时间窗：${windows}。核验时以样本实际采样时刻是否落在窗内为准。`
})

function errMessage(error: unknown): string {
  return error instanceof Error ? error.message : '请求失败'
}

function setEntry(next: string) {
  entry.value = next
  localStorage.setItem(ENTRY_KEY, next)
}

async function reloadAll() {
  const [b, ins, rc, cs, rt, st] = await Promise.all([
    doApi.board(),
    doApi.instruments(),
    doApi.receipts(),
    doApi.cases(),
    doApi.retests(),
    doApi.stations().catch(() => ({ items: [] as Row[] })),
  ])
  board.value = b
  instruments.value = ins.items
  receipts.value = rc.items
  cases.value = cs.items
  retests.value = rt.items
  stations.value = st.items
}

async function lookup(code: string) {
  const target = code.trim()
  if (!target) return
  lookupCode.value = target
  lookupError.value = ''
  loadingDetail.value = true
  caseAction.value = null
  try {
    detail.value = await doApi.detail(target)
  } catch (error) {
    detail.value = null
    lookupError.value = errMessage(error)
  } finally {
    loadingDetail.value = false
  }
}

async function submitSample() {
  submittingSample.value = true
  sampleResult.value = null
  try {
    const values: Record<string, string> = {
      样本编号: sampleForm.value.sampleNo.trim(),
      监测站点: sampleForm.value.station.trim(),
      仪器编号: sampleForm.value.instrument,
      采样时间: sampleForm.value.sampleTime.replace('T', ' '),
      溶解氧读数: sampleForm.value.doValue.trim(),
      采样人: sampleForm.value.operator.trim(),
      分析人: sampleForm.value.operator.trim(),
    }
    const registered = await doApi.registerSample(values)
    if (!registered.ok) {
      sampleResult.value = registered
      return
    }
    const sampleNo = String(registered.entry?.['样本编号'] ?? sampleForm.value.sampleNo.trim())
    const verified = await doApi.verifySample(sampleNo, '秦精度')
    sampleResult.value = verified
    await reloadAll()
    if (verified.ok && verified.receipt) {
      await lookup(String(verified.receipt['样本编号']))
    }
  } catch (error) {
    sampleResult.value = { ok: false, message: errMessage(error) }
  } finally {
    submittingSample.value = false
  }
}

async function completeFrom(entryValue: string) {
  const current = detail.value?.case
  if (!current) return
  const caseNo = String(current['判定单号'])
  const result = await doApi.completeCase(caseNo, {
    operator: ENTRY_OPERATOR[entryValue] ?? entryValue,
    entry: entryValue,
    remark: `前端${entryValue}提交：按原溶氧采纳回执确认低氧结论`,
  })
  await reloadAll()
  await lookup(detail.value?.code ?? caseNo)
  caseAction.value = result
}

async function claimCase() {
  const current = detail.value?.case
  if (!current) return
  const caseNo = String(current['判定单号'])
  const result = await doApi.claimCase(caseNo, {
    operator: ENTRY_OPERATOR[entry.value] ?? entry.value,
    entry: entry.value,
  })
  await reloadAll()
  await lookup(detail.value?.code ?? caseNo)
  caseAction.value = result
}

async function issueFromReceipt() {
  const current = detail.value?.receipt
  if (!current) return
  const result = await doApi.issueCase({
    receipt_no: String(current['回执编号']),
    operator: ENTRY_OPERATOR[entry.value] ?? entry.value,
    entry: entry.value,
  })
  await reloadAll()
  await lookup(detail.value?.code ?? String(current['回执编号']))
  caseAction.value = result
}

async function applyRetest() {
  const current = detail.value
  if (!current?.sample_no) return
  const result = await doApi.applyRetest({
    sample_no: current.sample_no,
    entry: entry.value,
    applicant: ENTRY_OPERATOR[entry.value] ?? entry.value,
  })
  retestActionMsg.value = result.message
  await reloadAll()
  await lookup(current.code)
}

async function retestTransition(action: string) {
  const current = detail.value?.retest
  if (!current) return
  const payload: Record<string, string> = { action, operator: '何复测（水质复测组）' }
  if (action === '完成复测') payload.reading = retestReading.value
  const result = await doApi.retestAction(String(current['复测单号']), payload)
  retestActionMsg.value = result.message
  await reloadAll()
  await lookup(detail.value?.code ?? String(current['复测单号']))
}

async function resetScenario() {
  busy.value = true
  try {
    await doApi.reset()
    sampleResult.value = null
    caseAction.value = null
    retestActionMsg.value = ''
    await reloadAll()
    lookupCode.value = 'wq_17'
    await lookup('wq_17')
  } catch (error) {
    lookupError.value = errMessage(error)
  } finally {
    busy.value = false
  }
}

onMounted(async () => {
  try {
    await reloadAll()
  } catch (error) {
    lookupError.value = errMessage(error)
  }
  await lookup('wq_17')
})
</script>

<style scoped>
.dv-head-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.entry-switch {
  display: inline-flex;
  border: 1px solid var(--border);
  border-radius: 8px;
  overflow: hidden;
  background: #fff;
}
.entry-btn {
  border: none;
  background: #fff;
  padding: 8px 14px;
  font-size: 13px;
  cursor: pointer;
  color: var(--muted);
  min-height: 40px;
}
.entry-btn.active {
  background: #175849;
  color: #fff;
  font-weight: 700;
}
.warn { color: #b45309; }
.stat-value.ok { color: #15803d; }
.dv-grid {
  display: grid;
  grid-template-columns: minmax(360px, 460px) 1fr;
  gap: 16px;
  align-items: start;
  margin: 16px 0;
}
.dv-col { display: flex; flex-direction: column; gap: 16px; min-width: 0; }
.dv-card {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 16px 18px;
  margin-bottom: 16px;
}
.dv-grid .dv-card { margin-bottom: 0; }
.dv-card h3 {
  margin: 0 0 12px;
  font-size: 16px;
  color: #163e32;
  border-left: 4px solid #708c70;
  padding-left: 10px;
}
.dv-card h4 { margin: 0 0 8px; font-size: 14px; color: #344e40; }
.dv-form { display: grid; grid-template-columns: 1fr 1fr; gap: 10px 12px; }
.dv-field { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--muted); }
.dv-field span em { font-style: normal; color: #94a3b8; }
.dv-field input,
.dv-field select,
.lookup-bar input,
.retest-reading {
  border: 1px solid #9eafa4;
  border-radius: 6px;
  padding: 8px 10px;
  font: inherit;
  font-size: 13px;
  background: #fff;
  color: #192e27;
  width: 100%;
}
.dv-submit { grid-column: 1 / -1; margin-top: 2px; }
.dv-hint {
  margin: 10px 0 0;
  font-size: 12px;
  color: #50665e;
  background: #eef4ef;
  border-radius: 6px;
  padding: 8px 10px;
  line-height: 1.6;
}
.lookup-bar { display: flex; gap: 8px; }
.lookup-bar input { flex: 1; }
.quick-codes { display: flex; gap: 14px; margin-top: 8px; flex-wrap: wrap; }
.dv-empty p { color: var(--muted); font-size: 13px; line-height: 1.8; }

.dv-result {
  margin-top: 12px;
  border-radius: 8px;
  padding: 10px 12px;
  font-size: 13px;
  line-height: 1.7;
  border: 1px solid;
}
.dv-result strong { display: block; margin-bottom: 4px; }
.result-ok { background: #ecfdf3; border-color: #86efac; color: #14532d; }
.result-bad { background: #fef2f2; border-color: #fca5a5; color: #7f1d1d; }
.result-conflict { background: #fffbeb; border-color: #fcd34d; color: #78350f; }
.rc-mini { display: flex; flex-wrap: wrap; gap: 6px 16px; align-items: center; margin-top: 6px; font-size: 12px; }
.candidate-scroll { margin-top: 8px; max-height: 260px; }
.data-table.mini { font-size: 12px; }
.nowrap { white-space: nowrap; }
.reason-cell { min-width: 220px; color: #7f1d1d; }

.detail-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }
.recon-badge { font-size: 12px; padding: 4px 10px; border-radius: 999px; font-weight: 700; white-space: nowrap; }
.tag { display: inline-block; font-size: 11px; padding: 2px 8px; border-radius: 999px; background: #e6ede7; color: #344e40; white-space: nowrap; }
.tag-ok { background: #dcfce7; color: #166534; }
.tag-bad { background: #fee2e2; color: #991b1b; }
.tag-warn { background: #fef3c7; color: #92400e; }

.check-list { list-style: none; margin: 12px 0; padding: 0; display: flex; flex-direction: column; gap: 6px; }
.check-list li {
  display: grid;
  grid-template-columns: 22px 170px 1fr;
  gap: 8px;
  align-items: baseline;
  font-size: 12.5px;
  background: #f7faf8;
  border: 1px solid #e2ebe5;
  border-radius: 8px;
  padding: 7px 10px;
}
.check-icon { font-weight: 800; }
.check-pass .check-icon { color: #16a34a; }
.check-fail { background: #fef2f2 !important; border-color: #fecaca !important; }
.check-fail .check-icon { color: #dc2626; }
.check-name { font-weight: 700; color: #344e40; }
.check-detail { color: #50665e; line-height: 1.5; }

.trio-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin: 12px 0; }
.trio-card { border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px; background: #fbfdfb; min-width: 0; }
.trio-card.receipt-card { border-color: #9cc7a8; background: #f3faf5; }
.trio-card.cal-card { border-color: #c9d6cf; }
.lock-tag { font-size: 10px; background: #175849; color: #fff; border-radius: 4px; padding: 1px 6px; font-weight: 400; }
.kv { display: grid; grid-template-columns: 86px 1fr; gap: 4px 8px; margin: 0; font-size: 12px; }
.kv dt { color: var(--muted); }
.kv dd { margin: 0; color: #192e27; word-break: break-word; }
.kv-long { grid-column: 2; line-height: 1.6; }
.muted { color: var(--muted); font-size: 12px; }

.corr-panel { border: 1px dashed #d97706; background: #fffbeb; border-radius: 10px; padding: 10px 12px; margin: 12px 0; }
.corr-card { background: #fff; border: 1px solid #fde68a; border-radius: 8px; padding: 8px 10px; margin: 8px 0; font-size: 12.5px; }
.corr-head { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.corr-card p { margin: 6px 0 0; line-height: 1.6; }
.corr-rule { font-size: 12px; color: #92400e; margin: 8px 0 0; }

.work-panel { border-top: 1px solid var(--border); padding-top: 12px; margin-top: 12px; }
.work-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }
.kv-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px 16px; margin: 10px 0; font-size: 12.5px; }
.kv-grid label { display: block; color: var(--muted); font-size: 11px; margin-bottom: 2px; }
.winner-text { color: #166534; }
.winner-line { margin: 6px 0 0; font-weight: 700; }
.timeline { list-style: none; margin: 10px 0; padding: 0; border-left: 2px solid #cdd8d1; }
.timeline li { display: grid; grid-template-columns: 132px 96px 1fr; gap: 2px 10px; padding: 6px 0 6px 12px; font-size: 12px; position: relative; }
.timeline li::before { content: ''; position: absolute; left: -5px; top: 12px; width: 8px; height: 8px; border-radius: 50%; background: #708c70; }
.tl-time { color: var(--muted); font-family: 'IBM Plex Mono', monospace; }
.tl-action { font-weight: 700; color: #163e32; }
.tl-who { grid-column: 2; color: #50665e; }
.tl-desc { grid-column: 2 / -1; color: #3f574c; line-height: 1.6; }
.action-bar { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-top: 10px; }
.retest-reading { width: 150px; }
.closed-note { background: #ecfdf3; border: 1px solid #86efac; color: #14532d; border-radius: 8px; padding: 10px 12px; font-size: 13px; line-height: 1.7; }

.clickable-row { cursor: pointer; }
.clickable-row:hover { background: #f1f6f2; }
.instrument-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 12px; }
.instrument-card { border: 1px solid var(--border); border-radius: 10px; padding: 12px; background: #fbfdfb; }
.inst-head { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-bottom: 8px; }
.cal-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
.cal-list li { border: 1px solid #e2ebe5; border-radius: 8px; padding: 8px 10px; background: #fff; font-size: 12px; }
.cal-list li.cal-future { border-color: #f59e0b; background: #fffdf5; }
.cal-list li.cal-correction { border-color: #d97706; background: #fffbeb; }
.cal-line1 { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.cal-window { margin-top: 4px; color: #344e40; font-family: 'IBM Plex Mono', monospace; font-size: 11.5px; }
.cal-project { color: var(--muted); margin-top: 2px; }

@media (max-width: 1100px) {
  .dv-grid { grid-template-columns: 1fr; }
  .trio-grid { grid-template-columns: 1fr; }
  .kv-grid { grid-template-columns: 1fr; }
}
@media (max-width: 720px) {
  .dv-form { grid-template-columns: 1fr; }
  .check-list li { grid-template-columns: 22px 1fr; }
  .check-detail { grid-column: 2; }
  .timeline li { grid-template-columns: 1fr; }
  .tl-who, .tl-desc { grid-column: 1; }
}
</style>
