<template>
  <div class="page-container topology-page ui-workbench" :class="{ fullscreen: fullscreen }">
    <PageHeader title="应用拓扑" icon="Share" accent="var(--color-primary)">
      <template #actions>
        <el-select
          v-model="selectedAppId"
          placeholder="选择应用"
          clearable
          filterable
          class="app-select"
          @change="onAppChange"
        >
          <el-option v-for="app in applications" :key="app.id" :label="`${app.name} (${app.code})`" :value="app.id" />
        </el-select>
        <el-button v-if="selectedAppId" @click="router.push({path:'/applications/environments',query:{application_id:selectedAppId}})">应用环境</el-button><el-button v-if="selectedAppId" @click="router.push({path:'/applications/architecture',query:{app_id:selectedAppId}})">资源归属</el-button><el-button :icon="Refresh" :loading="loading" :disabled="!selectedAppId" @click="loadTopology">刷新</el-button>
        <el-button :icon="FullScreen" :disabled="!topology" @click="fullscreen = !fullscreen">
          {{ fullscreen ? '退出全屏' : '全屏' }}
        </el-button>
      </template>
    </PageHeader>
    <QueryFeedback :state="pageQueryState" />

    <template v-if="!selectedAppId">
      <el-empty :description="pageQueryState.error ? '数据读取失败，请重新读取' : (&quot;请选择应用查看真实拓扑&quot;)" />
    </template>

    <template v-else>
      <div class="topology-toolbar">
        <el-input
          v-model="nodeKeyword"
          placeholder="搜索节点"
          :prefix-icon="Search"
          clearable
          class="node-search"
        />
        <el-select v-model="selectedEnvId" placeholder="环境" clearable class="env-filter">
          <el-option v-for="env in topology?.environments || []" :key="env.id" :label="env.name" :value="env.id" />
        </el-select>
        <el-slider v-model="zoom" :min="70" :max="130" :step="5" class="zoom-slider" aria-label="拓扑缩放" />
        <div class="topology-view-switch" role="group" aria-label="拓扑视图">
          <el-button :type="viewMode === '2d' ? 'primary' : 'default'" :aria-pressed="viewMode === '2d'" @click="viewMode = '2d'">二维视图</el-button>
          <el-button :type="viewMode === '3d' ? 'primary' : 'default'" :aria-pressed="viewMode === '3d'" @click="viewMode = '3d'">三维视图</el-button>
        </div>
      </div>

      <div class="stats-grid">
        <div class="stat-card">
          <span class="stat-label">环境</span>
          <span class="stat-value">{{ topology?.stats?.environments || 0 }}</span>
        </div>
        <div class="stat-card">
          <span class="stat-label">绑定资源</span>
          <span class="stat-value">{{ topology?.stats?.resources || 0 }}</span>
        </div>
        <div class="stat-card">
          <span class="stat-label">云资源</span>
          <span class="stat-value">{{ topology?.stats?.cloud_resources || 0 }}</span>
        </div>
        <div class="stat-card">
          <span class="stat-label">K8S资源</span>
          <span class="stat-value">{{ topology?.stats?.k8s_resources || 0 }}</span>
        </div>
      </div>

      <div v-if="viewMode === '2d'" class="topology-workspace" v-loading="loading">
        <div v-if="topology" class="graph-canvas" :style="{ transform: `scale(${zoom / 100})` }">
          <div class="lane app-lane">
            <TopologyNodeCard
              v-if="matchesNode(topology.nodes.find((n) => n.node_type === 'application'))"
              :node="topology.nodes.find((n) => n.node_type === 'application')"
              @open="openNodeDetail"
            />
          </div>

          <div class="lane env-lane">
            <TopologyNodeCard
              v-for="envNode in filteredEnvNodes"
              :key="envNode.id"
              :node="envNode"
              @open="openNodeDetail"
            />
          </div>

          <div class="lane resource-lane">
            <TopologyNodeCard
              v-for="resourceNode in filteredResourceNodes"
              :key="resourceNode.id"
              :node="resourceNode"
              @open="openNodeDetail"
            />
          </div>
        </div>
      </div>

      <div v-else class="topology-workspace topology-workspace--3d" v-loading="loading">
        <AppTopologyScene
          v-if="topology"
          :topology="topology"
          :environment-id="selectedEnvId"
          :matches-node="matchesNode"
          :type-label="targetTypeLabel"
          :zoom="zoom"
          @open="openNodeDetail"
        />
      </div>

      <div v-if="topology" class="environment-grid">
        <div v-for="env in visibleEnvironments" :key="env.id" class="environment-panel">
          <div class="panel-head">
            <div>
              <div class="panel-title">{{ env.name }}</div>
              <div class="text-muted">{{ envTypeLabel(env.env_type) }} / {{ envStatusLabel(env.status) }}</div>
            </div>
            <el-button size="small" type="primary" :icon="Plus" v-if="can('app:update')" @click="openBindDialog(env)">绑定资源</el-button>
          </div>
          <el-table :data="resourcesByEnv(env.id)" size="small" stripe max-height="300">
            <el-table-column label="资源" min-width="220">
              <template #default="{ row }">
                <div class="resource-name">{{ row.name }}</div>
                <div class="text-muted">{{ row.display_type }}<span v-if="row.cluster_name"> / {{ row.cluster_name }}</span></div>
              </template>
            </el-table-column>
            <el-table-column label="类型" width="120">
              <template #default="{ row }">{{ targetTypeLabel(row.target_type) }}</template>
            </el-table-column>
            <el-table-column label="状态" width="120">
              <template #default="{ row }">
                <StatusTag :status="row.status || 'unknown'" />
              </template>
            </el-table-column>
            <el-table-column v-bind="listColumns.action" label="操作" fixed="right">
              <template #default="{ row }">
                <TableActions :actions="[
                  { label: '解绑', show: can('app:update'), icon: Delete, type: 'danger', pinned: true, onClick: () => unbindResource(row) },
                ]" />
              </template>
            </el-table-column>
            <template #empty><ListEmptyState v-if="pageQueryState.error || pageQueryState.loading" :error="pageQueryState.error" :loading="pageQueryState.loading" @retry="pageQueryState.retry" /><template v-else>
              <el-empty description="未绑定资源" :image-size="72" />
            </template></template>
          </el-table>
        </div>
      </div>

      <div v-if="topology" class="delivery-grid">
        <div class="delivery-panel">
          <div class="panel-head compact">
            <div>
              <div class="panel-title">健康监控</div>
              <div class="text-muted">资源状态与监控集成</div>
            </div>
            <div class="panel-actions">
              <StatusTag :status="monitoring?.health || 'unknown'" />
              <el-button v-if="can('app:update')" size="small" :icon="Plus" @click="openMonitoringDialog()">集成</el-button>
            </div>
          </div>
          <div class="health-grid">
            <div class="health-item">
              <span>资源</span>
              <strong>{{ monitoring?.resource_total || 0 }}</strong>
            </div>
            <div class="health-item">
              <span>正常</span>
              <strong>{{ monitoring?.healthy || 0 }}</strong>
            </div>
            <div class="health-item">
              <span>告警</span>
              <strong>{{ monitoring?.warning || 0 }}</strong>
            </div>
            <div class="health-item">
              <span>异常</span>
              <strong>{{ monitoring?.unhealthy || 0 }}</strong>
            </div>
          </div>
          <div class="metrics-strip">
            <div v-if="['unconfigured', 'error'].includes(monitoringMetrics?.status)" class="metric-empty">
              {{ monitoringMetrics.message || (monitoringMetrics?.status === 'error' ? 'Prometheus 指标查询失败' : '未配置 Prometheus') }}
            </div>
            <div v-else v-for="metric in metricItems" :key="metric.key" class="metric-item">
              <span>{{ metric.name }}</span>
              <strong>{{ formatMetricValue(metric) }}</strong>
              <small>
                <StatusTag :status="metric.status === 'ok' ? 'success' : metric.status" />
              </small>
            </div>
          </div>
          <el-table :data="monitoring?.resources || []" size="small" stripe max-height="220">
            <el-table-column prop="name" label="资源" min-width="170" show-overflow-tooltip />
            <el-table-column prop="display_type" label="类型" width="90" />
            <el-table-column label="健康" width="120">
              <template #default="{ row }">
                <StatusTag :status="row.health" />
              </template>
            </el-table-column>
            <template #empty><ListEmptyState v-if="pageQueryState.error || pageQueryState.loading" :error="pageQueryState.error" :loading="pageQueryState.loading" @retry="pageQueryState.retry" /><template v-else>
              <el-empty description="暂无监控资源" :image-size="72" />
            </template></template>
          </el-table>
          <el-table :data="monitoringIntegrations" size="small" stripe max-height="220" class="integration-table">
            <el-table-column label="集成" min-width="150">
              <template #default="{ row }">
                <div class="resource-name">{{ row.name }}</div>
                <div class="text-muted">{{ providerLabel(row.provider_type) }}</div>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="120">
              <template #default="{ row }">
                <StatusTag :status="row.status || 'unknown'" />
              </template>
            </el-table-column>
            <el-table-column v-bind="listColumns.action" label="操作" fixed="right">
              <template #default="{ row }">
                <TableActions :actions="[
                  { label: '编辑', show: can('app:update'), icon: Edit, type: 'primary', pinned: true, onClick: () => openMonitoringDialog(row) },
                  { label: '测试', show: can('app:update'), icon: MagicStick, onClick: () => testMonitoring(row) },
                  { label: '删除', show: can('app:update'), icon: Delete, type: 'danger', divided: true, onClick: () => deleteMonitoring(row) },
                ]" />
              </template>
            </el-table-column>
            <template #empty><ListEmptyState v-if="pageQueryState.error || pageQueryState.loading" :error="pageQueryState.error" :loading="pageQueryState.loading" @retry="pageQueryState.retry" /><template v-else>
              <el-empty description="暂无监控集成" :image-size="72" />
            </template></template>
          </el-table>
        </div>

        <div class="delivery-panel">
          <div class="panel-head compact">
            <div>
              <div class="panel-title">关联流水线</div>
              <div class="text-muted">{{ pipelines.length }} 条</div>
            </div>
          </div>
          <el-table :data="pipelines" size="small" stripe max-height="300">
            <el-table-column label="流水线" min-width="180">
              <template #default="{ row }">
                <div class="resource-name">{{ row.name }}</div>
                <div class="text-muted">{{ row.platform_name || '-' }} / {{ row.pipeline_key }}</div>
              </template>
            </el-table-column>
            <el-table-column label="环境" width="110">
              <template #default="{ row }">{{ row.environment_name || '—' }}</template>
            </el-table-column>
            <el-table-column label="最近构建" width="120">
              <template #default="{ row }">
                <StatusTag :status="row.last_build_status || row.status || 'unknown'" />
              </template>
            </el-table-column>
            <template #empty><ListEmptyState v-if="pageQueryState.error || pageQueryState.loading" :error="pageQueryState.error" :loading="pageQueryState.loading" @retry="pageQueryState.retry" /><template v-else>
              <el-empty description="暂无流水线关联" :image-size="72" />
            </template></template>
          </el-table>
        </div>

        <div class="delivery-panel">
          <div class="panel-head compact">
            <div>
              <div class="panel-title">发布记录</div>
              <div class="text-muted">{{ releases.length }} 条</div>
            </div>
            <el-button size="small" type="primary" :icon="Plus" v-if="can('app:update')" @click="openReleaseDialog">记录发布</el-button>
          </div>
          <el-table :data="releases" size="small" stripe max-height="300">
            <el-table-column label="版本" min-width="150">
              <template #default="{ row }">
                <div class="resource-name">{{ row.version || row.build_number || `#${row.id}` }}</div>
                <div class="text-muted">{{ row.environment_name || '-' }} / {{ row.pipeline_name || '-' }}</div>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="120">
              <template #default="{ row }">
                <StatusTag :status="row.status" />
              </template>
            </el-table-column>
            <el-table-column label="回滚" width="90">
              <template #default="{ row }">
                <StatusTag :status="row.rollback_status || 'none'" />
              </template>
            </el-table-column>
            <el-table-column label="时间" width="145">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
            </el-table-column>
            <el-table-column v-bind="listColumns.action" label="操作" fixed="right">
              <template #default="{ row }">
                <TableActions :actions="[
                  { label: '标记成功', show: can('app:update'), icon: Check, type: 'success', pinned: true, disabled: row.status === 'success', onClick: () => markRelease(row, 'success') },
                  { label: '标记失败', show: can('app:update'), icon: Close, type: 'danger', disabled: row.status === 'failed', onClick: () => markRelease(row, 'failed') },
                  { label: '回滚', show: can('app:update'), icon: RefreshLeft, type: 'warning', divided: true, onClick: () => rollbackRelease(row) },
                ]" />
              </template>
            </el-table-column>
            <template #empty><ListEmptyState v-if="pageQueryState.error || pageQueryState.loading" :error="pageQueryState.error" :loading="pageQueryState.loading" @retry="pageQueryState.retry" /><template v-else>
              <el-empty description="暂无发布记录" :image-size="72" />
            </template></template>
          </el-table>
        </div>

        <div class="delivery-panel">
          <div class="panel-head compact">
            <div>
              <div class="panel-title">应用审计</div>
              <div class="text-muted">{{ auditLogs.length }} 条最近操作</div>
            </div>
          </div>
          <el-table :data="auditLogs" size="small" stripe max-height="300">
            <el-table-column prop="summary" label="操作" min-width="190" show-overflow-tooltip />
            <el-table-column prop="operator_name" label="操作人" width="90">
              <template #default="{ row }">{{ row.operator_name || '系统' }}</template>
            </el-table-column>
            <el-table-column label="时间" width="145">
              <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
            </el-table-column>
            <template #empty><ListEmptyState v-if="pageQueryState.error || pageQueryState.loading" :error="pageQueryState.error" :loading="pageQueryState.loading" @retry="pageQueryState.retry" /><template v-else>
              <el-empty description="暂无审计日志" :image-size="72" />
            </template></template>
          </el-table>
        </div>
      </div>
    </template>

    <el-dialog v-model="bindVisible" title="绑定资源" width="860px" destroy-on-close>
      <div v-if="currentEnv" class="bind-target">
        <span class="text-muted">目标环境</span>
        <strong>{{ currentEnv.name }}</strong>
      </div>
      <ListFilterBar>
        <el-select v-model="candidateQuery.target_type" class="candidate-type" @change="reloadCandidates">
          <el-option v-for="item in targetTypeOptions" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
        <el-input
          v-model="candidateQuery.keyword"
          placeholder="搜索资源"
          :prefix-icon="Search"
          clearable
          class="candidate-search list-filter-search"
          @keyup.enter="reloadCandidates"
          @clear="reloadCandidates"
        />
        <el-select
          v-if="candidateQuery.target_type === 'cloud_resource'"
          v-model="candidateQuery.resource_type"
          placeholder="云资源类型"
          clearable
          class="candidate-filter"
          @change="reloadCandidates"
        >
          <el-option v-for="item in resourceTypeOptions" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
        <el-input v-model="relationType" placeholder="关系类型" clearable class="candidate-filter" />
        <template #actions>
          <el-button type="primary" :icon="Search" @click="reloadCandidates">查询</el-button>
        </template>
      </ListFilterBar>

      <DataTableCard>
        <el-table class="list-data-table" v-loading="(candidateLoading) || pageQueryState.loading" :data="candidates" stripe max-height="420">
        <el-table-column label="资源" min-width="260">
          <template #default="{ row }">
            <div class="resource-name">{{ row.name }}</div>
            <div class="text-muted">{{ row.subtitle || '—' }}</div>
          </template>
        </el-table-column>
        <el-table-column prop="display_type" label="类型" width="120" />
        <el-table-column v-bind="listColumns.status" label="状态">
          <template #default="{ row }">
            <StatusTag :status="row.status || 'unknown'" />
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.action" label="操作" fixed="right">
          <template #default="{ row }">
            <TableActions :actions="[
              { label: '绑定', show: can('app:update'), icon: Link, type: 'primary', pinned: true, loading: bindingCandidateId === row.id, onClick: () => bindCandidate(row) },
            ]" />
          </template>
        </el-table-column>
        <template #empty><ListEmptyState v-if="pageQueryState.error || pageQueryState.loading" :error="pageQueryState.error" :loading="pageQueryState.loading" @retry="pageQueryState.retry" /><template v-else>
          <el-empty description="暂无可绑定资源" />
        </template></template>
      </el-table>
      <template #footer>
        <ListPagination :page="candidateQuery.page" :page-size="candidateQuery.page_size" :total="pageQueryState.error ? null : (candidateTotal)" :page-sizes="[10, 20, 50, 100]" :disabled="pageQueryState.loading || !!pageQueryState.error" show-total @page-change="value => { candidateQuery.page = value; loadCandidates(value) }" @size-change="value => { candidateQuery.page_size = value; candidateQuery.page = 1; onCandidateSizeChange(value) }" />
      </template>
      </DataTableCard>

    </el-dialog>

    <el-drawer v-model="detailVisible" title="节点详情" size="520px" destroy-on-close>
      <template v-if="selectedNode">
        <div class="detail-title">
          <span>{{ selectedNode.label }}</span>
          <StatusTag :status="selectedNode.status || 'unknown'" />
        </div>
        <el-descriptions :column="1" border size="small">
          <el-descriptions-item label="节点类型">{{ targetTypeLabel(selectedNode.node_type) }}</el-descriptions-item>
          <el-descriptions-item v-for="item in nodeDetailItems" :key="item.key" :label="item.label">
            {{ item.value }}
          </el-descriptions-item>
        </el-descriptions>
      </template>
    </el-drawer>

    <el-dialog v-model="releaseVisible" title="记录发布" width="min(620px,94vw)" destroy-on-close>
      <el-form :model="releaseForm" label-width="100px">
        <el-form-item label="环境" required>
          <el-select v-model="releaseForm.environment_id" placeholder="选择环境" filterable>
            <el-option v-for="env in topology?.environments || []" :key="env.id" :label="env.name" :value="env.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="流水线">
          <el-select v-model="releaseForm.pipeline_id" placeholder="选择流水线" clearable filterable>
            <el-option v-for="pipeline in pipelines" :key="pipeline.id" :label="pipeline.name" :value="pipeline.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="版本">
          <el-input v-model="releaseForm.version" placeholder="例如 v1.2.3" />
        </el-form-item>
        <el-form-item label="构建号">
          <el-input v-model="releaseForm.build_number" placeholder="流水线构建号" />
        </el-form-item>
        <el-form-item label="分支">
          <el-input v-model="releaseForm.branch" placeholder="main" />
        </el-form-item>
        <el-form-item label="发布状态" required>
          <el-select v-model="releaseForm.status">
            <el-option label="待发布" value="pending" />
            <el-option label="执行中" value="executing" />
            <el-option label="成功" value="success" />
            <el-option label="失败" value="failed" />
            <el-option label="取消" value="cancelled" />
          </el-select>
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="releaseForm.release_notes" type="textarea" :rows="3" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="releaseVisible = false">取消</el-button>
        <el-button type="primary" :loading="releaseSaving" @click="createRelease">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="monitoringVisible" :title="monitoringEditingId ? '编辑监控集成' : '新增监控集成'" width="min(620px,94vw)" destroy-on-close>
      <el-form :model="monitoringForm" label-width="110px">
        <el-form-item label="类型" required>
          <el-select v-model="monitoringForm.provider_type" placeholder="选择类型">
            <el-option label="Prometheus" value="prometheus" />
            <el-option label="Grafana" value="grafana" />
            <el-option label="AlertManager" value="alertmanager" />
          </el-select>
        </el-form-item>
        <el-form-item label="名称" required>
          <el-input v-model="monitoringForm.name" placeholder="例如 prod-prometheus" />
        </el-form-item>
        <el-form-item label="连接方式"><el-switch v-model="useSharedSource" :disabled="!can('monitor:view')" active-text="引用共享数据源" inactive-text="独立连接"/></el-form-item><el-form-item v-if="useSharedSource" label="共享数据源" required><el-select v-model="monitoringForm.datasource_id" filterable><el-option v-if="monitoringForm.datasource_id && !sharedSources.some(item=>item.id===monitoringForm.datasource_id)" :value="monitoringForm.datasource_id" :label="`数据源 #${monitoringForm.datasource_id}（需核对）`"/><el-option v-for="source in sharedSources.filter(item=>item.enabled && item.datasource_type===monitoringForm.provider_type)" :key="source.id" :value="source.id" :label="source.name"/></el-select><span>直接引用监控中心配置，凭据轮换自动生效；停用数据源后连接会失败。</span></el-form-item><el-form-item v-if="!useSharedSource" label="地址" required>
          <el-input v-model="monitoringForm.base_url" placeholder="编辑时请重新填写监控地址" />
        </el-form-item>
        <el-form-item v-if="!useSharedSource" label="Token">
          <el-input v-model="monitoringForm.api_token" type="password" show-password placeholder="留空则不更新" />
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="monitoringForm.status">
            <el-option label="未知" value="unknown" />
            <el-option label="启用" value="active" />
            <el-option label="停用" value="inactive" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="monitoringVisible = false">取消</el-button>
        <el-button type="primary" :loading="monitoringSaving" @click="saveMonitoring">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import AppTopologyScene from '@/components/applications/AppTopologyScene.vue'
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import { usePermission } from '@/composables/usePermission'
import { listDatasources } from '@/api/monitoring'
const {can}=usePermission()
import { computed, defineComponent, h, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { FullScreen, Plus, Refresh, Search, Edit, Delete, MagicStick, Check, Close, RefreshLeft, Link } from '@element-plus/icons-vue'
import TableActions from '@/components/common/TableActions.vue'

import * as appApi from '@/api/applications'
import PageHeader from '@/components/common/PageHeader.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import { resourceTypeLabel } from '@/constants'
import { formatTime } from '@/utils/format'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import ListPagination from '@/components/common/ListPagination.vue'
const pageQueryState = usePageQuery()


const TopologyNodeCard = defineComponent({
  props: {
    node: { type: Object, required: true },
  },
  emits: ['open'],
  setup(props, { emit }) {
    return () => h('button', {
      class: ['topology-node', `node-${props.node.node_type}`],
      type: 'button',
      title: props.node.label,
      onClick: () => emit('open', props.node),
    }, [
      h('span', { class: 'node-kind' }, targetTypeLabel(props.node.node_type)),
      h('span', { class: 'node-title' }, props.node.label),
      h('span', { class: 'node-status' }, props.node.status || 'unknown'),
    ])
  },
})

const route = useRoute(),router=useRouter()

const targetTypeOptions = [
  { label: 'CMDB云资源', value: 'cloud_resource' },
  { label: 'K8S集群', value: 'k8s_cluster' },
  { label: 'K8S命名空间', value: 'k8s_namespace' },
  { label: 'K8S Deployment', value: 'k8s_deployment' },
  { label: 'K8S Service', value: 'k8s_service' },
  { label: 'K8S Ingress', value: 'k8s_ingress' },
]

const resourceTypeOptions = [
  'ECS',
  'RDS',
  'REDIS',
  'LB',
  'EIP',
  'OSS',
  'VPC',
  'SECURITY_GROUP',
  'K8S',
].map((value) => ({ value, label: resourceTypeLabel(value) }))

const applications = ref([])
const selectedAppId = ref(null)
const selectedEnvId = ref(null)
const topology = ref(null)
const pipelines = ref([])
const releases = ref([])
const auditLogs = ref([])
const monitoring = ref(null)
const monitoringMetrics = ref(null)
const monitoringIntegrations = ref([])
const loading = ref(false)
const fullscreen = ref(false)
const zoom = ref(100)
const viewMode = computed({
  get: () => route.query.view === '3d' ? '3d' : '2d',
  set: mode => router.replace({ query: { ...route.query, view: mode === '3d' ? '3d' : undefined } }),
})
const nodeKeyword = ref('')
const bindVisible = ref(false)
const currentEnv = ref(null)
const candidateLoading = ref(false)
const candidates = ref([])
const candidateTotal = ref(0)
const bindingCandidateId = ref('')
const relationType = ref('')
const detailVisible = ref(false)
const selectedNode = ref(null)
const releaseVisible = ref(false)
const releaseSaving = ref(false)
const monitoringVisible = ref(false)
const monitoringSaving = ref(false)
const monitoringEditingId = ref(null)

const releaseForm = reactive({
  environment_id: null,
  pipeline_id: null,
  version: '',
  build_number: '',
  branch: '',
  status: 'pending',
  approval_status: 'pending',
  release_notes: '',
})

const sharedSources=ref([]),useSharedSource=ref(false)
const monitoringForm = reactive({
  datasource_id:null,
  provider_type: 'prometheus',
  name: '',
  base_url: '',
  api_token: '',
  status: 'unknown',
})

const candidateQuery = reactive({
  target_type: 'cloud_resource',
  page: 1,
  page_size: 10,
  keyword: '',
  resource_type: '',
})

const envTypeLabel = (value) => ({
  dev: '开发',
  test: '测试',
  uat: 'UAT',
  pre: '预发布',
  prod: '生产',
  dr: '灾备',
  custom: '自定义',
}[value] || value || '-')

const envStatusLabel = (status) => ({ active: '启用', inactive: '停用', archived: '归档' }[status] || status || '未知')

const targetTypeLabel = (value) => ({
  application: '应用',
  environment: '环境',
  cloud_resource: 'CMDB资源',
  k8s_cluster: 'K8S集群',
  k8s_namespace: 'Namespace',
  k8s_deployment: 'Deployment',
  k8s_service: 'Service',
  k8s_ingress: 'Ingress',
}[value] || value || '-')

const providerLabel = (value) => ({
  prometheus: 'Prometheus',
  grafana: 'Grafana',
  alertmanager: 'AlertManager',
}[value] || value || '-')

const metricItems = computed(() => (monitoringMetrics.value?.metrics || []).filter((item) => item.status !== 'error'))

const formatMetricValue = (metric) => {
  if (metric.value === null || metric.value === undefined) return '-'
  if (metric.unit === 'bytes') {
    const units = ['B', 'KB', 'MB', 'GB', 'TB']
    let value = Number(metric.value)
    let index = 0
    while (value >= 1024 && index < units.length - 1) {
      value /= 1024
      index += 1
    }
    return `${value.toFixed(index === 0 ? 0 : 1)} ${units[index]}`
  }
  if (metric.unit === 'bytes/s') {
    return `${formatMetricValue({ ...metric, unit: 'bytes' })}/s`
  }
  if (metric.unit === 'cores') return Number(metric.value).toFixed(2)
  if (metric.unit === 'pods') return String(Math.round(Number(metric.value)))
  return Number(metric.value).toFixed(2)
}

const loadApplications = async () => {
  return pageQueryState.run("loadApplications", async (_isCurrentQuery) => {
applications.value=[]


  const data = await appApi.listAllApplications()
 if (!_isCurrentQuery()) return;

  applications.value = data.items || []

  })
}

const loadTopology = async () => {
  return pageQueryState.run("loadTopology", async (_isCurrentQuery) => {
pipelines.value=[];releases.value=[];auditLogs.value=[];monitoringIntegrations.value=[]

  topology.value=null


  if (!selectedAppId.value) {
    topology.value = null
    pipelines.value = []
    releases.value = []
    auditLogs.value = []
    monitoring.value = null
    monitoringMetrics.value = null
    monitoringIntegrations.value = []
    return
  }
  loading.value = true
  // 切换应用时先清空次级面板，避免加载期间残留上一应用的数据。
  pipelines.value = []
  releases.value = []
  auditLogs.value = []
  monitoring.value = null
  monitoringMetrics.value = null
  monitoringIntegrations.value = []
  try {
    {const _queriedValue0 = await appApi.getApplicationTopology(selectedAppId.value);
 if (!_isCurrentQuery()) return;
 topology.value = _queriedValue0;}
 if (!_isCurrentQuery()) return;

    // allSettled：单个面板接口失败只降级该面板为空态，不影响其它面板与拓扑图。
    const [pipelinePage, releasePage, auditPage, monitoringData, metricsData] = await Promise.allSettled([
      appApi.listApplicationPipelines(selectedAppId.value, { page: 1, page_size: 100 }),
      appApi.listApplicationReleases(selectedAppId.value, { page: 1, page_size: 10 }),
      appApi.listApplicationAuditLogs({ application_id: selectedAppId.value, page: 1, page_size: 10 }),
      appApi.getApplicationMonitoring(selectedAppId.value),
      appApi.getApplicationMonitoringMetrics(selectedAppId.value).catch((error) => ({
        status: 'error',
        message: error?.response?.data?.message || 'Prometheus 指标查询失败',
        metrics: [],
      })),
    ])
 if (!_isCurrentQuery()) return;

    const failed=[pipelinePage,releasePage,auditPage,monitoringData].find(item=>item.status==='rejected');if(failed)pageQueryState.fail('loadTopology',failed.reason)
    pipelines.value = pipelinePage.status === 'fulfilled' ? (pipelinePage.value?.items || []) : []
    releases.value = releasePage.status === 'fulfilled' ? (releasePage.value?.items || []) : []
    auditLogs.value = auditPage.status === 'fulfilled' ? (auditPage.value?.items || []) : []
    monitoring.value = monitoringData.status === 'fulfilled' ? monitoringData.value : null
    monitoringMetrics.value = metricsData.status === 'fulfilled'
      ? metricsData.value
      : { status: 'error', message: 'Prometheus 指标查询失败', metrics: [] }
    monitoringIntegrations.value = monitoringData.status === 'fulfilled' ? (monitoringData.value?.integrations || []) : []
    const routeEnvId = Number(route.query.env_id)
    selectedEnvId.value = Number.isFinite(routeEnvId) && routeEnvId > 0 ? routeEnvId : selectedEnvId.value
  } finally {
    loading.value = false
  }

  })
}

const onAppChange = () => {
  selectedEnvId.value = null
  router.replace({query:{...route.query,app_id:selectedAppId.value,env_id:undefined}})
  loadTopology()
}

const matchesNode = (node) => {
  if (!node) return false
  const keyword = nodeKeyword.value.trim().toLowerCase()
  if (!keyword) return true
  return [node.label, node.node_type, node.status].filter(Boolean).some((value) => String(value).toLowerCase().includes(keyword))
}

const visibleEnvironments = computed(() => {
  const items = topology.value?.environments || []
  return selectedEnvId.value ? items.filter((env) => env.id === selectedEnvId.value) : items
})

const visibleEnvIds = computed(() => new Set(visibleEnvironments.value.map((env) => env.id)))

const filteredEnvNodes = computed(() => (topology.value?.nodes || [])
  .filter((node) => node.node_type === 'environment')
  .filter((node) => visibleEnvIds.value.has(node.data?.id))
  .filter(matchesNode))

const filteredResourceNodes = computed(() => (topology.value?.nodes || [])
  .filter((node) => !['application', 'environment'].includes(node.node_type))
  .filter((node) => visibleEnvIds.value.has(node.data?.environment_id))
  .filter(matchesNode))

const resourcesByEnv = (envId) => (topology.value?.resources || []).filter((item) => item.environment_id === envId)

const openBindDialog = (env) => {
  currentEnv.value = env
  bindVisible.value = true
  candidateQuery.page = 1
  relationType.value = ''
  loadCandidates()
}

const candidateParams = () => ({
  target_type: candidateQuery.target_type,
  page: candidateQuery.page,
  page_size: candidateQuery.page_size,
  keyword: candidateQuery.keyword || undefined,
  resource_type: candidateQuery.target_type === 'cloud_resource' ? candidateQuery.resource_type || undefined : undefined,
})

const loadCandidates = async () => {
  return pageQueryState.run("loadCandidates", async (_isCurrentQuery) => {
candidates.value=[]


  candidateLoading.value = true
  try {
    const data = await appApi.listResourceCandidates(candidateParams())
 if (!_isCurrentQuery()) return;

    candidates.value = data.items || []
    candidateTotal.value = data.total || 0
  } finally {
    candidateLoading.value = false
  }

  })
}

const reloadCandidates = () => {
  candidateQuery.page = 1
  loadCandidates()
}

const onCandidateSizeChange = () => {
  candidateQuery.page = 1
  loadCandidates()
}

const payloadFromCandidate = (candidate) => {
  const payload = {
    target_type: candidate.target_type,
    relation_type: relationType.value.trim() || null,
  }
  if (candidate.target_type === 'cloud_resource') payload.resource_id = candidate.numeric_id
  if (candidate.target_type === 'k8s_cluster') payload.k8s_cluster_id = candidate.numeric_id
  if (candidate.target_type === 'k8s_namespace') {
    payload.k8s_cluster_id = candidate.meta.k8s_cluster_id
    payload.namespace = candidate.meta.namespace
  }
  if (candidate.target_type === 'k8s_deployment') payload.k8s_deployment_id = candidate.numeric_id
  if (candidate.target_type === 'k8s_service') {
    payload.k8s_cluster_id = candidate.meta.k8s_cluster_id
    payload.k8s_service_id = candidate.numeric_id
    payload.namespace = candidate.meta.namespace
  }
  if (candidate.target_type === 'k8s_ingress') {
    payload.k8s_cluster_id = candidate.meta.k8s_cluster_id
    payload.k8s_ingress_id = candidate.numeric_id
    payload.namespace = candidate.meta.namespace
  }
  return payload
}

const bindCandidate = async (candidate) => {
  if (!currentEnv.value || !selectedAppId.value) return
  bindingCandidateId.value = candidate.id
  try {
    await appApi.bindEnvironmentResource(selectedAppId.value, currentEnv.value.id, payloadFromCandidate(candidate))
    ElMessage.success('资源绑定成功')
    await loadTopology()
  } finally {
    bindingCandidateId.value = ''
  }
}

const unbindResource = async (resource) => {
  await ElMessageBox.confirm(`确定解绑资源 "${resource.name}" 吗？`, '解绑资源', {
    type: 'warning',
    confirmButtonText: '解绑',
    cancelButtonText: '取消',
  })
  await appApi.unbindEnvironmentResource(selectedAppId.value, resource.environment_id, resource.id, resource.binding_source)
  ElMessage.success('资源解绑成功')
  await loadTopology()
}

const openReleaseDialog = () => {
  releaseForm.environment_id = selectedEnvId.value || topology.value?.environments?.[0]?.id || null
  releaseForm.pipeline_id = null
  releaseForm.version = ''
  releaseForm.build_number = ''
  releaseForm.branch = ''
  releaseForm.status = 'pending'
  releaseForm.approval_status = 'pending'
  releaseForm.release_notes = ''
  releaseVisible.value = true
}

const cleanPayload = (payload) => Object.fromEntries(
  Object.entries(payload).filter(([, value]) => value !== '' && value !== null && value !== undefined),
)

const createRelease = async () => {
  if (!selectedAppId.value || !releaseForm.environment_id) {
    ElMessage.warning('请选择发布环境')
    return
  }
  releaseSaving.value = true
  try {
    await appApi.createApplicationRelease(selectedAppId.value, cleanPayload({ ...releaseForm }))
    ElMessage.success('发布记录已保存')
    releaseVisible.value = false
    await loadTopology()
  } finally {
    releaseSaving.value = false
  }
}

const markRelease = async (release, status) => {
  if (!selectedAppId.value) return
  const payload = { status }
  if (status === 'success' || status === 'failed' || status === 'cancelled') {
    payload.completed_at = new Date().toISOString()
  }
  await appApi.updateApplicationRelease(selectedAppId.value, release.id, payload)
  ElMessage.success('发布状态已更新')
  await loadTopology()
}

const rollbackRelease = async (release) => {
  if (!selectedAppId.value) return
  try {
    const { value } = await ElMessageBox.prompt('请输入回滚目标版本', '提交回滚请求', {
      confirmButtonText: '提交',
      cancelButtonText: '取消',
      inputValue: release.version || '',
      inputValidator: (value) => Boolean(value && value.trim()),
      inputErrorMessage: '目标版本不能为空',
    })
    await appApi.requestApplicationReleaseRollback(selectedAppId.value, release.id, {
      to_version: value.trim(),
      reason: `从发布记录 #${release.id} 提交回滚`,
    })
    ElMessage.success('回滚请求已提交')
    await loadTopology()
  } catch (error) {
    if (error !== 'cancel') {
      throw error
    }
  }
}

const openMonitoringDialog = (integration = null) => {
  monitoringEditingId.value = integration?.id || null
  useSharedSource.value=!!integration?.datasource_id;monitoringForm.datasource_id=integration?.datasource_id||null
  if(can('monitor:view'))pageQueryState.run('sharedSources',async current=>{const data=await listDatasources({page_size:200});if(current())sharedSources.value=data?.items||[]})
  monitoringForm.provider_type = integration?.provider_type || 'prometheus'
  monitoringForm.name = integration?.name || ''
  // URLs are intentionally never returned by the read API. Re-entering one
  // is required when editing, so a reader cannot recover internal endpoints.
  monitoringForm.base_url = ''
  monitoringForm.api_token = ''
  monitoringForm.status = integration?.status || 'unknown'
  monitoringVisible.value = true
}

const saveMonitoring = async () => {
  if (!selectedAppId.value || !monitoringForm.name || (useSharedSource.value ? !monitoringForm.datasource_id : !monitoringForm.base_url)) {
    ElMessage.warning('请填写监控集成名称和地址')
    return
  }
  monitoringSaving.value = true
  try {
    const payload = cleanPayload({ ...monitoringForm });payload.datasource_id=useSharedSource.value?monitoringForm.datasource_id:null;if(useSharedSource.value){delete payload.base_url;delete payload.api_token}
    if (monitoringEditingId.value) {
      await appApi.updateMonitoringIntegration(selectedAppId.value, monitoringEditingId.value, payload)
      ElMessage.success('监控集成已更新')
    } else {
      await appApi.createMonitoringIntegration(selectedAppId.value, payload)
      ElMessage.success('监控集成已创建')
    }
    monitoringVisible.value = false
    await loadTopology()
  } finally {
    monitoringSaving.value = false
  }
}

const testMonitoring = async (integration) => {
  if (!selectedAppId.value) return
  await appApi.testMonitoringIntegration(selectedAppId.value, integration.id)
  ElMessage.success('监控集成连接正常')
  await loadTopology()
}

const deleteMonitoring = async (integration) => {
  if (!selectedAppId.value) return
  await ElMessageBox.confirm(`确定删除监控集成 "${integration.name}" 吗？`, '删除监控集成', {
    type: 'warning',
    confirmButtonText: '删除',
    cancelButtonText: '取消',
  })
  await appApi.deleteMonitoringIntegration(selectedAppId.value, integration.id)
  ElMessage.success('监控集成已删除')
  await loadTopology()
}

const openNodeDetail = (node) => {
  selectedNode.value = node
  detailVisible.value = true
}

const nodeDetailItems = computed(() => {
  if (!selectedNode.value) return []
  const data = selectedNode.value.data || {}
  const keys = [
    ['code', '应用编码'],
    ['business_line', '业务线'],
    ['department', '部门'],
    ['env_type', '环境类型'],
    ['display_type', '资源类型'],
    ['cluster_name', '集群'],
    ['namespace', 'Namespace'],
    ['private_ip', '私网IP'],
    ['public_ip', '公网IP'],
    ['region', '地域'],
    ['account_name', '云账号'],
  ]
  return keys
    .map(([key, label]) => ({ key, label, value: data[key] || '—' }))
    .filter((item) => item.value !== '—')
})

watch(()=>route.query.app_id,async value=>{const id=Number(value);if(Number.isSafeInteger(id)&&id>0&&id!==selectedAppId.value){selectedAppId.value=id;selectedEnvId.value=null;await loadTopology()}})
watch(selectedEnvId,value=>{if(String(route.query.env_id||'')!==String(value||''))router.replace({query:{...route.query,app_id:selectedAppId.value,env_id:value||undefined}})})
watch(()=>route.query.env_id,value=>{const id=Number(value);selectedEnvId.value=Number.isSafeInteger(id)&&id>0?id:null})
onMounted(async () => {
  await loadApplications()
  const appId = Number(route.query.app_id)
  selectedAppId.value = Number.isFinite(appId) && appId > 0 ? appId : applications.value[0]?.id || null
  await loadTopology()
})
</script>

<style scoped>
.topology-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
}
.topology-page.fullscreen {
  position: fixed;
  inset: 0;
  z-index: 2000;
  padding: 18px;
  background: var(--bg-page);
  overflow: auto;
}
.app-select {
  width: 300px;
}
.topology-toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  padding: 14px;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
  background: var(--bg-container);
}
.node-search,
.candidate-search {
  width: 260px;
}
.env-filter,
.candidate-type,
.candidate-filter {
  width: 170px;
}
.zoom-slider {
  width: 180px;
}
.stats-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}
.stat-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-width: 0;
  padding: 12px 16px;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
  background: var(--bg-container);
}
.stat-label,
.stat-value {
  display: block;
}
.stat-label {
  color: var(--text-secondary);
  font-size: 13px;
}
.stat-value {
  color: var(--txt-strong);
  font-size: 24px;
  font-weight: 700;
}
.topology-workspace {
  min-width: 0;
  max-height: 480px;
  overflow: auto;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
  background: var(--bg-container);
}
.topology-view-switch {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-inline-start: auto;
}
.topology-view-switch :deep(.el-button + .el-button) { margin-left: 0; }
.topology-workspace--3d {
  max-height: none;
  overflow: hidden;
}
.graph-canvas {
  min-width: 760px;
  padding: 20px;
  transform-origin: top left;
  display: grid;
  grid-template-columns: 200px 200px minmax(280px, 1fr);
  align-items: start;
  gap: 20px;
  transition: transform 0.12s ease;
}
.lane {
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-width: 0;
}
.resource-lane {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 280px));
  align-items: start;
}
:deep(.topology-node) {
  width: 100%;
  min-width: 0;
  max-width: 280px;
  padding: 10px 12px;
  text-align: left;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
  background: rgba(255, 255, 255, 0.03);
  color: var(--txt-strong);
  cursor: pointer;
}
:deep(.topology-node:hover) {
  border-color: rgba(79, 140, 255, 0.7);
}
:deep(.node-application) {
  border-color: color-mix(in srgb, #35c98b 45%, var(--border-color));
}
:deep(.node-environment) {
  border-color: color-mix(in srgb, #4f8cff 45%, var(--border-color));
}
:deep(.node-k8s_cluster),
:deep(.node-k8s_namespace),
:deep(.node-k8s_deployment),
:deep(.node-k8s_service),
:deep(.node-k8s_ingress) {
  border-color: color-mix(in srgb, #a78bfa 45%, var(--border-color));
}
:deep(.node-kind),
:deep(.node-title),
:deep(.node-status) {
  display: block;
}
:deep(.node-kind) {
  color: var(--text-secondary);
  font-size: 12px;
}
:deep(.node-title) {
  margin-top: 5px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-weight: 700;
}
:deep(.node-status) {
  margin-top: 5px;
  color: var(--text-secondary);
  font-size: 12px;
}
.environment-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 460px), 1fr));
  align-items: start;
  gap: 14px;
}
.delivery-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 360px), 1fr));
  align-items: start;
  gap: 14px;
}
.delivery-panel {
  min-width: 0;
  padding: 14px;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
  background: var(--bg-container);
}
.health-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
  margin-bottom: 12px;
}
.health-item {
  padding: 10px;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-sm);
  background: rgba(255, 255, 255, 0.025);
}
.health-item span,
.health-item strong {
  display: block;
}
.health-item span {
  color: var(--text-secondary);
  font-size: 12px;
}
.health-item strong {
  margin-top: 4px;
  color: var(--txt-strong);
  font-size: 18px;
}
.metrics-strip {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(112px, 1fr));
  gap: 8px;
  margin-bottom: 12px;
}
.metric-item,
.metric-empty {
  min-height: 62px;
  padding: 8px 10px;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-sm);
  background: rgba(255, 255, 255, 0.018);
}
.metric-empty {
  display: flex;
  align-items: center;
  color: var(--text-secondary);
}
.metric-item span,
.metric-item strong,
.metric-item small {
  display: block;
}
.metric-item span {
  color: var(--text-secondary);
  font-size: 12px;
}
.metric-item strong {
  margin-top: 3px;
  color: var(--txt-strong);
  font-size: 16px;
}
.metric-item small {
  margin-top: 4px;
}
.environment-panel {
  min-width: 0;
  padding: 14px;
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
  background: var(--bg-container);
}
.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}
.panel-head.compact {
  margin-bottom: 10px;
}
.panel-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
.integration-table {
  margin-top: 12px;
}
.panel-title,
.resource-name {
  color: var(--txt-strong);
  font-weight: 600;
  overflow-wrap: anywhere;
}
.bind-target {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
}
.detail-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
  font-size: 18px;
  font-weight: 700;
  gap: 12px;
  overflow-wrap: anywhere;
}
@media (prefers-reduced-motion: reduce) {
  .graph-canvas { transition: none; }
}
@media (max-width: 980px) {
  .stats-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .app-select,
  .node-search,
  .env-filter,
  .candidate-type,
  .candidate-search,
  .candidate-filter {
    width: 100%;
  }
  .environment-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
