<template>
  <section class="page-container k8s-explorer ui-workbench">
    <PageHeader
      :title="config.title"
      :description="headerDescription"
      :icon="config.icon"
      accent="var(--color-primary)"
    >
      <template #actions>
        <span class="live-badge" :class="{ history: isEventHistory }"><i /> {{ isEventHistory ? 'HISTORY' : 'LIVE' }}</span>
        <el-button v-if="config.key === 'events' && canSync" :loading="collectingEvents" @click="collectEvents">
          采集 Events
        </el-button>
        <el-button :loading="loading" @click="refresh(false)">
          <el-icon><Refresh /></el-icon>刷新
        </el-button>
        <el-button v-if="config.creatable && canManage" type="primary" @click="openCreate">
          <el-icon><Plus /></el-icon>创建 {{ config.kind }}
        </el-button>
      </template>
    </PageHeader>
    <QueryFeedback :state="pageQueryState" />

    <div class="context-strip">
      <ListFilterBar label="Kubernetes 资源筛选">
        <el-select
          v-model="clusterId"
         
          placeholder="选择集群"
          filterable
          @change="handleClusterChange"
        >
          <el-option
            v-for="cluster in clusters"
            :key="cluster.id"
            :label="cluster.name"
            :value="cluster.id"
          >
            <div class="cluster-option">
              <span>{{ cluster.name }}</span>
              <small>{{ cluster.cluster_type || 'generic' }} · {{ cluster.status }}</small>
            </div>
          </el-option>
        </el-select>

        <el-select
          v-if="config.namespaced"
          v-model="namespace"
         
          placeholder="全部 Namespace"
          clearable
          filterable
          @change="refresh(true)"
        >
          <el-option v-for="ns in namespaces" :key="ns.name" :label="ns.name" :value="ns.name" />
        </el-select>

        <el-input
          v-model="keyword"
          class="list-filter-search"
          clearable
          :prefix-icon="Search"
          placeholder="搜索名称或 Namespace"
          @keyup.enter="refresh(true)"
          @clear="refresh(true)"
        />

        <el-select v-model="statusFilter" placeholder="全部状态" clearable>
          <el-option v-for="status in statusOptions" :key="status" :label="status" :value="status" />
        </el-select>

        <el-popover placement="bottom" :width="430" trigger="click">
          <template #reference><el-button>高级筛选</el-button></template>
          <div class="advanced-filters">
            <label><span>Label Selector</span><el-input v-model="labelSelector" clearable placeholder="例如 app=api,tier=backend" /></label>
            <label><span>Field Selector</span><el-input v-model="fieldSelector" clearable placeholder="例如 metadata.name=api" /></label>
            <div><el-button @click="clearAdvancedFilters">清空</el-button><el-button type="primary" @click="refresh(true)">应用筛选</el-button></div>
          </div>
        </el-popover>

        <el-select
          v-if="config.key === 'events'"
          v-model="eventRange"
         
          @change="refresh(true)"
        >
          <el-option label="实时事件" :value="0" />
          <el-option label="最近 24 小时" :value="24" />
          <el-option label="最近 7 天" :value="168" />
        </el-select>

        <template #actions>
          <el-button type="primary" @click="refresh(true)">查询</el-button>
        </template>
      </ListFilterBar>

      <div class="context-tools">
        <span class="observed-at">{{ observedLabel }}</span>
        <span v-if="refreshSeconds === -1" class="watch-state" :class="watchStatus"><i />{{ watchStatusLabel }}</span>
        <el-select v-model="refreshSeconds" class="refresh-select" @change="resetAutoRefresh">
          <el-option label="实时 Watch" :value="-1" />
          <el-option label="关闭自动刷新" :value="0" />
          <el-option label="10秒刷新" :value="10" />
          <el-option label="30秒刷新" :value="30" />
          <el-option label="60秒刷新" :value="60" />
        </el-select>
        <el-button text :loading="exporting" :disabled="isEventHistory" @click="exportCsv">
          <el-icon><Download /></el-icon>导出全量 CSV
        </el-button>
        <el-button text @click="openExportHistory">导出记录</el-button>
      </div>
    </div>

    <div v-if="loadError" class="error-state">
      <el-icon><WarningFilled /></el-icon>
      <div>
        <strong>无法读取实时资源</strong>
        <p>{{ loadError }}</p>
      </div>
      <el-button @click="refresh(false)">重新加载</el-button>
    </div>

    <div v-if="metricsStatus && !metricsStatus.available" class="metrics-degraded">
      <el-icon><WarningFilled /></el-icon>
      <span><strong>实时指标已降级</strong>{{ metricsStatus.message }}</span>
      <code>{{ metricsStatus.reason }}</code>
    </div>

    <DataTableCard v-loading="loading && !rows.length">
      <el-table class="list-data-table"
        scrollbar-always-on
        :data="filteredRows"
        row-key="uid"
        max-height="max(240px, calc(100dvh - 410px))"
        stripe
        @sort-change="handleSortChange"
        @row-dblclick="openDetail"
      >
        <el-table-column
          v-for="column in config.columns"
          :key="column.key"
          :prop="column.key"
          :label="column.label"
          v-bind="resourceColumnLayout(column)"
          :fixed="column.fixed"
          :sortable="column.sortable !== false ? 'custom' : false"
          show-overflow-tooltip
        >
          <template #default="{ row }">
            <el-tag v-if="column.key === 'status'" :type="statusType(row.status)" effect="dark" size="small">
              {{ row.status || 'Unknown' }}
            </el-tag>
            <div v-else-if="column.key === 'labels'" class="label-cell">
              <el-tag v-for="(value, key) in limitedLabels(row.labels)" :key="key" size="small" effect="plain">
                {{ key }}={{ value }}
              </el-tag>
              <span v-if="Object.keys(row.labels || {}).length > 2" class="more-labels">
                +{{ Object.keys(row.labels).length - 2 }}
              </span>
            </div>
            <span v-else :class="{ mono: column.mono }">{{ displayValue(row, column) }}</span>
          </template>
        </el-table-column>

        <el-table-column v-bind="listColumns.action" label="操作" fixed="right">
          <template #default="{ row }">
            <TableActions :actions="rowActions(row)" />
          </template>
        </el-table-column>

        <template #empty><ListEmptyState v-if="pageQueryState.error || pageQueryState.loading" :error="pageQueryState.error" :loading="pageQueryState.loading" @retry="pageQueryState.retry" /><template v-else>
          <div class="empty-state">
            <el-icon><Box /></el-icon>
            <strong>当前范围内没有 {{ config.kind }}</strong>
            <span>{{ emptyHint }}</span>
          </div>
        </template></template>
      </el-table>
      <template #footer>
        <span class="list-cursor-count">本页 {{ filteredRows.length }} 项<span v-if="remainingItemCount != null">，其余 {{ remainingItemCount }} 项</span></span>
        <nav class="list-cursor-actions" aria-label="资源分页">
          <el-select v-model="pageSize" aria-label="每页条数" @change="refresh(true)">
            <el-option label="50 / 页" :value="50" />
            <el-option label="100 / 页" :value="100" />
            <el-option label="200 / 页" :value="200" />
          </el-select>
          <el-button :disabled="!cursorHistory.length" @click="previousPage">上一页</el-button>
          <span class="page-number">第 {{ pageNumber }} 页</span>
          <el-button :disabled="!nextCursor" @click="nextPage">下一页</el-button>
        </nav>
      </template>


    </DataTableCard>

    <el-drawer v-model="detailVisible" size="min(920px, 92vw)" destroy-on-close class="k8s-detail-drawer" @closed="handleDrawerClosed">
      <QueryFeedback :state="pageQueryState.panel('openDetail')" />
      <template #header>
        <div class="drawer-title">
          <span class="kind-mark">{{ config.kind }}</span>
          <div>
            <h3>{{ selected?.name }}</h3>
            <p>{{ selected?.namespace || 'Cluster scoped' }} · {{ selected?.uid }}</p>
          </div>
        </div>
      </template>

      <el-skeleton v-if="detailLoading" :rows="10" animated />
      <el-tabs v-else v-model="detailTab" @tab-change="handleDetailTab">
        <el-tab-pane label="基本信息" name="basic">
          <el-descriptions :column="2" border>
            <el-descriptions-item v-for="column in detailColumns" :key="column.key" :label="column.label">
              {{ displayValue(selected || {}, column) }}
            </el-descriptions-item>
            <el-descriptions-item label="UID" :span="2"><span class="mono">{{ selected?.uid }}</span></el-descriptions-item>
            <el-descriptions-item label="ResourceVersion" :span="2"><span class="mono">{{ selected?.resource_version }}</span></el-descriptions-item>
          </el-descriptions>
        </el-tab-pane>

        <el-tab-pane v-if="!isEventHistory" label="YAML" name="yaml">
          <div class="tab-toolbar">
            <span>修改时将携带 ResourceVersion，避免覆盖并发变更。</span>
            <div>
              <el-button v-if="canEditYaml && !yamlEditing" @click="yamlEditing = true">编辑 YAML</el-button>
              <template v-if="yamlEditing">
                <el-button @click="cancelYamlEdit">取消</el-button>
                <el-button :loading="saving" @click="saveYaml(true)">Dry Run</el-button>
                <el-button type="primary" :loading="saving" @click="saveYaml(false)">保存</el-button>
              </template>
            </div>
          </div>
          <el-input v-if="yamlEditing" v-model="yamlDraft" type="textarea" :rows="28" class="yaml-editor" />
          <pre v-else class="yaml-viewer">{{ detail?.yaml }}</pre>
        </el-tab-pane>

        <el-tab-pane v-if="!isEventHistory" label="Labels" name="labels">
          <KeyValueTable :data="selected?.labels || {}" empty-text="没有 Labels" />
        </el-tab-pane>
        <el-tab-pane v-if="!isEventHistory" label="Annotations" name="annotations">
          <KeyValueTable :data="selected?.annotations || {}" empty-text="没有 Annotations" />
        </el-tab-pane>
        <el-tab-pane v-if="conditionResources.includes(config.key)" label="Conditions" name="conditions">
          <div v-if="config.key === 'nodes'" class="capacity-grid">
            <section><h4>Capacity</h4><KeyValueTable :data="detail?.manifest?.status?.capacity || {}" empty-text="没有 Capacity 数据" /></section>
            <section><h4>Allocatable</h4><KeyValueTable :data="detail?.manifest?.status?.allocatable || {}" empty-text="没有 Allocatable 数据" /></section>
          </div>
          <el-table :data="detail?.manifest?.status?.conditions || []" max-height="430">
            <el-table-column prop="type" label="Condition" width="180" />
            <el-table-column prop="status" label="状态" width="100"><template #default="{row}"><StatusTag :status="row.status" /></template></el-table-column>
            <el-table-column prop="reason" label="Reason" width="200" />
            <el-table-column prop="message" label="Message" min-width="280" show-overflow-tooltip />
            <el-table-column prop="lastTransitionTime" label="Last Transition" width="190" />
          <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
        </el-tab-pane>
        <el-tab-pane v-if="!isEventHistory" label="Events" name="events">
          <el-table :data="relatedEvents" v-loading="(eventsLoading) || pageQueryState.loading" max-height="520">
            <el-table-column prop="type" label="类型" width="90" />
            <el-table-column prop="reason" label="原因" width="160" />
            <el-table-column prop="message" label="消息" min-width="300" show-overflow-tooltip />
            <el-table-column prop="event_time" label="时间" width="190" />
          <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
        </el-tab-pane>
        <el-tab-pane v-if="!isEventHistory" label="关联资源" name="related">
          <div v-loading="relatedLoading" class="related-groups">
            <section v-for="(items, group) in relatedGroups" :key="group" class="related-group">
              <header><strong>{{ relatedGroupLabel(String(group)) }}</strong><span>{{ items.length }} 项</span></header>
              <el-table :data="items" size="small" max-height="320">
                <el-table-column
                  v-for="column in relatedColumns(String(group))"
                  :key="column.key"
                  :prop="column.key"
                  :label="column.label"
                  :min-width="column.width || 120"
                  show-overflow-tooltip
                >
                  <template #default="{ row }">{{ displayValue(row, column) }}</template>
                </el-table-column>
              <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
            </section>
            <div v-if="!relatedLoading && !Object.keys(relatedGroups).length" class="kv-empty">当前资源没有可解析的关联对象</div>
          </div>
        </el-tab-pane>
        <el-tab-pane v-if="config.key === 'deployments'" label="Revision History" name="revision-history">
          <el-table :data="relatedHistory" v-loading="(relatedLoading) || pageQueryState.loading" max-height="520">
            <el-table-column prop="revision" label="Revision" width="100" />
            <el-table-column prop="name" label="ReplicaSet" min-width="220" />
            <el-table-column prop="replicas" label="Replicas" width="100" />
            <el-table-column prop="ready_replicas" label="Ready" width="90" />
            <el-table-column prop="images" label="Images" min-width="260"><template #default="{ row }">{{ (row.images || []).join(', ') || '-' }}</template></el-table-column>
            <el-table-column prop="created_at" label="创建时间" width="190" />
          <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
        </el-tab-pane>
        <el-tab-pane v-if="config.key === 'secrets' && canReveal" label="Secret 内容" name="secret-content">
          <el-alert type="warning" :closable="false" show-icon title="敏感内容仅向授权管理员展示；响应禁止缓存，关闭详情后立即从页面内存清除。" />
          <div v-loading="secretLoading"><pre class="yaml-viewer secret-viewer">{{ secretYaml || '切换到本页后受控读取 Secret。' }}</pre></div>
        </el-tab-pane>
        <el-tab-pane v-if="config.key === 'pods' && canLogs" label="Logs" name="logs">
          <div class="log-toolbar">
            <el-select v-model="logContainer" placeholder="选择容器" clearable>
              <el-option v-for="item in podContainers" :key="item" :label="item" :value="item" />
            </el-select>
            <el-input-number v-model="tailLines" :min="10" :max="5000" :step="100" />
            <el-checkbox v-model="previousLogs" :disabled="logStreamWanted">Previous</el-checkbox>
            <el-checkbox v-model="logAutoScroll">自动滚动</el-checkbox>
            <span class="log-status" :class="logStreamStatus"><i />{{ logStreamStatusLabel }}</span>
            <el-button :loading="logsLoading" @click="loadLogs">读取最近日志</el-button>
            <el-button v-if="!logStreamWanted" type="primary" @click="startLogStream(true)">实时跟随</el-button>
            <el-button v-else type="danger" plain @click="stopLogStream">停止跟随</el-button>
            <el-button :loading="logDownloading" @click="downloadLogs"><el-icon><Download /></el-icon>下载</el-button>
            <el-button text @click="clearLogs">清空</el-button>
          </div>
          <pre ref="logViewerEl" class="log-viewer">{{ logContent || '选择容器后读取最近日志，或启动实时跟随。' }}</pre>
        </el-tab-pane>
        <el-tab-pane v-if="config.key === 'pods' && canExec" label="Exec" name="exec">
          <div class="exec-warning">
            <el-icon><WarningFilled /></el-icon>
            <span>终端输入和执行命令将写入安全审计。关闭详情抽屉会立即断开会话。</span>
          </div>
          <div class="log-toolbar">
            <el-select v-model="execContainer" placeholder="选择容器" clearable>
              <el-option v-for="item in podContainers" :key="item" :label="item" :value="item" />
            </el-select>
            <el-select v-model="execShell" class="shell-select">
              <el-option label="/bin/sh" value="/bin/sh" />
              <el-option label="/bin/bash" value="/bin/bash" />
            </el-select>
            <span class="exec-status" :class="execStatus">{{ execStatusLabel }}</span>
            <el-button v-if="execStatus !== 'connected'" type="primary" :loading="execStatus === 'connecting'" @click="startExec">连接终端</el-button>
            <el-button v-else type="danger" plain @click="stopExec">断开</el-button>
          </div>
          <div ref="execTerminalEl" class="exec-terminal" />
        </el-tab-pane>
      </el-tabs>
    </el-drawer>

    <el-dialog v-model="createVisible" :title="`创建 ${config.kind}`" width="min(820px, 92vw)" destroy-on-close>
      <el-alert type="info" :closable="false" show-icon title="先执行 Dry Run 验证，再提交到 Kubernetes API。" />
      <el-input v-model="createYaml" type="textarea" :rows="24" class="yaml-editor create-editor" />
      <template #footer>
        <el-button @click="createVisible = false">取消</el-button>
        <el-button :loading="saving" @click="submitCreate(true)">Dry Run</el-button>
        <el-button type="primary" :loading="saving" @click="submitCreate(false)">创建</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="exportHistoryVisible" title="Kubernetes 全量导出记录" width="min(1120px, 96vw)">
      <DataTableCard>
        <el-table class="list-data-table" :data="exportHistory" v-loading="(exportHistoryLoading) || pageQueryState.loading" max-height="520">
        <el-table-column prop="resource_key" label="资源" width="150" />
        <el-table-column prop="namespace" label="Namespace" width="160"><template #default="{ row }">{{ row.namespace || '全部' }}</template></el-table-column>
        <el-table-column v-bind="listColumns.status" prop="status" label="状态"><template #default="{ row }"><el-tag :type="exportStatusType(row.status)">{{ exportStatusLabel(row.status) }}</el-tag></template></el-table-column>
        <el-table-column label="进度" width="130"><template #default="{ row }">{{ row.exported_items || 0 }} / {{ row.scanned_items || 0 }}</template></el-table-column>
        <el-table-column prop="file_size" label="文件大小" width="120"><template #default="{ row }">{{ formatBytes(row.file_size) }}</template></el-table-column>
        <el-table-column v-bind="listColumns.date" prop="created_at" label="创建时间"><template #default="{ row }">{{ row.created_at ? new Date(row.created_at).toLocaleString() : '-' }}</template></el-table-column>
        <el-table-column prop="error_message" label="错误" min-width="220" show-overflow-tooltip />
        <el-table-column v-bind="listColumns.action" label="操作" fixed="right">
          <template #default="{ row }">
            <TableActions :actions="exportActions(row)" />
            <span v-if="row.status === 'cancelling'" class="muted">正在安全中止</span>
          </template>
        </el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
      </DataTableCard>
      <template #footer><el-button @click="loadExportHistory">刷新</el-button><el-button @click="exportHistoryVisible = false">关闭</el-button></template>
    </el-dialog>
  </section>
</template>

<script setup lang="ts">
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import { computed, defineComponent, h, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Box, Delete, Document, Download, Edit, Plus, Refresh, Search, SwitchButton, View, WarningFilled } from '@element-plus/icons-vue'
import PageHeader from '@/components/common/PageHeader.vue'
import TableActions from '@/components/common/TableActions.vue'
import { useAuthStore } from '@/stores/auth'
import * as k8sApi from '@/api/kubernetes'
import { Terminal } from 'xterm'
import { FitAddon } from 'xterm-addon-fit'
import 'xterm/css/xterm.css'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import StatusTag from '@/components/common/StatusTag.vue'
const pageQueryState = usePageQuery()


const KeyValueTable = defineComponent({
  props: { data: { type: Object, default: () => ({}) }, emptyText: { type: String, default: '暂无数据' } },
  setup(props) {
    return () => h('div', { class: 'kv-table' }, Object.keys(props.data).length
      ? Object.entries(props.data).map(([key, value]) => h('div', { class: 'kv-row' }, [
          h('code', key), h('span', typeof value === 'string' ? value : JSON.stringify(value)),
        ]))
      : [h('div', { class: 'kv-empty' }, props.emptyText)])
  },
})

type Column = { key: string; label: string; width?: number; mono?: boolean; sortable?: boolean; formatter?: (row: any) => string }

const resourceConfigs: Record<string, any> = {
  nodes: { key: 'nodes', kind: 'Node', title: '节点管理', icon: 'Cpu', description: '查看节点健康、容量、运行时与实时指标', namespaced: false, creatable: false, columns: [
    { key: 'name', label: '节点名称', width: 210, mono: true }, { key: 'status', label: '状态', width: 105 },
    { key: 'internal_ip', label: 'Internal IP', width: 145, mono: true }, { key: 'cpu_usage', label: 'CPU 使用', width: 145, formatter: formatCpuUsage },
    { key: 'memory_usage', label: '内存使用', width: 165, formatter: formatMemoryUsage }, { key: 'cpu', label: 'CPU 容量', width: 95 },
    { key: 'memory', label: '内存容量', width: 110 }, { key: 'kubelet_version', label: 'Kubelet', width: 120 },
    { key: 'container_runtime', label: 'Container Runtime', width: 190 }, { key: 'os_image', label: 'OS', width: 220 },
    { key: 'kernel_version', label: 'Kernel', width: 180 }, { key: 'age_seconds', label: 'Age', width: 100 },
  ]},
  namespaces: { key: 'namespaces', kind: 'Namespace', title: 'Namespace 管理', icon: 'FolderOpened', description: '集群命名空间与隔离边界', namespaced: false, creatable: true, columns: [
    { key: 'name', label: 'Namespace', width: 220, mono: true }, { key: 'status', label: '状态', width: 110 },
    { key: 'labels', label: 'Labels', width: 300, sortable: false }, { key: 'annotations', label: 'Annotations', width: 300, sortable: false }, { key: 'age_seconds', label: 'Age', width: 110 },
  ]},
  pods: { key: 'pods', kind: 'Pod', title: 'Pod', icon: 'Box', description: '容器实例、调度位置、重启次数与日志', namespaced: true, creatable: true, columns: [
    { key: 'namespace', label: 'Namespace', width: 150, mono: true }, { key: 'name', label: 'Pod', width: 250, mono: true },
    { key: 'status', label: '状态', width: 115 }, { key: 'ready_ratio', label: 'Ready', width: 90, formatter: (r:any) => `${r.ready || 0}/${r.containers || 0}` },
    { key: 'restarts', label: 'Restarts', width: 95 }, { key: 'node', label: 'Node', width: 190, mono: true },
    { key: 'cpu_usage', label: 'CPU 使用', width: 115, formatter: formatCpuUsage }, { key: 'memory_usage', label: '内存使用', width: 125, formatter: formatMemoryUsage },
    { key: 'pod_ip', label: 'Pod IP', width: 130, mono: true }, { key: 'age_seconds', label: 'Age', width: 100 },
  ]},
  deployments: workloadConfig('deployments', 'Deployment', 'Deployment', true),
  statefulsets: workloadConfig('statefulsets', 'StatefulSet', 'StatefulSet', true),
  daemonsets: workloadConfig('daemonsets', 'DaemonSet', 'DaemonSet', false),
  replicasets: workloadConfig('replicasets', 'ReplicaSet', 'ReplicaSet', true),
  jobs: { key: 'jobs', kind: 'Job', title: 'Job', icon: 'Tickets', description: '一次性批处理任务', namespaced: true, creatable: true, columns: [
    { key: 'namespace', label: 'Namespace', width: 150, mono: true }, { key: 'name', label: 'Job', width: 250, mono: true },
    { key: 'status', label: '状态', width: 110 }, { key: 'active', label: 'Active', width: 90 }, { key: 'succeeded', label: 'Succeeded', width: 100 },
    { key: 'failed', label: 'Failed', width: 90 }, { key: 'age_seconds', label: 'Age', width: 100 },
  ]},
  cronjobs: { key: 'cronjobs', kind: 'CronJob', title: 'CronJob', icon: 'Clock', description: '周期性批处理任务', namespaced: true, creatable: true, columns: [
    { key: 'namespace', label: 'Namespace', width: 150, mono: true }, { key: 'name', label: 'CronJob', width: 240, mono: true },
    { key: 'status', label: '状态', width: 110 }, { key: 'schedule', label: 'Schedule', width: 150, mono: true },
    { key: 'active', label: 'Active', width: 90 }, { key: 'last_schedule_time', label: 'Last Schedule', width: 190 }, { key: 'age_seconds', label: 'Age', width: 100 },
  ]},
  services: { key: 'services', kind: 'Service', title: 'Service', icon: 'Connection', description: '服务发现与负载均衡入口', namespaced: true, creatable: true, columns: [
    { key: 'namespace', label: 'Namespace', width: 150, mono: true }, { key: 'name', label: 'Service', width: 220, mono: true },
    { key: 'type', label: 'Type', width: 130 }, { key: 'cluster_ip', label: 'Cluster IP', width: 140, mono: true },
    { key: 'external_ips', label: 'External IP', width: 180 }, { key: 'ports', label: 'Ports', width: 240, sortable: false, formatter: formatPorts },
    { key: 'age_seconds', label: 'Age', width: 100 },
  ]},
  endpoints: { key: 'endpoints', kind: 'Endpoints', title: 'Endpoints', icon: 'Link', description: '服务后端地址与端口映射', namespaced: true, creatable: false, deletable: false, columns: [
    { key: 'namespace', label: 'Namespace', width: 150 }, { key: 'name', label: 'Endpoints', width: 240 },
    { key: 'addresses', label: 'Addresses', width: 360 }, { key: 'ports', label: 'Ports', width: 260, sortable: false }, { key: 'age_seconds', label: 'Age', width: 100 },
  ]},
  endpointslices: simpleConfig('endpointslices', 'EndpointSlice', 'EndpointSlice', '服务后端端点与就绪状态', true, [
    { key: 'namespace', label: 'Namespace', width: 150 }, { key: 'name', label: 'EndpointSlice', width: 240 },
    { key: 'addresses', label: 'Addresses', width: 300 }, { key: 'age_seconds', label: 'Age', width: 100 },
  ]),
  ingresses: { key: 'ingresses', kind: 'Ingress', title: 'Ingress', icon: 'Share', description: '七层路由、域名与后端服务', namespaced: true, creatable: true, columns: [
    { key: 'namespace', label: 'Namespace', width: 150, mono: true }, { key: 'name', label: 'Ingress', width: 220, mono: true },
    { key: 'class', label: 'Class', width: 130 }, { key: 'hosts', label: 'Hosts', width: 240 }, { key: 'paths', label: 'Paths', width: 180 },
    { key: 'address', label: 'Address', width: 180, mono: true }, { key: 'age_seconds', label: 'Age', width: 100 },
  ]},
  networkpolicies: simpleConfig('networkpolicies', 'NetworkPolicy', 'NetworkPolicy', 'Pod网络访问控制策略', true, [
    { key: 'namespace', label: 'Namespace', width: 150 }, { key: 'name', label: 'NetworkPolicy', width: 250 },
    { key: 'policy_types', label: 'Policy Types', width: 200 }, { key: 'age_seconds', label: 'Age', width: 100 },
  ]),
  persistentvolumes: simpleConfig('persistentvolumes', 'PersistentVolume', 'PV', '集群持久卷与回收策略', false, [
    { key: 'name', label: 'PV', width: 250 }, { key: 'capacity', label: 'Capacity', width: 110 }, { key: 'status', label: '状态', width: 110 },
    { key: 'reclaim_policy', label: 'Reclaim Policy', width: 140 }, { key: 'storage_class', label: 'StorageClass', width: 170 },
    { key: 'claim', label: 'Claim', width: 250 }, { key: 'age_seconds', label: 'Age', width: 100 },
  ]),
  persistentvolumeclaims: simpleConfig('persistentvolumeclaims', 'PersistentVolumeClaim', 'PVC', '命名空间持久卷声明', true, [
    { key: 'namespace', label: 'Namespace', width: 150 }, { key: 'name', label: 'PVC', width: 240 }, { key: 'status', label: '状态', width: 110 },
    { key: 'volume', label: 'PV', width: 230 }, { key: 'capacity', label: 'Capacity', width: 110 },
    { key: 'storage_class', label: 'StorageClass', width: 170 }, { key: 'age_seconds', label: 'Age', width: 100 },
  ]),
  storageclasses: simpleConfig('storageclasses', 'StorageClass', 'StorageClass', '动态存储供应与绑定策略', false, [
    { key: 'name', label: 'StorageClass', width: 240 }, { key: 'provisioner', label: 'Provisioner', width: 280 },
    { key: 'default', label: 'Default', width: 100 }, { key: 'reclaim_policy', label: 'Reclaim Policy', width: 140 },
    { key: 'volume_binding_mode', label: 'Binding Mode', width: 190 }, { key: 'age_seconds', label: 'Age', width: 100 },
  ]),
  configmaps: simpleConfig('configmaps', 'ConfigMap', 'ConfigMap', '非敏感配置数据', true, [
    { key: 'namespace', label: 'Namespace', width: 150 }, { key: 'name', label: 'ConfigMap', width: 260 },
    { key: 'data_keys', label: 'Data Keys', width: 360 }, { key: 'age_seconds', label: 'Age', width: 100 },
  ]),
  secrets: simpleConfig('secrets', 'Secret', 'Secret', '敏感配置元数据，内容默认脱敏', true, [
    { key: 'namespace', label: 'Namespace', width: 150 }, { key: 'name', label: 'Secret', width: 260 },
    { key: 'type', label: 'Type', width: 240 }, { key: 'data_keys', label: 'Data Keys', width: 300 }, { key: 'age_seconds', label: 'Age', width: 100 },
  ]),
  events: { key: 'events', kind: 'Event', title: 'Events', icon: 'Bell', description: 'Kubernetes实时事件流', namespaced: true, creatable: false, deletable: false, columns: [
    { key: 'namespace', label: 'Namespace', width: 150 }, { key: 'type', label: '类型', width: 90 }, { key: 'object', label: '对象', width: 220 },
    { key: 'reason', label: '原因', width: 160 }, { key: 'message', label: '消息', width: 420, sortable: false },
    { key: 'count', label: 'Count', width: 85 }, { key: 'event_time', label: '时间', width: 190 },
  ]},
  argocdapplications: { key: 'argocdapplications', kind: 'Application', title: 'ArgoCD Applications', icon: 'Compass', description: '直接读取 argoproj.io Application CRD', namespaced: true, creatable: true, columns: [
    { key: 'namespace', label: 'Namespace', width: 150 }, { key: 'name', label: 'Application', width: 240 },
    { key: 'sync_status', label: 'Sync', width: 110 }, { key: 'health_status', label: 'Health', width: 110 },
    { key: 'repo_url', label: 'Repository', width: 300 }, { key: 'target_revision', label: 'Revision', width: 130 },
    { key: 'destination_namespace', label: 'Destination', width: 160 }, { key: 'age_seconds', label: 'Age', width: 100 },
  ]},
}

function workloadConfig(key: string, kind: string, title: string, scalable: boolean) {
  const daemon = key === 'daemonsets'
  return { key, kind, title, icon: 'Operation', description: `${kind}副本、镜像与发布状态`, namespaced: true, creatable: true, scalable, restartable: key !== 'replicasets', columns: [
    { key: 'namespace', label: 'Namespace', width: 150, mono: true }, { key: 'name', label: kind, width: 250, mono: true },
    { key: 'status', label: '状态', width: 115 },
    daemon ? { key: 'desired', label: 'Desired', width: 95 } : { key: 'replicas', label: 'Replicas', width: 95 },
    daemon ? { key: 'ready', label: 'Ready', width: 90 } : { key: 'ready_replicas', label: 'Ready', width: 90 },
    { key: 'images', label: 'Images', width: 320, sortable: false }, { key: 'age_seconds', label: 'Age', width: 100 },
  ] }
}

function simpleConfig(key: string, kind: string, title: string, description: string, namespaced: boolean, columns: Column[]) {
  return { key, kind, title, icon: 'Grid', description, namespaced, creatable: true, columns }
}

function formatPorts(row: any) {
  return (row.ports || []).map((port:any) => `${port.port}${port.nodePort ? `:${port.nodePort}` : ''}/${port.protocol || 'TCP'}`).join(', ') || '-'
}

function formatCpuUsage(row:any) {
  const value = row.usage?.cpu_millicores
  if (value == null) return '—'
  const amount = value >= 1000 ? `${(value / 1000).toFixed(2)} cores` : `${Number(value.toFixed?.(1) ?? value)}m`
  return row.usage?.cpu_percent == null ? amount : `${amount} · ${row.usage.cpu_percent}%`
}

function formatMemoryUsage(row:any) {
  const value = row.usage?.memory_bytes
  if (value == null) return '—'
  const units = ['B', 'KiB', 'MiB', 'GiB', 'TiB']
  let size = Number(value)
  let unit = 0
  while (size >= 1024 && unit < units.length - 1) { size /= 1024; unit += 1 }
  const amount = `${size.toFixed(unit >= 2 ? 1 : 0)} ${units[unit]}`
  return row.usage?.memory_percent == null ? amount : `${amount} · ${row.usage.memory_percent}%`
}

const route = useRoute()
const auth = useAuthStore()
const config = computed(() => resourceConfigs[String(route.meta.k8sResource)] || resourceConfigs.pods)
const conditionResources = ['nodes', 'pods', 'deployments', 'statefulsets', 'daemonsets', 'replicasets', 'jobs']
const canManage = computed(() => auth.user?.role === 'admin' || (auth.user?.permissions || []).includes('k8s:manage'))
const canLogs = computed(() => auth.user?.role === 'admin' || (auth.user?.permissions || []).includes('k8s:logs'))
const canExec = computed(() => auth.user?.role === 'admin' || (auth.user?.permissions || []).includes('k8s:exec'))
const canReveal = computed(() => auth.user?.role === 'admin' || (auth.user?.permissions || []).includes('k8s:secret_reveal'))
const canSync = computed(() => auth.user?.role === 'admin' || (auth.user?.permissions || []).includes('k8s:sync'))
const canEditYaml = computed(() => canManage.value && config.value.key !== 'secrets' && config.value.key !== 'events' && config.value.key !== 'nodes')
const clusters = ref<any[]>([])
const clusterId = ref<number | null>(null)
const namespaces = ref<any[]>([])
const namespace = ref('')
const keyword = ref('')
const statusFilter = ref('')
const labelSelector = ref('')
const fieldSelector = ref('')
const sortBy = ref('')
const sortOrder = ref<'asc' | 'desc'>('asc')
const rows = ref<any[]>([])
const loading = ref(false)
const loadError = ref('')
const metricsStatus = ref<any>(null)
const observedAt = ref('')
const pageSize = ref(100)
const nextCursor = ref('')
const currentCursor = ref('')
const cursorHistory = ref<string[]>([])
const remainingItemCount = ref<number | null>(null)
const refreshSeconds = ref(-1)
const resourceVersion = ref('')
const watchStatus = ref('idle')
let watchController: AbortController | null = null
let watchReconnectTimer: number | undefined
let watchRetry = 0
const eventRange = ref(0)
const collectingEvents = ref(false)
const exporting = ref(false)
const exportHistoryVisible = ref(false)
const exportHistoryLoading = ref(false)
const exportHistory = ref<any[]>([])
const exportActionTaskNo = ref('')
let refreshTimer: number | undefined
let metricsTimer: number | undefined

const detailVisible = ref(false)
const detailLoading = ref(false)
const selected = ref<any>(null)
const detail = ref<any>(null)
const detailTab = ref('basic')
const relatedEvents = ref<any[]>([])
const eventsLoading = ref(false)
const relatedLoading = ref(false)
const relatedGroups = ref<Record<string, any[]>>({})
const relatedHistory = ref<any[]>([])
const secretLoading = ref(false)
const secretYaml = ref('')
const yamlEditing = ref(false)
const yamlDraft = ref('')
const saving = ref(false)
const createVisible = ref(false)
const createYaml = ref('')
const logContainer = ref('')
const tailLines = ref(500)
const previousLogs = ref(false)
const logContent = ref('')
const logsLoading = ref(false)
const logDownloading = ref(false)
const logAutoScroll = ref(true)
const logStreamWanted = ref(false)
const logStreamStatus = ref('idle')
const logViewerEl = ref<HTMLElement | null>(null)
let logStreamController: AbortController | null = null
let logReconnectTimer: number | undefined
let logRetry = 0
let logCursor = ''
const seenLogEntries = new Set<string>()
const execTerminalEl = ref<HTMLElement | null>(null)
const execContainer = ref('')
const execShell = ref('/bin/sh')
const execStatus = ref('idle')
let execSocket: WebSocket | null = null
let terminal: Terminal | null = null
let fitAddon: FitAddon | null = null
let resizeObserver: ResizeObserver | null = null

const filteredRows = computed(() => {
  const normalized = keyword.value.trim().toLowerCase()
  return rows.value.filter((row) => {
    if (statusFilter.value && row.status !== statusFilter.value) return false
    return !normalized
      || String(row.name || '').toLowerCase().includes(normalized)
      || String(row.namespace || '').toLowerCase().includes(normalized)
  })
})
const knownStatuses:Record<string,string[]> = {
  nodes: ['Ready', 'NotReady'], namespaces: ['Active', 'Terminating'],
  pods: ['Running', 'Pending', 'Succeeded', 'Failed', 'Unknown'],
  deployments: ['Ready', 'Progressing'], statefulsets: ['Ready', 'Progressing'],
  daemonsets: ['Ready', 'Progressing'], replicasets: ['Ready', 'Progressing'],
  jobs: ['Running', 'Complete', 'Failed'], cronjobs: ['Active', 'Suspended'],
  persistentvolumes: ['Available', 'Bound', 'Released', 'Failed', 'Pending'],
  persistentvolumeclaims: ['Pending', 'Bound', 'Lost'], events: ['Normal', 'Warning'],
}
const statusOptions = computed(() => [...new Set([
  ...(knownStatuses[config.value.key] || []),
  ...rows.value.map((row) => row.status).filter(Boolean),
])].sort())
const pageNumber = computed(() => cursorHistory.value.length + 1)
const isEventHistory = computed(() => config.value.key === 'events' && eventRange.value > 0)
const headerDescription = computed(() => isEventHistory.value
  ? `${config.value.description} · 短期审计快照，资源真源仍为 Kubernetes API`
  : `${config.value.description} · 数据直接来自 Kubernetes API`)
const emptyHint = computed(() => isEventHistory.value
  ? `最近 ${eventRange.value === 168 ? '7 天' : '24 小时'}没有已采集事件，可执行“采集 Events”后重试。`
  : '数据已从 Kubernetes API 实时读取，可调整筛选条件后重试。')
const observedLabel = computed(() => observedAt.value ? `观测于 ${new Date(observedAt.value).toLocaleTimeString()}` : '等待实时数据')
function resourceColumnLayout(column: Column) {
  switch (column.key) {
    case 'name': return listColumns.name
    case 'namespace': return listColumns.key
    case 'status': return listColumns.statusWide
    case 'event_time':
    case 'last_schedule_time': return listColumns.date
    case 'pod_ip':
    case 'cluster_ip':
    case 'address': return listColumns.location
    case 'age_seconds':
    case 'restarts':
    case 'ready_ratio':
    case 'replicas':
    case 'ready_replicas': return listColumns.quantity
    default: return { minWidth: column.width || 120 }
  }
}

const detailColumns = computed(() => config.value.columns.filter((column:Column) => !['labels'].includes(column.key)))
const podContainers = computed(() => (detail.value?.manifest?.spec?.containers || []).map((item:any) => item.name))
const execStatusLabel = computed(() => ({ idle: '未连接', connecting: '连接中', connected: '已连接', closed: '已断开', failed: '连接失败' }[execStatus.value] || execStatus.value))
const logStreamStatusLabel = computed(() => ({ idle: '未跟随', connecting: '连接中', connected: '实时', retrying: '重连中', failed: '连接失败' }[logStreamStatus.value] || logStreamStatus.value))
const watchStatusLabel = computed(() => ({ idle: 'WATCH', connecting: '连接中', connected: '实时', retrying: '重连中', failed: '已降级' }[watchStatus.value] || watchStatus.value))

async function loadClusters() {
  return pageQueryState.run("loadClusters", async (_isCurrentQuery) => {
clusters.value=[]


  const data:any = await k8sApi.listClusters()
 if (!_isCurrentQuery()) return;

  clusters.value = data?.items || []
  if (route.query.cluster_id != null) {
    const raw = route.query.cluster_id
    const requested = typeof raw === 'string' && /^[1-9]\d*$/.test(raw) ? Number(raw) : null
    clusterId.value = clusters.value.find((item:any) => item.id === requested)?.id ?? null
    if (!clusterId.value) loadError.value = '指定集群不存在或当前账号无权访问。'
  } else if (!clusters.value.some((item:any) => item.id === clusterId.value)) {
    clusterId.value = clusters.value[0]?.id ?? null
  }

  })
}

async function loadNamespaces() {
  return pageQueryState.run("loadNamespaces", async (_isCurrentQuery) => {
namespaces.value=[]


  if (!clusterId.value || !config.value.namespaced) return
  try {
    const data:any = await k8sApi.listResources(clusterId.value, 'namespaces', { limit: 500 })
 if (!_isCurrentQuery()) return;

    namespaces.value = data.items || []
    const selectedCluster = clusters.value.find((item) => item.id === clusterId.value)
    const scope = selectedCluster?.access_scope
    if (scope && !scope.all_namespaces && config.value.namespaced) {
      const allowed = new Set(scope.namespaces || [])
      if (!namespace.value || !allowed.has(namespace.value)) {
        namespace.value = namespaces.value[0]?.name || ''
      }
    }
  } catch (queryCause) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadNamespaces", queryCause);

    namespaces.value = []
  }

  })
}

async function refresh(resetCursor = false) {
 return pageQueryState.run('refresh',async _isCurrentQuery=>{
rows.value=[];cursorHistory.value=[]

rows.value=[];nextCursor.value="";remainingItemCount.value=null

  if (!clusterId.value) return
  if (keyword.value.trim()) stopWatch()
  if (resetCursor) {
    currentCursor.value = ''
    cursorHistory.value = []
  }
  loading.value = true
  loadError.value = ''
  try {
    const commonParams = {
      namespace: config.value.namespaced ? namespace.value || undefined : undefined,
      keyword: keyword.value || undefined,
      status: statusFilter.value || undefined,
      sort_by: sortBy.value || undefined,
      sort_order: sortBy.value ? sortOrder.value : undefined,
      label_selector: labelSelector.value || undefined,
      field_selector: fieldSelector.value || undefined,
      limit: pageSize.value,
    }
    const data:any = isEventHistory.value
      ? await k8sApi.listEventHistory(clusterId.value, {
          ...commonParams,
          hours: eventRange.value,
          type: statusFilter.value || undefined,
          offset: Number(currentCursor.value || 0),
        })
      : await k8sApi.listResources(clusterId.value, config.value.key, {
          ...commonParams,
          continue_token: currentCursor.value || undefined,
          include_metrics: ['nodes', 'pods'].includes(config.value.key),
        })
if(!_isCurrentQuery())return;

    rows.value = data.items || []
    nextCursor.value = data.continue_token || ''
    remainingItemCount.value = data.remaining_item_count ?? null
    observedAt.value = data.observed_at
    resourceVersion.value = data.resource_version || ''
    metricsStatus.value = data.metrics || null
  } catch (error:any) {
if(!_isCurrentQuery())return;pageQueryState.fail('refresh',error);

    rows.value=[];nextCursor.value='';loadError.value = error.response?.data?.message || error.message || '读取 Kubernetes API 失败'
  } finally {
    if(_isCurrentQuery()){loading.value = false
    if (refreshSeconds.value === -1 && !loadError.value) startWatch()}
  }

 })
}

async function refreshMetrics() {
  if (!clusterId.value || !['nodes', 'pods'].includes(config.value.key) || isEventHistory.value || loading.value) return
  try {
    const data:any = await k8sApi.listResources(clusterId.value, config.value.key, {
      namespace: config.value.namespaced ? namespace.value || undefined : undefined,
      keyword: keyword.value || undefined,
      status: statusFilter.value || undefined,
      sort_by: sortBy.value || undefined,
      sort_order: sortBy.value ? sortOrder.value : undefined,
      label_selector: labelSelector.value || undefined,
      field_selector: fieldSelector.value || undefined,
      limit: pageSize.value,
      continue_token: currentCursor.value || undefined,
      include_metrics: true,
    })
    const usageByUid = new Map((data.items || []).map((item:any) => [item.uid, item.usage]))
    rows.value.forEach((item) => {
      if (usageByUid.has(item.uid)) item.usage = usageByUid.get(item.uid)
    })
    metricsStatus.value = data.metrics || null
  } catch (error:any) {
    metricsStatus.value = {
      available: false,
      reason: 'metrics_refresh_failed',
      message: error.response?.data?.message || error.message || '实时指标刷新失败',
    }
  }
}

async function handleClusterChange() {
  pageQueryState.clear('refresh');rows.value=[];stopWatch()
  namespace.value = ''
  await loadNamespaces()
  await refresh(true)
}

async function nextPage() {
  if (!nextCursor.value) return
  cursorHistory.value.push(currentCursor.value)
  currentCursor.value = nextCursor.value
  await refresh(false)
}

async function previousPage() {
  if (!cursorHistory.value.length) return
  currentCursor.value = cursorHistory.value.pop() || ''
  await refresh(false)
}

async function handleSortChange({ prop, order }: { prop?: string; order?: string | null }) {
  sortBy.value = order && prop ? prop : ''
  sortOrder.value = order === 'descending' ? 'desc' : 'asc'
  await refresh(true)
}

function clearAdvancedFilters() {
  labelSelector.value = ''
  fieldSelector.value = ''
  refresh(true)
}

async function openDetail(row:any) {
 return pageQueryState.run('openDetail',async _isCurrentQuery=>{
relatedEvents.value=[];relatedHistory.value=[]

detail.value=null

  stopLogStream()
  selected.value = row
  detailVisible.value = true
  detailLoading.value = true
  detailTab.value = 'basic'
  yamlEditing.value = false
  relatedEvents.value = []
  relatedGroups.value = {}
  relatedHistory.value = []
  secretYaml.value = ''
  logContent.value = ''
  logContainer.value = ''
  execContainer.value = ''
  try {
    if (isEventHistory.value) {
      selected.value = row
      detail.value = { summary: row, source: 'event-history' }
      return
    }
    {const _queriedValue0 = await k8sApi.getResource(clusterId.value, config.value.key, row.name, { namespace: row.namespace || undefined });
 if (!_isCurrentQuery()) return;
 detail.value = _queriedValue0;}
if(!_isCurrentQuery())return;

    yamlDraft.value = detail.value.yaml
    selected.value = { ...row, ...(detail.value.summary || {}) }
    if (config.value.key === 'pods') {
      logContainer.value = podContainers.value[0] || ''
      execContainer.value = podContainers.value[0] || ''
    }
  } finally {
    if(_isCurrentQuery())detailLoading.value = false
  }

 })
}

async function collectEvents() {
  if (!clusterId.value || collectingEvents.value) return
  collectingEvents.value = true
  try {
    const result:any = await k8sApi.collectEventHistory(clusterId.value)
    ElMessage.success(`Events采集完成：新增 ${result.inserted || 0}，更新 ${result.updated || 0}`)
    await refresh(true)
  } finally {
    collectingEvents.value = false
  }
}

async function loadEvents() {
  return pageQueryState.run("loadEvents", async (_isCurrentQuery) => {
relatedEvents.value=[]


  if (!selected.value || eventsLoading.value) return
  eventsLoading.value = true
  try {
    const data:any = await k8sApi.listResources(clusterId.value, 'events', {
      namespace: selected.value.namespace || undefined,
      field_selector: `involvedObject.name=${selected.value.name}`,
      limit: 200,
    })
 if (!_isCurrentQuery()) return;

    relatedEvents.value = data.items || []
  } finally {
    eventsLoading.value = false
  }

  })
}

async function loadRelated() {
  return pageQueryState.run("loadRelated", async (_isCurrentQuery) => {
relatedHistory.value=[]


  if (!selected.value || relatedLoading.value) return
  relatedLoading.value = true
  try {
    const data:any = await k8sApi.getRelatedResources(
      clusterId.value, config.value.key, selected.value.name,
      { namespace: selected.value.namespace || undefined },
    )
 if (!_isCurrentQuery()) return;

    relatedGroups.value = data.groups || {}
    relatedHistory.value = data.history || []
  } finally { relatedLoading.value = false }

  })
}

async function loadSecretContent() {
  return pageQueryState.run("loadSecretContent", async (_isCurrentQuery) => {

  if (!selected.value || !canReveal.value || secretLoading.value || secretYaml.value) return
  secretLoading.value = true
  try {
    const data:any = await k8sApi.revealSecret(clusterId.value, selected.value.namespace, selected.value.name)
 if (!_isCurrentQuery()) return;

    secretYaml.value = data.yaml || ''
  } finally { secretLoading.value = false }

  })
}

function handleDetailTab(name:string) {
  if (name === 'events' && !relatedEvents.value.length) loadEvents()
  if ((name === 'related' || name === 'revision-history') && !Object.keys(relatedGroups.value).length && !relatedHistory.value.length) loadRelated()
  if (name === 'secret-content') loadSecretContent()
}

function handleDrawerClosed() {
  pageQueryState.clear('openDetail');detail.value=null;detailLoading.value=false
  stopLogStream()
  stopExec()
  secretYaml.value = ''
  relatedGroups.value = {}
  relatedHistory.value = []
}

function cancelYamlEdit() {
  yamlEditing.value = false
  yamlDraft.value = detail.value?.yaml || ''
}

async function saveYaml(dryRun:boolean) {
  saving.value = true
  try {
    await k8sApi.patchResource(clusterId.value, config.value.key, selected.value.name, {
      yaml_text: yamlDraft.value,
      resource_version: selected.value.resource_version,
      dry_run: dryRun,
    }, { namespace: selected.value.namespace || undefined })
    ElMessage.success(dryRun ? 'Dry Run 校验通过' : '资源已更新')
    if (!dryRun) {
      yamlEditing.value = false
      await openDetail(selected.value)
      await refresh(false)
    }
  } finally {
    saving.value = false
  }
}

function openCreate() {
  const targetNamespace = namespace.value || 'default'
  createYaml.value = `apiVersion: ${apiVersion(config.value.key)}\nkind: ${config.value.kind}\nmetadata:\n  name: change-me${config.value.namespaced ? `\n  namespace: ${targetNamespace}` : ''}\n${defaultSpec(config.value.key)}`
  createVisible.value = true
}

async function submitCreate(dryRun:boolean) {
  saving.value = true
  try {
    await k8sApi.createResource(clusterId.value, config.value.key, {
      yaml_text: createYaml.value,
      namespace: config.value.namespaced ? namespace.value || undefined : undefined,
      dry_run: dryRun,
    })
    ElMessage.success(dryRun ? 'Dry Run 校验通过' : '资源已创建')
    if (!dryRun) {
      createVisible.value = false
      await refresh(true)
    }
  } finally {
    saving.value = false
  }
}

async function removeResource(row:any) {
  await k8sApi.deleteResource(clusterId.value, config.value.key, row.name, {
    uid: row.uid,
    propagation_policy: 'Background',
  }, { namespace: row.namespace || undefined })
  ElMessage.success('删除请求已提交')
  await refresh(false)
}

async function scaleResource(row:any) {
  const result = await ElMessageBox.prompt('请输入目标副本数', `扩缩容 ${row.name}`, {
    inputValue: String(row.replicas ?? 1),
    inputPattern: /^\d+$/,
    inputErrorMessage: '请输入非负整数',
  })
  await k8sApi.scaleWorkload(clusterId.value, config.value.key, row.namespace, row.name, Number(result.value))
  ElMessage.success('扩缩容请求已提交')
  await refresh(false)
}

async function restartResource(row:any) {
  await ElMessageBox.confirm(`确认滚动重启 ${row.namespace}/${row.name}？`, '滚动重启', { type: 'warning' })
  await k8sApi.restartWorkload(clusterId.value, config.value.key, row.namespace, row.name)
  ElMessage.success('滚动重启请求已提交')
  await refresh(false)
}

async function loadLogs() {
  return pageQueryState.run("loadLogs", async (_isCurrentQuery) => {

  stopLogStream()
  logsLoading.value = true
  try {
    const data:any = await k8sApi.getPodLogs(clusterId.value, selected.value.namespace, selected.value.name, {
      container: logContainer.value || undefined,
      tail_lines: tailLines.value,
      previous: previousLogs.value,
      timestamps: true,
    })
 if (!_isCurrentQuery()) return;

    logContent.value = data.content || ''
  } finally {
    logsLoading.value = false
  }

  })
}

function clearLogConnection() {
  if (logReconnectTimer) window.clearTimeout(logReconnectTimer)
  logReconnectTimer = undefined
  logStreamController?.abort()
  logStreamController = null
}

function stopLogStream() {
  logStreamWanted.value = false
  clearLogConnection()
  logRetry = 0
  logStreamStatus.value = 'idle'
}

function clearLogs() {
  logContent.value = ''
  logCursor = ''
  seenLogEntries.clear()
}

function appendLogLine(line:string, cursor:string) {
  const entryKey = `${cursor}\u0000${line}`
  if (seenLogEntries.has(entryKey)) return
  seenLogEntries.add(entryKey)
  if (seenLogEntries.size > 10000) {
    const oldest = seenLogEntries.values().next().value
    if (oldest) seenLogEntries.delete(oldest)
  }
  if (cursor) logCursor = cursor
  logContent.value += `${line}\n`
  const maxCharacters = 5 * 1024 * 1024
  if (logContent.value.length > maxCharacters) {
    const cutAt = logContent.value.indexOf('\n', logContent.value.length - maxCharacters)
    logContent.value = `[前序日志已在浏览器端截断]\n${logContent.value.slice(cutAt >= 0 ? cutAt + 1 : -maxCharacters)}`
  }
  if (logAutoScroll.value) nextTick(() => {
    if (logViewerEl.value) logViewerEl.value.scrollTop = logViewerEl.value.scrollHeight
  })
}

function parseLogSseBlock(block:string) {
  let event = 'message'
  let id = ''
  const data:string[] = []
  for (const line of block.split('\n')) {
    if (line.startsWith('event:')) event = line.slice(6).trim()
    else if (line.startsWith('id:')) id = line.slice(3).trim()
    else if (line.startsWith('data:')) data.push(line.slice(5).trimStart())
  }
  return { event, id, data: data.join('\n') }
}

function scheduleLogReconnect() {
  if (!logStreamWanted.value || !detailVisible.value) return
  logRetry += 1
  logStreamStatus.value = logRetry >= 5 ? 'failed' : 'retrying'
  const delay = Math.min(30000, 1000 * 2 ** Math.min(logRetry, 5))
  logReconnectTimer = window.setTimeout(connectLogStream, delay)
}

async function connectLogStream() {
  if (!logStreamWanted.value || !selected.value || !clusterId.value || !auth.token) return
  logStreamController?.abort()
  const controller = new AbortController()
  logStreamController = controller
  logStreamStatus.value = logRetry ? 'retrying' : 'connecting'
  const base = import.meta.env.VITE_API_BASE || '/api'
  const url = new URL(
    `${base}/kubernetes/clusters/${clusterId.value}/pods/${encodeURIComponent(selected.value.namespace)}/${encodeURIComponent(selected.value.name)}/logs/stream`,
    window.location.origin,
  )
  if (logContainer.value) url.searchParams.set('container', logContainer.value)
  url.searchParams.set('tail_lines', String(tailLines.value))
  if (logCursor) url.searchParams.set('since_time', logCursor)
  try {
    const response = await fetch(url, {
      headers: { Authorization: `Bearer ${auth.token}`, Accept: 'text/event-stream' },
      cache: 'no-store',
      signal: controller.signal,
    })
    if (!response.ok || !response.body) throw new Error(`日志流连接失败: HTTP ${response.status}`)
    const reader = response.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''
    while (logStreamWanted.value) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      buffer = buffer.replaceAll('\r\n', '\n')
      let boundary = buffer.indexOf('\n\n')
      while (boundary >= 0) {
        const block = buffer.slice(0, boundary)
        buffer = buffer.slice(boundary + 2)
        const message = parseLogSseBlock(block)
        if (message.event === 'ready') {
          logStreamStatus.value = 'connected'
        } else if (message.event === 'log' && message.data) {
          const payload = JSON.parse(message.data)
          appendLogLine(String(payload.line || ''), message.id || String(payload.timestamp || ''))
          logRetry = 0
        } else if (message.event === 'error') {
          const payload = message.data ? JSON.parse(message.data) : {}
          throw new Error(payload.message || 'Pod日志流连接中断')
        }
        boundary = buffer.indexOf('\n\n')
      }
    }
    if (logStreamWanted.value && !controller.signal.aborted) scheduleLogReconnect()
  } catch (error:any) {
    if (error?.name !== 'AbortError' && !controller.signal.aborted && logStreamWanted.value) scheduleLogReconnect()
  }
}

function startLogStream(reset:boolean) {
  stopLogStream()
  previousLogs.value = false
  if (reset) clearLogs()
  logStreamWanted.value = true
  connectLogStream()
}

async function downloadLogs() {
  if (!selected.value || !clusterId.value) return
  logDownloading.value = true
  try {
    const blob:any = await k8sApi.downloadPodLogs(clusterId.value, selected.value.namespace, selected.value.name, {
      container: logContainer.value || undefined,
      tail_lines: Math.max(tailLines.value, 5000),
      previous: previousLogs.value,
    })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    const safePod = String(selected.value.name).replace(/[^a-zA-Z0-9._-]/g, '_')
    const safeContainer = String(logContainer.value || 'all').replace(/[^a-zA-Z0-9._-]/g, '_')
    link.href = url
    link.download = `${safePod}-${safeContainer}.log`
    link.click()
    URL.revokeObjectURL(url)
  } finally {
    logDownloading.value = false
  }
}

async function startExec() {
  if (!selected.value || !clusterId.value || !execTerminalEl.value) return
  stopExec()
  execStatus.value = 'connecting'
  await nextTick()
  terminal = new Terminal({
    cursorBlink: true,
    convertEol: true,
    fontFamily: "'JetBrains Mono', 'SFMono-Regular', Consolas, monospace",
    fontSize: 13,
    lineHeight: 1.25,
    scrollback: 3000,
    theme: { background: '#080c12', foreground: '#c7d5e5', cursor: '#4dcbff', selectionBackground: '#28475c' },
  })
  fitAddon = new FitAddon()
  terminal.loadAddon(fitAddon)
  terminal.open(execTerminalEl.value)
  fitAddon.fit()
  terminal.writeln('\x1b[36mInfraControlHub Kubernetes Exec\x1b[0m')
  terminal.writeln(`Connecting to ${selected.value.namespace}/${selected.value.name} ...`)

  const scheme = window.location.protocol === 'https:' ? 'wss' : 'ws'
  const params = new URLSearchParams({ shell: execShell.value })
  if (execContainer.value) params.set('container', execContainer.value)
  execSocket = new WebSocket(
    `${scheme}://${window.location.host}/api/kubernetes/ws/clusters/${clusterId.value}/pods/${encodeURIComponent(selected.value.namespace)}/${encodeURIComponent(selected.value.name)}/exec?${params}`,
  )
  execSocket.onopen = () => execSocket?.send(JSON.stringify({ type: 'auth', token: auth.token }))
  execSocket.onmessage = (event) => {
    try {
      const message = JSON.parse(event.data)
      if (message.type === 'connected') {
        execStatus.value = 'connected'
        terminal?.writeln('\x1b[32mConnected.\x1b[0m')
        fitAddon?.fit()
        terminal?.focus()
      } else if (message.type === 'output') {
        terminal?.write(message.data || '')
      } else if (message.type === 'error') {
        execStatus.value = 'failed'
        terminal?.writeln(`\r\n\x1b[31m${message.message || 'Exec failed'}\x1b[0m`)
      }
    } catch {
      terminal?.write(String(event.data || ''))
    }
  }
  execSocket.onerror = () => { execStatus.value = 'failed'; terminal?.writeln('\r\n\x1b[31mWebSocket connection failed.\x1b[0m') }
  execSocket.onclose = () => { if (execStatus.value !== 'failed') execStatus.value = 'closed' }
  terminal.onData((data) => {
    if (execSocket?.readyState === WebSocket.OPEN && execStatus.value === 'connected') {
      execSocket.send(JSON.stringify({ type: 'input', data }))
    }
  })
  terminal.onResize(({ cols, rows }) => {
    if (execSocket?.readyState === WebSocket.OPEN) execSocket.send(JSON.stringify({ type: 'resize', cols, rows }))
  })
  resizeObserver = new ResizeObserver(() => fitAddon?.fit())
  resizeObserver.observe(execTerminalEl.value)
}

function stopExec() {
  resizeObserver?.disconnect()
  resizeObserver = null
  if (execSocket && execSocket.readyState < WebSocket.CLOSING) execSocket.close(1000, 'Client closed')
  execSocket = null
  terminal?.dispose()
  terminal = null
  fitAddon = null
  if (execStatus.value !== 'idle') execStatus.value = 'closed'
}

function exportActions(row: any) {
  const loading = exportActionTaskNo.value === row.task_no
  return [
    { label: '下载', show: !!row.download_available, loading, onClick: () => downloadCompletedExport(row) },
    { label: '取消', show: ['queued', 'running'].includes(row.status), type: 'danger', loading, onClick: () => cancelExport(row) },
    { label: '重试', show: ['failed', 'cancelled', 'expired'].includes(row.status), loading, onClick: () => retryExport(row) },
  ]
}

function rowActions(row:any) {
  return [
    { label: '详情', icon: View, type: 'primary', pinned: true, onClick: () => openDetail(row) },
    { label: '扩缩容', icon: SwitchButton, show: canManage.value && config.value.scalable, onClick: () => scaleResource(row) },
    { label: '滚动重启', icon: Refresh, show: canManage.value && config.value.restartable, onClick: () => restartResource(row) },
    {
      label: '删除', icon: Delete, type: 'danger', show: canManage.value && config.value.deletable !== false && config.value.key !== 'nodes',
      confirm: `确定删除 ${row.namespace ? `${row.namespace}/` : ''}${row.name}？该操作会直接作用于 Kubernetes 集群。`,
      onClick: () => removeResource(row),
    },
  ]
}

function displayValue(row:any, column:Column) {
  if (column.formatter) return column.formatter(row)
  const value = row[column.key]
  if (column.key === 'age_seconds') return formatAge(value)
  if (value == null || value === '') return '-'
  if (typeof value === 'boolean') return value ? 'Yes' : 'No'
  if (Array.isArray(value)) return value.filter(Boolean).map((item) => typeof item === 'object' ? JSON.stringify(item) : item).join(', ') || '-'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

const relatedColumnMap:Record<string, Column[]> = {
  pods: [{ key: 'namespace', label: 'Namespace', width: 140 }, { key: 'name', label: 'Pod', width: 220 }, { key: 'status', label: '状态', width: 100 }, { key: 'node', label: 'Node', width: 180 }, { key: 'pod_ip', label: 'Pod IP', width: 130 }, { key: 'restarts', label: 'Restarts', width: 90 }],
  replicasets: [{ key: 'name', label: 'ReplicaSet', width: 220 }, { key: 'status', label: '状态', width: 100 }, { key: 'replicas', label: 'Replicas', width: 90 }, { key: 'ready_replicas', label: 'Ready', width: 90 }, { key: 'images', label: 'Images', width: 260 }],
  endpoints: [{ key: 'name', label: 'Endpoints', width: 200 }, { key: 'addresses', label: 'Addresses', width: 300 }, { key: 'ports', label: 'Ports', width: 260 }],
  endpointslices: [{ key: 'name', label: 'EndpointSlice', width: 220 }, { key: 'addresses', label: 'Addresses', width: 300 }, { key: 'ports', label: 'Ports', width: 260 }],
  services: [{ key: 'name', label: 'Service', width: 200 }, { key: 'type', label: 'Type', width: 110 }, { key: 'cluster_ip', label: 'Cluster IP', width: 140 }, { key: 'ports', label: 'Ports', width: 260 }],
  jobs: [{ key: 'name', label: 'Job', width: 220 }, { key: 'status', label: '状态', width: 110 }, { key: 'active', label: 'Active', width: 80 }, { key: 'succeeded', label: 'Succeeded', width: 90 }, { key: 'failed', label: 'Failed', width: 80 }],
  persistentvolumes: [{ key: 'name', label: 'PV', width: 220 }, { key: 'status', label: '状态', width: 100 }, { key: 'capacity', label: 'Capacity', width: 110 }, { key: 'storage_class', label: 'StorageClass', width: 160 }],
  persistentvolumeclaims: [{ key: 'namespace', label: 'Namespace', width: 140 }, { key: 'name', label: 'PVC', width: 220 }, { key: 'status', label: '状态', width: 100 }, { key: 'capacity', label: 'Capacity', width: 110 }],
}
function relatedColumns(group:string):Column[] { return relatedColumnMap[group] || [{ key: 'name', label: '名称', width: 220 }, { key: 'status', label: '状态', width: 110 }, { key: 'age_seconds', label: 'Age', width: 100 }] }
function relatedGroupLabel(group:string) { return ({ pods: 'Pods', replicasets: 'ReplicaSets', endpoints: 'Endpoints', endpointslices: 'EndpointSlices', services: 'Services', jobs: 'Jobs', persistentvolumes: 'PersistentVolumes', persistentvolumeclaims: 'PersistentVolumeClaims' } as Record<string,string>)[group] || group }

function formatAge(seconds:number | null) {
  if (seconds == null) return '-'
  if (seconds < 60) return `${seconds}s`
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m`
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h`
  return `${Math.floor(seconds / 86400)}d`
}

function statusType(status:string) {
  if (['Running', 'Ready', 'Active', 'Bound', 'Complete'].includes(status)) return 'success'
  if (['Pending', 'Progressing', 'Unknown', 'NotReady', 'Suspended'].includes(status)) return 'warning'
  if (['Failed', 'Error', 'CrashLoopBackOff', 'Terminating'].includes(status)) return 'danger'
  return 'info'
}

function limitedLabels(labels:any) { return Object.fromEntries(Object.entries(labels || {}).slice(0, 2)) }

function apiVersion(key:string) {
  if (['deployments', 'statefulsets', 'daemonsets', 'replicasets'].includes(key)) return 'apps/v1'
  if (['jobs', 'cronjobs'].includes(key)) return 'batch/v1'
  if (['ingresses', 'networkpolicies'].includes(key)) return 'networking.k8s.io/v1'
  if (key === 'endpointslices') return 'discovery.k8s.io/v1'
  if (key === 'storageclasses') return 'storage.k8s.io/v1'
  if (key === 'argocdapplications') return 'argoproj.io/v1alpha1'
  return 'v1'
}

function defaultSpec(key:string) {
  const specs:Record<string,string> = {
    namespaces: '',
    pods: 'spec:\n  containers:\n    - name: app\n      image: nginx:stable\n      ports:\n        - containerPort: 80\n',
    deployments: 'spec:\n  replicas: 1\n  selector:\n    matchLabels:\n      app: change-me\n  template:\n    metadata:\n      labels:\n        app: change-me\n    spec:\n      containers:\n        - name: app\n          image: nginx:stable\n          ports:\n            - containerPort: 80\n',
    statefulsets: 'spec:\n  serviceName: change-me\n  replicas: 1\n  selector:\n    matchLabels:\n      app: change-me\n  template:\n    metadata:\n      labels:\n        app: change-me\n    spec:\n      containers:\n        - name: app\n          image: nginx:stable\n',
    daemonsets: 'spec:\n  selector:\n    matchLabels:\n      app: change-me\n  template:\n    metadata:\n      labels:\n        app: change-me\n    spec:\n      containers:\n        - name: app\n          image: nginx:stable\n',
    replicasets: 'spec:\n  replicas: 1\n  selector:\n    matchLabels:\n      app: change-me\n  template:\n    metadata:\n      labels:\n        app: change-me\n    spec:\n      containers:\n        - name: app\n          image: nginx:stable\n',
    jobs: 'spec:\n  template:\n    metadata:\n      labels:\n        job: change-me\n    spec:\n      restartPolicy: Never\n      containers:\n        - name: job\n          image: busybox:stable\n          command: ["sh", "-c", "echo change-me"]\n  backoffLimit: 3\n',
    cronjobs: 'spec:\n  schedule: "0 * * * *"\n  jobTemplate:\n    spec:\n      template:\n        spec:\n          restartPolicy: Never\n          containers:\n            - name: job\n              image: busybox:stable\n              command: ["sh", "-c", "echo change-me"]\n',
    services: 'spec:\n  selector:\n    app: change-me\n  ports:\n    - name: http\n      port: 80\n      targetPort: 80\n',
    endpointslices: 'addressType: IPv4\nendpoints:\n  - addresses: ["127.0.0.1"]\nports:\n  - name: http\n    protocol: TCP\n    port: 80\n',
    ingresses: 'spec:\n  rules:\n    - host: change-me.example.com\n      http:\n        paths:\n          - path: /\n            pathType: Prefix\n            backend:\n              service:\n                name: change-me\n                port:\n                  number: 80\n',
    networkpolicies: 'spec:\n  podSelector: {}\n  policyTypes:\n    - Ingress\n  ingress:\n    - from:\n        - podSelector: {}\n',
    persistentvolumes: 'spec:\n  capacity:\n    storage: 1Gi\n  accessModes:\n    - ReadWriteOnce\n  persistentVolumeReclaimPolicy: Retain\n  storageClassName: manual\n  hostPath:\n    path: /var/lib/opspilot/change-me\n',
    persistentvolumeclaims: 'spec:\n  accessModes:\n    - ReadWriteOnce\n  resources:\n    requests:\n      storage: 1Gi\n  storageClassName: change-me\n',
    storageclasses: 'provisioner: change-me.example.com/provisioner\nreclaimPolicy: Retain\nvolumeBindingMode: WaitForFirstConsumer\n',
    configmaps: 'data:\n  example.conf: |\n    key=value\n',
    secrets: 'type: Opaque\nstringData:\n  change-me: replace-before-create\n',
    argocdapplications: 'spec:\n  project: default\n  source:\n    repoURL: https://github.com/change-me/repository.git\n    targetRevision: HEAD\n    path: manifests\n  destination:\n    server: https://kubernetes.default.svc\n    namespace: default\n  syncPolicy: {}\n',
  }
  return specs[key] ?? 'spec: {}\n'
}

async function exportCsv() {
  if (!clusterId.value || exporting.value || isEventHistory.value) return
  exporting.value = true
  try {
    const task:any = await k8sApi.createResourceExport(clusterId.value, config.value.key, {
      namespace: config.value.namespaced ? namespace.value || undefined : undefined,
      keyword: keyword.value || undefined,
      label_selector: labelSelector.value || undefined,
      field_selector: fieldSelector.value || undefined,
    })
    ElMessage.success('全量导出任务已提交，完成后将自动下载')
    let current = task
    for (let attempt = 0; attempt < 300 && !destroyed; attempt += 1) {
      if (current.status === 'succeeded') break
      if (['failed', 'cancelled', 'expired'].includes(current.status)) {
        throw new Error(current.error_message || 'Kubernetes资源导出失败')
      }
      await new Promise((resolve) => window.setTimeout(resolve, attempt < 10 ? 1000 : 2000))
      current = await k8sApi.getResourceExport(task.task_no)
    }
    if (destroyed) return
    if (current.status !== 'succeeded') throw new Error('导出任务等待超时，可稍后在导出任务中下载')
    await downloadCompletedExport(current)
    ElMessage.success(`已导出 ${current.exported_items || 0} 项实时资源`)
  } catch (error:any) {
    ElMessage.error(error?.message || 'Kubernetes资源导出失败')
  } finally {
    exporting.value = false
  }
}

async function openExportHistory() {
  exportHistoryVisible.value = true
  await loadExportHistory()
}

async function loadExportHistory() {
  return pageQueryState.run("loadExportHistory", async (_isCurrentQuery) => {
exportHistory.value=[]


  exportHistoryLoading.value = true
  try {
    const data:any = await k8sApi.listResourceExports({ cluster_id: clusterId.value || undefined, limit: 100 })
 if (!_isCurrentQuery()) return;

    exportHistory.value = data.items || []
  } finally { exportHistoryLoading.value = false }

  })
}

async function downloadCompletedExport(row:any) {
  exportActionTaskNo.value = row.task_no
  try {
    const blob:any = await k8sApi.downloadResourceExport(row.task_no)
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `${row.resource_key || config.value.key}-${new Date().toISOString().slice(0, 10)}.csv`
    link.click()
    URL.revokeObjectURL(url)
  } finally {
    exportActionTaskNo.value = ''
  }
}

async function cancelExport(row:any) {
  await ElMessageBox.confirm('取消后不会保留临时文件，确认继续？', '取消导出任务', { type: 'warning' })
  exportActionTaskNo.value = row.task_no
  try {
    const task:any = await k8sApi.cancelResourceExport(row.task_no)
    ElMessage.success(task.status === 'cancelling' ? '取消请求已提交，任务正在安全中止' : '导出任务已取消')
    await loadExportHistory()
  } finally {
    exportActionTaskNo.value = ''
  }
}

async function retryExport(row:any) {
  exportActionTaskNo.value = row.task_no
  try {
    await k8sApi.retryResourceExport(row.task_no)
    ElMessage.success('重试任务已进入队列')
    await loadExportHistory()
  } finally {
    exportActionTaskNo.value = ''
  }
}

function exportStatusLabel(status:string) { return ({ queued: '排队中', running: '执行中', cancelling: '取消中', cancelled: '已取消', succeeded: '已完成', failed: '失败', expired: '已过期' } as Record<string,string>)[status] || status }
function exportStatusType(status:string) { return status === 'succeeded' ? 'success' : ['failed', 'cancelled'].includes(status) ? 'danger' : status === 'expired' ? 'info' : 'warning' }
function formatBytes(value:number | null) {
  if (value == null) return '-'
  if (value < 1024) return `${value} B`
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KiB`
  return `${(value / 1024 / 1024).toFixed(1)} MiB`
}

function resetAutoRefresh() {
  if (refreshTimer) window.clearInterval(refreshTimer)
  if (metricsTimer) window.clearInterval(metricsTimer)
  refreshTimer = undefined
  metricsTimer = undefined
  stopWatch()
  if (refreshSeconds.value === -1) {
    if (isEventHistory.value) {
      watchStatus.value = 'idle'
      refreshTimer = window.setInterval(() => {
        if (document.visibilityState === 'visible' && !detailVisible.value) refresh(false)
      }, 60000)
    } else {
      startWatch()
      if (['nodes', 'pods'].includes(config.value.key)) {
        metricsTimer = window.setInterval(refreshMetrics, 30000)
      }
    }
    return
  }
  if (refreshSeconds.value > 0) refreshTimer = window.setInterval(() => {
    if (document.visibilityState === 'visible' && !detailVisible.value) refresh(false)
  }, refreshSeconds.value * 1000)
}

function stopWatch() {
  if (watchReconnectTimer) window.clearTimeout(watchReconnectTimer)
  watchReconnectTimer = undefined
  watchController?.abort()
  watchController = null
  watchRetry = 0
  watchStatus.value = 'idle'
}

function applyWatchEvent(event:any) {
  if (event.resource_version) resourceVersion.value = event.resource_version
  if (event.type === 'BOOKMARK') return
  if (event.type === 'ERROR') throw new Error(event.message || 'Kubernetes Watch错误')
  const item = event.resource
  if (!item?.uid) return
  const index = rows.value.findIndex((row) => row.uid === item.uid)
  if (event.type === 'DELETED') {
    if (index >= 0) rows.value.splice(index, 1)
  } else if (index >= 0) {
    if (!item.usage && rows.value[index].usage) item.usage = rows.value[index].usage
    rows.value.splice(index, 1, item)
  } else if (event.type === 'ADDED' && !currentCursor.value) {
    rows.value.unshift(item)
    if (rows.value.length > pageSize.value) rows.value.pop()
  }
  observedAt.value = new Date().toISOString()
}

async function startWatch() {
  if (refreshSeconds.value !== -1 || isEventHistory.value || keyword.value.trim() || statusFilter.value || sortBy.value || !clusterId.value || !auth.token || loading.value) return
  watchController?.abort()
  watchController = new AbortController()
  const controller = watchController
  watchStatus.value = watchRetry ? 'retrying' : 'connecting'
  const base = import.meta.env.VITE_API_BASE || '/api'
  const url = new URL(`${base}/kubernetes/clusters/${clusterId.value}/watch/${config.value.key}`, window.location.origin)
  if (config.value.namespaced && namespace.value) url.searchParams.set('namespace', namespace.value)
  if (labelSelector.value) url.searchParams.set('label_selector', labelSelector.value)
  if (fieldSelector.value) url.searchParams.set('field_selector', fieldSelector.value)
  if (resourceVersion.value) url.searchParams.set('resource_version', resourceVersion.value)
  try {
    const response = await fetch(url, {
      headers: { Authorization: `Bearer ${auth.token}`, Accept: 'text/event-stream' },
      cache: 'no-store',
      signal: controller.signal,
    })
    if (!response.ok || !response.body) throw new Error(`Watch连接失败: HTTP ${response.status}`)
    watchStatus.value = 'connected'
    watchRetry = 0
    const reader = response.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      let boundary = buffer.indexOf('\n\n')
      while (boundary >= 0) {
        const block = buffer.slice(0, boundary)
        buffer = buffer.slice(boundary + 2)
        const data = block.split('\n').filter((line) => line.startsWith('data:')).map((line) => line.slice(5).trim()).join('\n')
        if (data) {
          const event = JSON.parse(data)
          if (event.type === 'ERROR' && Number(event.code) === 410) {
            resourceVersion.value = ''
            await refresh(true)
            return
          }
          applyWatchEvent(event)
        }
        boundary = buffer.indexOf('\n\n')
      }
    }
    if (!controller.signal.aborted) scheduleWatchReconnect()
  } catch (error:any) {
    if (error?.name !== 'AbortError' && !controller.signal.aborted) scheduleWatchReconnect()
  }
}

function scheduleWatchReconnect() {
  if (refreshSeconds.value !== -1 || isEventHistory.value) return
  watchRetry += 1
  watchStatus.value = watchRetry >= 5 ? 'failed' : 'retrying'
  const delay = Math.min(30000, 1000 * 2 ** Math.min(watchRetry, 5))
  watchReconnectTimer = window.setTimeout(() => {
    if (document.visibilityState === 'visible') startWatch()
    else scheduleWatchReconnect()
  }, delay)
}

watch(() => route.meta.k8sResource, async () => {
  pageQueryState.clear('refresh');pageQueryState.clear('openDetail');rows.value=[];detailVisible.value=false;stopWatch()
  namespace.value = ''
  keyword.value = ''
  statusFilter.value = ''
  labelSelector.value = ''
  fieldSelector.value = ''
  sortBy.value = ''
  sortOrder.value = 'asc'
  eventRange.value = 0
  await loadNamespaces()
  await refresh(true)
  resetAutoRefresh()
})

onMounted(async () => {
  try {
    await loadClusters()
    await loadNamespaces()
    await refresh(true)
  } catch (error:any) {
    loadError.value = error.response?.data?.message || error.message || '初始化失败'
  }
  resetAutoRefresh()
})

let destroyed = false
onBeforeUnmount(() => { destroyed = true; if (refreshTimer) window.clearInterval(refreshTimer); if (metricsTimer) window.clearInterval(metricsTimer); stopWatch(); stopLogStream(); stopExec() })
</script>

<style scoped>
.k8s-explorer { min-width: 0; }
.live-badge { display: inline-flex; align-items: center; gap: 7px; color: var(--color-success); font: 600 11px var(--font-mono); letter-spacing: .08em; }
.live-badge i { width: 7px; height: 7px; border-radius: 50%; background: currentColor; box-shadow: 0 0 10px currentColor; }
.live-badge.history { color: var(--color-warning); }
.context-strip { display: grid; min-width: 0; gap: 12px; }
.context-tools { display: flex; justify-content: flex-end; align-items: center; gap: 10px; flex-wrap: wrap; }
.advanced-filters { display:flex; flex-direction:column; gap:13px; }.advanced-filters label { display:flex; flex-direction:column; gap:6px; color:var(--text-secondary); font-size:12px; }.advanced-filters label span { font:600 11px var(--font-mono); }.advanced-filters > div { display:flex; justify-content:flex-end; gap:8px; }
.refresh-select { width: 140px; } .observed-at { color: var(--text-tertiary); font-size: 12px; font-variant-numeric: tabular-nums; }
.watch-state { display:inline-flex; align-items:center; gap:6px; color:var(--text-tertiary); font:600 10px var(--font-mono); letter-spacing:.06em; }.watch-state i { width:6px; height:6px; border-radius:50%; background:currentColor; }.watch-state.connected { color:var(--color-success); }.watch-state.connecting,.watch-state.retrying { color:var(--color-warning); }.watch-state.failed { color:var(--color-danger); }
.cluster-option { display: flex; justify-content: space-between; gap: 18px; } .cluster-option small { color: var(--text-tertiary); }
.label-cell { display: flex; align-items: center; gap: 5px; overflow: hidden; } .more-labels { color: var(--text-tertiary); font-size: 12px; } .page-size { width: 105px; } .page-number { min-width: 62px; text-align: center; }
.error-state { display: flex; align-items: center; gap: 14px; margin-bottom: 14px; padding: 14px 16px; border: 1px solid color-mix(in srgb, var(--color-danger) 34%, transparent); background: color-mix(in srgb, var(--color-danger) 8%, var(--bg-container)); border-radius: var(--radius-card); color: var(--color-danger); }
.error-state div { flex: 1; } .error-state p { margin: 4px 0 0; color: var(--text-secondary); }
.metrics-degraded { display:flex; align-items:center; gap:10px; margin-bottom:14px; padding:10px 13px; border:1px solid color-mix(in srgb, var(--color-warning) 34%, transparent); border-radius:var(--radius-sm); background:color-mix(in srgb, var(--color-warning) 7%, var(--bg-container)); color:var(--color-warning); font-size:12px; }.metrics-degraded span { flex:1; display:flex; gap:8px; color:var(--text-secondary); }.metrics-degraded strong { color:var(--color-warning); }.metrics-degraded code { color:var(--text-tertiary); font-size:10px; }
.empty-state { min-height: 260px; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 10px; color: var(--text-tertiary); }
.empty-state .el-icon { font-size: 34px; color: var(--text-disabled); } .empty-state strong { color: var(--text-secondary); font-size: 15px; }
.drawer-title { display: flex; align-items: center; gap: 12px; } .drawer-title h3 { margin: 0; font-size: 18px; color: var(--text-primary); }
.drawer-title p { margin: 3px 0 0; color: var(--text-tertiary); font: 12px var(--font-mono); }
.kind-mark { padding: 7px 9px; border: 1px solid var(--accent-border); border-radius: var(--radius-sm); background: var(--color-primary-soft); color: var(--color-primary-light); font: 600 11px var(--font-mono); }
.tab-toolbar, .log-toolbar { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 10px; color: var(--text-tertiary); font-size: 12px; }
.tab-toolbar > div, .log-toolbar { display: flex; align-items: center; gap: 8px; }
.log-toolbar { justify-content: flex-start; flex-wrap: wrap; }.log-toolbar > .el-select { width: 150px; }.log-status { display:inline-flex; align-items:center; gap:6px; min-width:68px; color:var(--text-tertiary); font:600 10px var(--font-mono); letter-spacing:.04em; }.log-status i { width:6px; height:6px; border-radius:50%; background:currentColor; }.log-status.connected { color:var(--color-success); }.log-status.connecting,.log-status.retrying { color:var(--color-warning); }.log-status.failed { color:var(--color-danger); }
.yaml-viewer, .log-viewer { margin: 0; padding: 18px; max-height: calc(100vh - 250px); overflow: auto; border: 1px solid var(--border-color); border-radius: var(--radius); background: #080c12; color: #c7d5e5; font: 12px/1.65 var(--font-mono); white-space: pre-wrap; tab-size: 2; }
.log-viewer { min-height: 430px; color: #b8ee68; }
.exec-warning { display: flex; align-items: center; gap: 9px; margin-bottom: 10px; padding: 10px 12px; border: 1px solid color-mix(in srgb, var(--color-warning) 28%, transparent); border-radius: var(--radius); background: color-mix(in srgb, var(--color-warning) 7%, transparent); color: var(--color-warning); font-size: 12px; }
.exec-terminal { height: 500px; padding: 10px; overflow: hidden; border: 1px solid var(--border-color); border-radius: var(--radius); background: #080c12; }
.exec-terminal :deep(.xterm) { height: 100%; }.shell-select { width: 130px; }.exec-status { margin-left: auto; color: var(--text-tertiary); }.exec-status.connected { color: var(--color-success); }.exec-status.failed { color: var(--color-danger); }.exec-status.connecting { color: var(--color-warning); }
.yaml-editor :deep(textarea) { font: 12px/1.6 var(--font-mono); tab-size: 2; } .create-editor { margin-top: 14px; }
.kv-table { border: 1px solid var(--border-color); border-radius: var(--radius); overflow: hidden; }
.kv-row { display: grid; grid-template-columns: minmax(180px, 34%) 1fr; gap: 16px; padding: 11px 14px; border-bottom: 1px solid var(--divider); }
.kv-row:last-child { border-bottom: 0; } .kv-row code { color: var(--color-primary-light); overflow-wrap: anywhere; } .kv-row span { color: var(--text-secondary); overflow-wrap: anywhere; }
.kv-empty { padding: 48px; text-align: center; color: var(--text-tertiary); }
.capacity-grid { display:grid; grid-template-columns:1fr 1fr; gap:14px; margin-bottom:16px; }.capacity-grid section { min-width:0; }.capacity-grid h4 { margin:0 0 8px; font-size:13px; }
.related-groups { display: flex; flex-direction: column; gap: 16px; min-height: 160px; }.related-group { overflow: hidden; border: 1px solid var(--border-color); border-radius: var(--radius); }.related-group > header { display: flex; align-items: center; justify-content: space-between; padding: 10px 13px; border-bottom: 1px solid var(--divider); background: var(--bg-container-strong); }.related-group header strong { font-size: 13px; }.related-group header span { color: var(--text-tertiary); font-size: 11px; }.secret-viewer { min-height: 420px; margin-top: 12px; color: var(--color-warning-light, #ffd166); }
@media (max-width: 900px) { .context-strip { align-items: stretch; flex-direction: column; } .context-tools { justify-content: flex-end; } .capacity-grid { grid-template-columns:1fr; } }
</style>
