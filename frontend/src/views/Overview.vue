<template>
  <section class="page">
    <header class="page-head">
      <div>
        <h2>运营概览</h2>
        <p class="page-desc">海洋环境监测数据分析系统综合看板，汇总各业务模块的关键指标与跨模块数据链路。</p>
      </div>
    </header>

    <!-- 加载/错误状态 -->
    <p v-if="state === 'error'" role="alert">概览暂时无法读取。 <button class="btn" @click="reload">重试</button></p>
    <p v-else-if="state === 'loading'" role="status">正在读取概览数据…</p>

    <!-- 总览卡片 -->
    <div v-if="state === 'ready'" class="stat-row">
      <article v-for="card in cards" :key="card.label" class="stat-card">
        <span class="stat-label">{{ card.label }}</span>
        <strong class="stat-value">{{ card.value }}</strong>
      </article>
    </div>

    <!-- 海洋数据看板 -->
    <div v-if="dashboard" class="ocean-dashboard">
      <h3 class="dash-title">海洋监测综合看板</h3>
      <div class="dash-grid">
        <article class="dash-card">
          <span class="dash-card-label">监测站点</span>
          <strong class="dash-card-value">{{ dashboard.stations }}</strong>
          <span class="dash-card-sub">运行中: {{ dashboard.active_stations }}</span>
        </article>
        <article class="dash-card">
          <span class="dash-card-label">数据总量</span>
          <strong class="dash-card-value">{{ dashboard.total_records }}</strong>
          <span class="dash-card-sub">{{ dashboard.modules }}个模块</span>
        </article>
        <article class="dash-card" :class="dashboard.red_tide_active > 0 ? 'dash-warn' : ''">
          <span class="dash-card-label">活跃赤潮预警</span>
          <strong class="dash-card-value">{{ dashboard.red_tide_active }}</strong>
          <span class="dash-card-sub">{{ dashboard.red_tide_active > 0 ? '需关注' : '正常' }}</span>
        </article>
        <article class="dash-card">
          <span class="dash-card-label">部署设备</span>
          <strong class="dash-card-value">{{ dashboard.deployed_equipment }}</strong>
          <span class="dash-card-sub">已发布报告: {{ dashboard.published_assessments }}</span>
        </article>
        <article class="dash-card">
          <span class="dash-card-label">活跃航次</span>
          <strong class="dash-card-value">{{ dashboard.active_voyages }}</strong>
          <span class="dash-card-sub">数据链路: {{ Object.values(dashboard.data_chains || {}).filter(Boolean).length }}/7</span>
        </article>
      </div>
    </div>

    <!-- 数据链路健康图 -->
    <div v-if="chainHealth" class="chain-health-panel">
      <h3 class="dash-title">跨模块数据链路</h3>
      <div class="chain-grid">
        <div v-for="(chain, key) in chainHealth" :key="String(key)" class="chain-item" :class="chain.ok ? 'chain-ok' : 'chain-warn'">
          <span class="chain-key">{{ chain.label }}</span>
          <span class="chain-desc">{{ chain.desc }}</span>
          <span class="chain-status">{{ chain.count }}条数据</span>
        </div>
      </div>
    </div>

    <!-- 异常检测面板 -->
    <div v-if="outlierData" class="outlier-panel">
      <h3 class="dash-title">异常检测 <span :class="outlierData.system_status === '正常' ? 'badge-ok' : 'badge-warn'">{{ outlierData.system_status }}</span></h3>
      <div class="outlier-grid">
        <article v-for="(detail, modKey) in outlierData.module_details" :key="String(modKey)" class="outlier-card">
          <span class="outlier-name">{{ modKey }}</span>
          <span>总量: {{ detail.total }} | 异常: <strong :class="detail.abnormal > 0 ? 'text-warn' : ''">{{ detail.abnormal }}</strong></span>
          <span>待处理: {{ detail.pending }} | 异常率: {{ detail.anomaly_rate }}</span>
        </article>
      </div>
    </div>

    <!-- 模块汇总表 -->
    <div v-if="state === 'ready'" class="table-scroll"><table class="data-table">
      <thead>
        <tr><th>业务模块</th><th>记录总数</th><th>待处理</th><th>异常量</th><th>跨模块关联</th></tr>
      </thead>
      <tbody>
        <tr v-for="row in moduleRows" :key="row.name">
          <td>{{ row.name }}</td>
          <td>{{ row.created }}</td>
          <td>{{ row.pending }}</td>
          <td :class="row.abnormal > 0 ? 'text-warn' : ''">{{ row.abnormal }}</td>
          <td>
            <span class="cross-tag" v-for="mod in relatedModules(row)" :key="String(mod)">{{ mod }}</span>
            <span v-if="!relatedModules(row).length">—</span>
          </td>
        </tr>
      </tbody>
    </table></div>

    <!-- 系统信息 -->
    <footer v-if="dashboard" class="system-footer">
      <span>{{ dashboard.system }} v{{ dashboard.version }}</span>
      <span>数据生成时间: {{ dashboard.generated_at }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { fetchJson } from '@/api/client'
import type {
  DashboardData, OutlierData,
} from '@/data/types'

type Overview = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}

const cards = ref<Overview['cards']>([])
const moduleRows = ref<Overview['modules']>([])
const dashboard = ref<DashboardData | null>(null)
const outlierData = ref<OutlierData | null>(null)

const state = ref<'loading' | 'ready' | 'error'>('loading')

const dependencyMap: Record<string, string[]> = {
  'station_register': ['水质监测', '营养盐', '海流', '海气', '设备'],
  'water_quality': ['站点登记', '赤潮预警', '营养盐'],
  'nutrient_monitor': ['水质监测', '赤潮预警', '评价报告'],
  'red_tide_alert': ['水质监测', '营养盐'],
  'plankton_survey': ['底栖生物', '沉积物', '多样性'],
  'benthos_survey': ['浮游生物', '多样性', '栖息地'],
  'sediment_analysis': ['浮游生物', '底栖生物'],
  'biodiversity_index': ['评价报告', '浮游', '底栖'],
  'assessment_report': ['多样性', '污染源'],
  'pollution_source': ['水质', '营养盐', '评价报告'],
  'habitat_map': ['浮游', '底栖', '沉积物'],
  'equipment_deploy': ['数据校准', '水质'],
  'data_calibration': ['设备部署'],
  'current_measure': ['模型模拟', '海气观测'],
  'meteorological_obs': ['模型模拟', '海流测量'],
  'model_simulation': ['海流', '海气'],
  'research_voyage': ['协作单位', '各调查模块'],
  'cooperation_unit': ['调查航次'],
}

function relatedModules(row: { name: string }): string[] {
  return dependencyMap[row.name] || []
}

const chainHealth = computed(() => {
  if (!dashboard.value || !moduleRows.value.length) return null
  const moduleMap: Record<string, number> = {}
  for (const m of moduleRows.value) {
    moduleMap[m.name] = m.created
  }
  return {
    station_redtide: {
      label: '站点→赤潮',
      desc: '站点登记→水质→营养盐→赤潮预警',
      ok: moduleMap['station_register'] > 0 && moduleMap['water_quality'] > 0,
      count: moduleMap['station_register'] + moduleMap['water_quality'] + moduleMap['red_tide_alert'],
    },
    hydro_model: {
      label: '水动力→模型',
      desc: '海流→海气→模型模拟',
      ok: moduleMap['current_measure'] > 0 && moduleMap['meteorological_obs'] > 0,
      count: moduleMap['current_measure'] + moduleMap['meteorological_obs'] + moduleMap['model_simulation'],
    },
    bio_report: {
      label: '生物→报告',
      desc: '浮游+底栖+沉积物→多样性→评价报告',
      ok: moduleMap['plankton_survey'] > 0 && moduleMap['benthos_survey'] > 0,
      count: moduleMap['plankton_survey'] + moduleMap['benthos_survey'] + moduleMap['assessment_report'],
    },
    pollution_chain: {
      label: '污染→评价',
      desc: '污染源→水质/营养盐→评价报告',
      ok: moduleMap['pollution_source'] > 0,
      count: moduleMap['pollution_source'] + moduleMap['assessment_report'],
    },
    equipment_chain: {
      label: '设备→校准',
      desc: '设备部署→监测→数据校准',
      ok: moduleMap['equipment_deploy'] > 0 && moduleMap['data_calibration'] > 0,
      count: moduleMap['equipment_deploy'] + moduleMap['data_calibration'],
    },
    voyage_chain: {
      label: '航次→协作',
      desc: '调查航次→各调查→协作单位',
      ok: moduleMap['research_voyage'] > 0 && moduleMap['cooperation_unit'] > 0,
      count: moduleMap['research_voyage'] + moduleMap['cooperation_unit'],
    },
    habitat_chain: {
      label: '栖息地制图',
      desc: '栖息地基于各调查数据绘制',
      ok: moduleMap['habitat_map'] > 0,
      count: moduleMap['habitat_map'],
    },
  }
})

async function reload() {
  state.value = 'loading'
  try {
    const payload = await fetchJson<Overview>('/api/overview')
    cards.value = payload.cards
    moduleRows.value = payload.modules
    try {
      dashboard.value = await fetchJson<DashboardData>('/api/analysis/dashboard')
    } catch { /* 可选数据 */ }
    try {
      outlierData.value = await fetchJson<OutlierData>('/api/analysis/outlier-detection')
    } catch { /* 可选数据 */ }
    state.value = 'ready'
  } catch {
    state.value = 'error'
  }
}

onMounted(reload)
</script>

<style scoped>
.ocean-dashboard {
  background: linear-gradient(135deg, #e8f4fd 0%, #f0f8ff 100%);
  border: 1px solid #bdd7ee;
  border-radius: 8px;
  padding: 16px;
  margin-bottom: 16px;
}
.dash-title {
  margin: 0 0 12px;
  font-size: 15px;
  color: #1a5276;
  border-bottom: 2px solid #3498db;
  padding-bottom: 6px;
}
.dash-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 10px;
}
.dash-card {
  background: #fff;
  border-radius: 6px;
  padding: 12px;
  border-left: 3px solid #3498db;
}
.dash-card.dash-warn { border-left-color: #e74c3c; background: #fef5f5; }
.dash-card-label { font-size: 12px; color: #666; display: block; }
.dash-card-value { font-size: 28px; font-weight: 700; color: #1a5276; display: block; margin: 4px 0; }
.dash-card-sub { font-size: 11px; color: #888; }
.chain-health-panel, .outlier-panel {
  background: #fff;
  border: 1px solid #d5e8d4;
  border-radius: 8px;
  padding: 16px;
  margin-bottom: 16px;
}
.chain-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 8px;
}
.chain-item {
  padding: 8px 10px;
  border-radius: 4px;
  font-size: 12px;
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}
.chain-ok { background: #e8f8f0; border: 1px solid #a9dfbf; }
.chain-warn { background: #fef9e7; border: 1px solid #f9e79f; }
.chain-key { font-weight: 700; color: #1a5276; }
.chain-desc { color: #666; font-size: 11px; }
.chain-status { font-size: 11px; color: #888; margin-left: auto; }
.badge-ok { background: #d5f5e3; color: #27ae60; padding: 2px 8px; border-radius: 4px; font-size: 12px; }
.badge-warn { background: #fde8e8; color: #c0392b; padding: 2px 8px; border-radius: 4px; font-size: 12px; }
.outlier-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 6px;
}
.outlier-card {
  background: #f9f9f9;
  border-radius: 4px;
  padding: 8px;
  font-size: 11px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  border: 1px solid #eee;
}
.outlier-name { font-weight: 600; color: #333; }
.text-warn { color: #e74c3c; font-weight: 700; }
.cross-tag {
  display: inline-block;
  background: #e8f4fd;
  color: #2980b9;
  font-size: 10px;
  padding: 1px 5px;
  margin: 1px 2px;
  border-radius: 3px;
}
.system-footer {
  display: flex;
  justify-content: space-between;
  color: #999;
  font-size: 11px;
  padding: 8px 0;
  border-top: 1px solid #eee;
  margin-top: 12px;
}
</style>