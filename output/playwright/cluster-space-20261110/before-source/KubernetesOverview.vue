<template>
  <section class="fleet-overview">
    <PageHeader
      title="容器平台态势"
      description="从多集群舰队进入单集群资源空间；所有数量均来自当前权限范围内的 Kubernetes API 实时查询"
      icon="Platform"
      accent="#4dcbff"
    >
      <template #actions>
        <span class="live-state" :class="{unknown:error || !fleet}"><i />{{ error ? '上次快照 · 读取失败' : fleet ? 'LIVE FLEET' : '等待观测' }}</span>
        <span class="observed-at">{{ formatObserved(fleet?.observed_at) }}</span>
        <el-button :loading="loading" @click="loadFleet"><el-icon><Refresh /></el-icon>刷新态势</el-button>
      </template>
    </PageHeader>

    <div v-if="error" class="fleet-error">
      <el-icon><WarningFilled /></el-icon>
      <div><strong>多集群实时态势读取失败</strong><span>{{ error }}</span></div>
      <el-button @click="loadFleet">重试</el-button>
    </div>

    <section v-loading="loading && !fleet" class="fleet-command">
      <div class="fleet-copy">
        <span class="eyebrow">FLEET COMMAND</span>
        <h2>{{ fleetHeadline }}</h2>
        <p>先识别不可用集群，再进入单集群观察 Node、Namespace、Workload、Pod、网络与存储规模。</p>
        <div class="fleet-health">
          <span class="healthy"><i />在线 {{ fleet?.health?.healthy || 0 }}</span>
          <span class="unavailable"><i />不可用 {{ fleet?.health?.unavailable || 0 }}</span>
          <span class="disabled"><i />已停用 {{ fleet?.health?.disabled || 0 }}</span>
        </div>
      </div>
      <div class="fleet-totals">
        <button v-for="metric in fleetMetrics" :key="metric.key" type="button" @click="go(metric.route)">
          <span>{{ metric.label }}</span><strong>{{ metric.value }}</strong><small>{{ metric.note }}</small><el-icon><ArrowRight /></el-icon>
        </button>
      </div>
      <div class="fleet-radar" aria-hidden="true"><i /><i /><i /><span /></div>
    </section>

    <section class="cluster-switcher" aria-label="集群选择">
      <header><div><span class="eyebrow">CLUSTERS</span><h3>选择集群上下文</h3></div><span>{{ clusters.length }} 个可见集群</span></header>
      <div v-if="clusters.length" class="cluster-track">
        <button
          v-for="cluster in clusters"
          :key="cluster.cluster_id"
          type="button"
          :class="[{ active: selectedId === cluster.cluster_id }, `is-${cluster.health}`]"
          @click="selectedId = cluster.cluster_id"
        >
          <span class="cluster-status"><i /></span>
          <span><strong>{{ cluster.name }}</strong><small>{{ cluster.provider || 'self' }} · {{ cluster.version || cluster.configured_status }}</small></span>
          <b>{{ cluster.counts?.pods ?? '—' }}<small>Pods</small></b>
        </button>
      </div>
      <el-empty v-else description="当前账号没有可访问的 Kubernetes 集群" :image-size="62" />
    </section>

    <section v-if="selectedCluster" class="cluster-workspace">
      <article class="spatial-panel">
        <header class="workspace-head">
          <div>
            <span class="eyebrow">CLUSTER SPACE</span>
            <h3>{{ selectedCluster.name }}</h3>
            <p>{{ selectedCluster.provider || 'self' }} · {{ selectedCluster.version || '版本不可用' }} · {{ formatObserved(selectedCluster.observed_at) }}</p>
          </div>
          <div class="workspace-actions">
            <StatusTag :status="selectedCluster.health" :label="healthLabel(selectedCluster.health)" />
            <el-button text @click="$router.push('/kubernetes/clusters')">集群配置</el-button>
          </div>
        </header>

        <div class="cluster-space" :class="`health-${selectedCluster.health}`">
          <div class="space-grid" aria-hidden="true" />
          <div class="space-core">
            <span>K8S</span><strong>{{ selectedCluster.version || 'API' }}</strong><small>{{ selectedCluster.name }}</small>
          </div>
          <button
            v-for="(tile,index) in sceneTiles"
            :key="tile.key"
            type="button"
            class="space-tile"
            :class="`tile-${tile.key}`"
            :style="{ '--tile-index': index, '--tile-level': tile.level }"
            @click="go(tile.route)"
          >
            <span class="tile-top">
              <el-icon><component :is="tile.icon" /></el-icon>
              <small>{{ tile.code }}</small>
            </span>
            <strong>{{ tile.value }}</strong>
            <span>{{ tile.label }}</span>
            <i class="tile-depth" />
          </button>
          <div class="pod-field" aria-label="Pod规模点阵">
            <i v-for="dot in podDots" :key="dot" :style="{ '--dot-index': dot }" />
            <span>{{ selectedCluster.counts?.pods ?? 0 }} POD INSTANCES</span>
          </div>
        </div>
        <footer class="space-caption">
          <span>2.5D 聚合视图</span>
          <p>图形表达资源域规模，不虚构 Node 与 Pod 的实际绑定；点击资源域进入实时列表。</p>
        </footer>
      </article>

      <aside class="cluster-insight">
        <header class="workspace-head"><div><span class="eyebrow">RESOURCE SIGNALS</span><h3>集群资源域</h3></div></header>
        <div v-if="selectedCluster.error" class="cluster-warning"><el-icon><WarningFilled /></el-icon><span>{{ selectedCluster.error }}</span></div>
        <div class="domain-list">
          <button v-for="domain in domainRows" :key="domain.key" type="button" @click="go(domain.route)">
            <span class="domain-index">{{ domain.index }}</span>
            <span><strong>{{ domain.label }}</strong><small>{{ domain.note }}</small></span>
            <b>{{ domain.value }}</b><el-icon><Right /></el-icon>
          </button>
        </div>
        <div class="access-scope">
          <span class="eyebrow">ACCESS SCOPE</span>
          <strong>{{ selectedCluster.access_scope?.all_namespaces ? '全部 Namespace' : `${selectedCluster.access_scope?.namespaces?.length || 0} 个授权 Namespace` }}</strong>
          <p>资源数量已按当前用户的集群与 Namespace 授权范围计算。</p>
        </div>
      </aside>
    </section>

    <section class="fleet-table-panel">
      <header class="workspace-head"><div><span class="eyebrow">FLEET INVENTORY</span><h3>集群实时清单</h3></div><span>单个集群失败不会阻断其他集群</span></header>
      <el-table :data="clusters" stripe>
        <el-table-column prop="name" label="集群" min-width="170" />
        <el-table-column prop="provider" label="Provider" width="110" />
        <el-table-column prop="version" label="版本" width="130"><template #default="{ row }"><span class="mono">{{ row.version || '—' }}</span></template></el-table-column>
        <el-table-column label="健康" width="120"><template #default="{ row }"><StatusTag :status="row.health" :label="healthLabel(row.health)" /></template></el-table-column>
        <el-table-column label="Node" width="90" align="right"><template #default="{ row }">{{ row.counts?.nodes ?? '受限' }}</template></el-table-column>
        <el-table-column label="Namespace" width="110" align="right"><template #default="{ row }">{{ row.counts?.namespaces ?? '—' }}</template></el-table-column>
        <el-table-column label="Pod" width="90" align="right"><template #default="{ row }">{{ row.counts?.pods ?? '—' }}</template></el-table-column>
        <el-table-column label="Workload" width="110" align="right"><template #default="{ row }">{{ workloadCount(row) }}</template></el-table-column>
        <el-table-column prop="observed_at" label="观测时间" width="170"><template #default="{ row }">{{ formatObserved(row.observed_at) }}</template></el-table-column>
        <el-table-column label="操作" width="100" fixed="right"><template #default="{ row }"><el-button link type="primary" @click="selectAndOpen(row)">查看</el-button></template></el-table-column>
      </el-table>
    </section>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowRight, Box, Coin, Connection, FolderOpened, Operation, Refresh, Right, WarningFilled } from '@element-plus/icons-vue'
import PageHeader from '@/components/common/PageHeader.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import * as k8sApi from '@/api/kubernetes'

const router = useRouter()
const fleet = ref<any>(null)
const selectedId = ref<number | null>(null)
const loading = ref(false)
const error = ref('')
const clusters = computed(() => fleet.value?.items || [])
const selectedCluster = computed(() => clusters.value.find((item:any) => item.cluster_id === selectedId.value) || clusters.value[0] || null)
const fleetHeadline = computed(() => {
  const health = fleet.value?.health
  if (error.value) return '当前集群状态未知'
  if (!fleet.value) return '等待集群数据'
  if (!health?.total) return '等待集群接入'
  if (health.unavailable) return `${health.unavailable} 个集群连接异常`
  if (health.disabled) return `${health.healthy} 个集群在线，${health.disabled} 个已停用`
  return `${health.healthy} 个集群实时在线`
})
const fleetMetrics = computed(() => [
  { key:'clusters',label:'Clusters',value:fleet.value?.health?.total ?? '—',note:'权限范围',route:'Clusters' },
  { key:'nodes',label:'Nodes',value:fleet.value?.totals?.nodes ?? '—',note:'已知计算节点',route:'K8sNodes' },
  { key:'namespaces',label:'Namespaces',value:fleet.value?.totals?.namespaces ?? '—',note:'隔离边界',route:'Namespaces' },
  { key:'pods',label:'Pods',value:fleet.value?.totals?.pods ?? '—',note:'运行实例',route:'K8sPods' },
])
const sceneTiles = computed(() => {
  const counts = selectedCluster.value?.counts || {}
  const workloads = Number(counts.deployments || 0)+Number(counts.statefulsets || 0)+Number(counts.daemonsets || 0)
  return [
    { key:'nodes',code:'NODE',label:'计算节点',value:counts.nodes ?? '受限',level:Math.min(Number(counts.nodes || 0),5)+1,icon:'Cpu',route:'K8sNodes' },
    { key:'namespaces',code:'NS',label:'命名空间',value:counts.namespaces ?? 0,level:Math.min(Number(counts.namespaces || 0),5)+1,icon:FolderOpened,route:'Namespaces' },
    { key:'workloads',code:'WORK',label:'工作负载',value:workloads,level:Math.min(workloads,5)+1,icon:Operation,route:'K8sDeployments' },
    { key:'network',code:'NET',label:'服务与入口',value:Number(counts.services || 0)+Number(counts.ingresses || 0),level:Math.min(Number(counts.services || 0),5)+1,icon:Connection,route:'K8sServices' },
    { key:'storage',code:'PVC',label:'存储声明',value:counts.persistentvolumeclaims ?? 0,level:Math.min(Number(counts.persistentvolumeclaims || 0),5)+1,icon:Coin,route:'K8sPVCs' },
  ]
})
const podDots = computed(() => Math.min(Math.max(Number(selectedCluster.value?.counts?.pods || 0),0),32))
const domainRows = computed(() => {
  const counts = selectedCluster.value?.counts || {}
  return [
    { key:'pods',index:'01',label:'Pod实例',value:counts.pods ?? '—',note:'运行实例总量',route:'K8sPods' },
    { key:'deployments',index:'02',label:'Deployment',value:counts.deployments ?? '—',note:'无状态工作负载',route:'K8sDeployments' },
    { key:'statefulsets',index:'03',label:'StatefulSet',value:counts.statefulsets ?? '—',note:'有状态工作负载',route:'K8sStatefulSets' },
    { key:'daemonsets',index:'04',label:'DaemonSet',value:counts.daemonsets ?? '—',note:'节点级守护工作负载',route:'K8sDaemonSets' },
    { key:'services',index:'05',label:'Service / Ingress',value:Number(counts.services || 0)+Number(counts.ingresses || 0),note:'服务发现与入口',route:'K8sServices' },
    { key:'pvc',index:'06',label:'PVC',value:counts.persistentvolumeclaims ?? '—',note:'持久化存储声明',route:'K8sPVCs' },
  ]
})

function go(name:string){ router.push({ name, query: selectedCluster.value ? { cluster_id:selectedCluster.value.cluster_id } : {} }) }
function formatObserved(value:string){ return value ? new Date(value).toLocaleString('zh-CN',{hour12:false}) : '尚未观测' }
function healthLabel(value:string){ return ({healthy:'实时在线',unavailable:'连接不可用',disabled:'已停用'})[value] || value }
function workloadCount(row:any){ const value=Number(row.counts?.deployments||0)+Number(row.counts?.statefulsets||0)+Number(row.counts?.daemonsets||0); return Object.keys(row.counts||{}).length ? value : '—' }
function selectAndOpen(row:any){ selectedId.value=row.cluster_id; document.querySelector('.cluster-workspace')?.scrollIntoView({behavior:'smooth',block:'start'}) }
async function loadFleet(){ loading.value=true;error.value='';try{fleet.value=await k8sApi.getFleetOverview();if(!selectedId.value||!clusters.value.some((item:any)=>item.cluster_id===selectedId.value))selectedId.value=clusters.value[0]?.cluster_id||null}catch(err:any){error.value=err.response?.data?.message||err.message||'读取失败'}finally{loading.value=false} }
onMounted(loadFleet)
</script>

<style scoped>
.fleet-overview{--k-line:color-mix(in srgb,var(--border-color) 80%,transparent);display:flex;flex-direction:column;gap:16px;min-width:0}.eyebrow{color:var(--color-primary);font:650 10px var(--font-mono);letter-spacing:.15em}.live-state{display:inline-flex;align-items:center;gap:6px;color:var(--color-success);font:650 10px var(--font-mono);letter-spacing:.1em}.live-state i{width:6px;height:6px;border-radius:50%;background:currentColor;box-shadow:0 0 9px currentColor}.observed-at{color:var(--text-tertiary);font:10px var(--font-mono)}.fleet-error{display:flex;align-items:center;gap:12px;padding:13px 15px;border:1px solid color-mix(in srgb,var(--color-danger) 35%,transparent);background:color-mix(in srgb,var(--color-danger) 7%,var(--bg-container));color:var(--color-danger)}.fleet-error>div{display:grid;flex:1;gap:3px}.fleet-error span{color:var(--text-secondary);font-size:12px}
.fleet-command{position:relative;display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.3fr);min-height:250px;border:1px solid var(--k-line);overflow:hidden;background:radial-gradient(circle at 16% 22%,rgba(77,203,255,.12),transparent 32%),var(--bg-container)}.fleet-copy{position:relative;z-index:2;display:flex;flex-direction:column;justify-content:center;padding:28px 30px;border-right:1px solid var(--k-line)}.fleet-copy h2{max-width:13ch;margin:8px 0 10px;font-size:clamp(29px,3vw,43px);line-height:1;letter-spacing:-.04em}.fleet-copy p{max-width:55ch;margin:0;color:var(--text-secondary);font-size:12px;line-height:1.7}.fleet-health{display:flex;flex-wrap:wrap;gap:15px;margin-top:24px;color:var(--text-tertiary);font-size:11px}.fleet-health span{display:inline-flex;align-items:center;gap:6px}.fleet-health i{width:6px;height:6px;border-radius:50%}.fleet-health .healthy i{background:var(--color-success)}.fleet-health .unavailable i{background:var(--color-danger)}.fleet-health .disabled i{background:var(--text-disabled)}
.fleet-totals{position:relative;z-index:2;display:grid;grid-template-columns:repeat(2,1fr);gap:1px;background:var(--k-line)}.fleet-totals button{position:relative;display:grid;grid-template-columns:1fr auto;gap:6px 12px;padding:22px;border:0;background:color-mix(in srgb,var(--bg-container) 92%,transparent);color:inherit;text-align:left;cursor:pointer;transition:background var(--motion),transform var(--motion)}.fleet-totals button:hover{background:var(--bg-container-strong)}.fleet-totals button:active{transform:translateY(1px)}.fleet-totals span{color:var(--text-secondary);font-size:11px}.fleet-totals strong{grid-row:span 2;font:650 32px var(--font-mono)}.fleet-totals small{color:var(--text-tertiary)}.fleet-totals .el-icon{position:absolute;right:13px;bottom:13px;color:var(--text-disabled)}.fleet-radar{position:absolute;left:34%;top:-160px;width:420px;height:420px;opacity:.32;pointer-events:none}.fleet-radar i{position:absolute;border:1px solid rgba(77,203,255,.17);border-radius:50%}.fleet-radar i:nth-child(1){inset:0}.fleet-radar i:nth-child(2){inset:60px}.fleet-radar i:nth-child(3){inset:120px}.fleet-radar span{position:absolute;inset:198px;border-radius:50%;background:var(--color-primary);box-shadow:0 0 28px var(--color-primary)}
.cluster-switcher,.fleet-table-panel{border:1px solid var(--k-line);background:var(--bg-container)}.cluster-switcher>header,.workspace-head{display:flex;align-items:flex-end;justify-content:space-between;gap:16px;padding:16px 18px 13px;border-bottom:1px solid var(--k-line)}.cluster-switcher h3,.workspace-head h3{margin:4px 0 0;font-size:17px}.cluster-switcher>header>span,.workspace-head>span{color:var(--text-tertiary);font-size:10px}.cluster-track{display:flex;overflow-x:auto;gap:1px;background:var(--k-line)}.cluster-track button{display:grid;grid-template-columns:22px minmax(150px,1fr) auto;align-items:center;gap:9px;min-width:280px;padding:15px;border:0;background:var(--bg-container);color:inherit;text-align:left;cursor:pointer;transition:background var(--motion),box-shadow var(--motion)}.cluster-track button:hover{background:var(--bg-container-strong)}.cluster-track button.active{position:relative;z-index:1;background:var(--bg-container-strong);box-shadow:inset 0 -2px var(--color-primary)}.cluster-track button>span:nth-child(2){display:grid;min-width:0;gap:4px}.cluster-track strong,.cluster-track small{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.cluster-track strong{font-size:12px}.cluster-track small{color:var(--text-tertiary);font-size:10px}.cluster-track b{font:650 20px var(--font-mono);text-align:right}.cluster-track b small{display:block;margin-top:2px;font-size:8px;font-weight:500}.cluster-status{display:grid;place-items:center;width:18px;height:18px;border:1px solid var(--divider)}.cluster-status i{width:6px;height:6px;border-radius:50%;background:var(--text-disabled)}.is-healthy .cluster-status i{background:var(--color-success);box-shadow:0 0 8px var(--color-success)}.is-unavailable .cluster-status i{background:var(--color-danger)}
.cluster-workspace{display:grid;grid-template-columns:minmax(0,1.55fr) minmax(330px,.65fr);gap:16px;scroll-margin-top:12px}.spatial-panel,.cluster-insight{min-width:0;border:1px solid var(--k-line);background:var(--bg-container)}.workspace-head p{margin:4px 0 0;color:var(--text-tertiary);font:10px var(--font-mono)}.workspace-actions{display:flex;align-items:center;gap:8px}.cluster-space{position:relative;height:490px;overflow:hidden;perspective:900px;background:radial-gradient(circle at 50% 46%,rgba(77,203,255,.11),transparent 30%),linear-gradient(180deg,color-mix(in srgb,var(--bg-container-strong) 88%,transparent),var(--bg-page))}.space-grid{position:absolute;left:50%;top:54%;width:760px;height:520px;background-image:linear-gradient(rgba(77,203,255,.08) 1px,transparent 1px),linear-gradient(90deg,rgba(77,203,255,.08) 1px,transparent 1px);background-size:36px 36px;transform:translate(-50%,-50%) rotateX(64deg) rotateZ(-12deg);mask-image:radial-gradient(circle,#000 24%,transparent 70%)}.space-core{position:absolute;left:50%;top:48%;display:grid;place-items:center;width:126px;height:126px;border:1px solid rgba(77,203,255,.35);background:rgba(12,22,31,.86);transform:translate(-50%,-50%) rotateX(56deg) rotateZ(-12deg);box-shadow:20px 24px 0 rgba(5,11,17,.42),0 0 45px rgba(77,203,255,.12)}.space-core span{color:var(--color-primary);font:650 10px var(--font-mono);letter-spacing:.16em}.space-core strong{font:650 20px var(--font-mono)}.space-core small{max-width:90px;overflow:hidden;color:var(--text-tertiary);font-size:9px;text-overflow:ellipsis;white-space:nowrap}.space-tile{--tile-x:0;position:absolute;display:flex;flex-direction:column;justify-content:space-between;width:150px;height:112px;padding:13px;border:1px solid rgba(133,173,196,.24);background:rgba(14,26,36,.93);color:inherit;text-align:left;cursor:pointer;transform:translateZ(calc(var(--tile-level)*2px)) skewY(-3deg);box-shadow:12px 16px 0 rgba(5,10,16,.48),0 18px 38px rgba(0,0,0,.16);transition:transform .25s ease,border-color .25s ease,background .25s ease}.space-tile:hover{z-index:4;border-color:rgba(77,203,255,.62);background:rgba(18,35,47,.98);transform:translateY(-7px) skewY(-3deg)}.tile-nodes{left:8%;top:14%}.tile-namespaces{right:8%;top:14%}.tile-workloads{left:13%;bottom:13%}.tile-network{right:13%;bottom:13%}.tile-storage{left:50%;bottom:6%;transform:translateX(-50%) skewY(-3deg)}.tile-storage:hover{transform:translateX(-50%) translateY(-7px) skewY(-3deg)}.tile-top{display:flex;justify-content:space-between;color:var(--color-primary)}.tile-top small{font:9px var(--font-mono);letter-spacing:.12em}.space-tile>strong{font:650 27px var(--font-mono)}.space-tile>span:last-of-type{color:var(--text-tertiary);font-size:10px}.tile-depth{position:absolute;right:-13px;top:8px;width:12px;height:100%;background:rgba(4,9,14,.6);transform:skewY(40deg);transform-origin:left top}.pod-field{position:absolute;left:50%;top:9%;display:grid;grid-template-columns:repeat(8,5px);gap:5px;padding:10px 12px 24px;transform:translateX(-50%)}.pod-field i{width:5px;height:5px;background:color-mix(in srgb,var(--color-success) calc(38% + var(--dot-index)*1%),var(--text-disabled));box-shadow:0 0 5px rgba(69,214,161,.22)}.pod-field span{position:absolute;bottom:3px;left:50%;width:max-content;transform:translateX(-50%);color:var(--text-tertiary);font:8px var(--font-mono);letter-spacing:.08em}.health-unavailable .space-tile,.health-disabled .space-tile{filter:saturate(.35);opacity:.65}.space-caption{display:flex;align-items:center;justify-content:space-between;gap:18px;padding:11px 15px;border-top:1px solid var(--k-line);color:var(--text-tertiary);font-size:10px}.space-caption span{color:var(--color-primary);font-family:var(--font-mono)}.space-caption p{margin:0;text-align:right}
.cluster-warning{display:flex;align-items:flex-start;gap:9px;margin:13px;padding:11px;border:1px solid color-mix(in srgb,var(--color-danger) 30%,transparent);color:var(--color-danger);font-size:11px}.domain-list{display:grid}.domain-list button{display:grid;grid-template-columns:25px minmax(0,1fr) auto auto;align-items:center;gap:9px;padding:13px 15px;border:0;border-bottom:1px solid var(--divider);background:transparent;color:inherit;text-align:left;cursor:pointer;transition:background var(--motion)}.domain-list button:hover{background:var(--surface-hover)}.domain-index{color:var(--text-disabled);font:9px var(--font-mono)}.domain-list button>span:nth-child(2){display:grid;gap:3px}.domain-list strong{font-size:11px}.domain-list small{color:var(--text-tertiary);font-size:9px}.domain-list b{font:650 17px var(--font-mono)}.domain-list .el-icon{color:var(--text-disabled)}.access-scope{margin:16px;padding:15px;border-left:2px solid var(--color-primary);background:var(--surface-hover)}.access-scope strong{display:block;margin:7px 0 4px;font-size:12px}.access-scope p{margin:0;color:var(--text-tertiary);font-size:10px;line-height:1.5}.fleet-table-panel .workspace-head{align-items:end}.mono{font-family:var(--font-mono)}
@media(max-width:1180px){.fleet-command,.cluster-workspace{grid-template-columns:1fr}.fleet-copy{border-right:0;border-bottom:1px solid var(--k-line)}.cluster-space{height:520px}}@media(max-width:720px){.fleet-totals{grid-template-columns:1fr}.cluster-space{height:620px}.space-tile{width:130px}.tile-nodes{left:5%;top:15%}.tile-namespaces{right:5%;top:15%}.tile-workloads{left:5%;bottom:18%}.tile-network{right:5%;bottom:18%}.space-caption{align-items:flex-start;flex-direction:column}.space-caption p{text-align:left}}
@media(prefers-reduced-motion:reduce){.space-tile,.cluster-track button{transition:none}.space-tile:hover{transform:skewY(-3deg)}.tile-storage:hover{transform:translateX(-50%) skewY(-3deg)}}

.live-state.unknown{color:var(--color-warning)}.live-state.unknown i{background:var(--color-warning);box-shadow:none}.observed-at,.eyebrow,.fleet-health,.domain-list small,.workspace-head p,.space-caption,.access-scope p{font-size:12px}.domain-list strong,.access-scope strong{font-size:14px}.fleet-copy p{font-size:14px}.cluster-track small,.cluster-switcher>header>span,.workspace-head>span{font-size:12px}
@media(max-width:720px){.fleet-overview{padding:16px 12px}.fleet-command,.cluster-workspace{grid-template-columns:minmax(0,1fr)}.fleet-copy{padding:24px 18px}.fleet-copy h2{font-size:28px}.fleet-totals{grid-template-columns:repeat(2,minmax(0,1fr))}.fleet-totals button{padding:16px}.fleet-totals strong{font-size:26px}.cluster-space{height:580px}.space-tile{width:116px;padding:10px}.workspace-head{flex-wrap:wrap;align-items:flex-start}.fleet-table-panel{overflow:hidden}.workspace-actions{flex-wrap:wrap}.fleet-health{gap:10px}.space-core{width:100px;height:100px}}
</style>
