<template>
  <el-drawer v-model="open" :title="`${editing ? '添加解析' : '解析记录'} · ${domain.instance_name}`"
    :size="editing ? 'min(600px, 100vw)' : 'min(900px, 100vw)'"
    :class="{ 'domain-dns-editor': editing }"
    :show-close="!busy" :close-on-click-modal="!busy" :close-on-press-escape="!busy" @closed="$emit('closed')">
    <div v-if="!editing" class="dns-toolbar">
      <span>{{ domain.account_name }}</span>
      <el-button :loading="result.loading" :disabled="!!busy" @click="loadRecords">刷新解析</el-button>
      <el-button v-if="result.data?.can_create" type="primary" @click="editing = true">添加解析</el-button>
    </div>

    <template v-if="editing">
      <p v-if="domain.account_name" class="record-context">云账号 <strong>{{ domain.account_name }}</strong></p>
      <el-form id="domain-dns-record-form" label-position="top" class="record-form" :disabled="!!busy" @submit.prevent="submitRecord">
        <div class="record-identity">
          <el-form-item label="主机记录" required>
            <el-input v-model="form.host" placeholder="例如 www，根域名填 @" maxlength="253" />
          </el-form-item>
          <el-form-item label="记录类型" required>
            <el-select v-model="form.type">
              <el-option v-for="type in recordTypes" :key="type" :label="type" :value="type" />
            </el-select>
          </el-form-item>
        </div>
        <el-form-item label="解析值" required>
          <el-input v-model="form.value" :placeholder="valuePlaceholder[form.type]" maxlength="2048" />
        </el-form-item>
        <div class="record-options" :class="{ 'has-priority': form.type === 'MX' }">
          <el-form-item label="TTL（秒）" required>
            <el-input-number v-model="form.ttl" :min="1" :max="86400" :precision="0" controls-position="right" />
          </el-form-item>
          <el-form-item v-if="form.type === 'MX'" label="MX 优先级" required>
            <el-input-number v-model="form.priority" :min="1" :max="50" :precision="0" controls-position="right" />
          </el-form-item>
          <el-form-item label="线路">
            <el-input model-value="默认" readonly />
          </el-form-item>
        </div>
      </el-form>
    </template>
    <el-alert v-else-if="result.error" :title="result.error" type="error" :closable="false" show-icon />
    <el-alert v-else-if="result.data?.reason" :title="result.data.reason" type="info" :closable="false" show-icon />
    <template v-else>
      <DataTableCard>
        <el-table class="list-data-table" v-loading="result.loading" :data="result.data?.records?.items || []" row-key="id"
        :empty-text="result.loading ? '正在查询解析记录' : '该托管域暂无解析记录'" max-height="480">
        <el-table-column label="主机记录" prop="host" min-width="120" show-overflow-tooltip />
        <el-table-column label="类型" prop="type" width="90" />
        <el-table-column label="解析值" prop="value" min-width="220" show-overflow-tooltip />
        <el-table-column label="线路" prop="line" min-width="100">
          <template #default="{ row }">{{ row.line === 'default' ? '默认' : row.line || '—' }}</template>
        </el-table-column>
        <el-table-column label="TTL（秒）" prop="ttl" width="102" />
        <el-table-column label="优先级" width="85">
          <template #default="{ row }">{{ row.type === 'MX' ? row.priority ?? '—' : '—' }}</template>
        </el-table-column>
        <el-table-column label="启用" width="76">
          <template #default="{ row }">{{ row.enabled == null ? '—' : row.enabled ? '是' : '否' }}</template>
        </el-table-column>
      </el-table>
      <template #footer>
        <ListPagination v-if="result.data?.records" :page="page" :page-size="pageSize" :page-sizes="[10, 20, 50, 100]"
        :total="result.data.records.total" :disabled="!!busy" show-total @page-change="changePage" @size-change="changePageSize" />
      </template>
      </DataTableCard>
    </template>

    <template v-if="editing" #footer>
      <div class="record-actions">
        <el-button :disabled="!!busy" @click="editing = false">取消</el-button>
        <el-button type="primary" native-type="submit" form="domain-dns-record-form"
          :disabled="!!busy || result.loading || !result.data?.can_create || !valid" :loading="!!busy">确认添加</el-button>
      </div>
    </template>
  </el-drawer>
</template>

<script setup>
import DataTableCard from '@/components/common/DataTableCard.vue'
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { addDomainDnsRecord, listDomainDnsRecords } from '@/api/cloudResourceCenter'
import ListPagination from '@/components/common/ListPagination.vue'
import { useAsyncResource } from '@/composables/useAsyncResource'
import { useBusyAction } from '@/composables/useBusyAction'

const props = defineProps({ domain: { type: Object, required: true } })
defineEmits(['closed'])

const open = ref(true)
const editing = ref(false)
const page = ref(1)
const pageSize = ref(20)
const { busy, run } = useBusyAction()
const result = useAsyncResource(() => listDomainDnsRecords(props.domain.id, { page: page.value, page_size: pageSize.value }))
const recordTypes = ['A', 'AAAA', 'CNAME', 'TXT', 'MX', 'NS']
const valuePlaceholder = { A: 'IPv4 地址', AAAA: 'IPv6 地址', CNAME: '目标域名', TXT: '文本内容', MX: '邮件服务器域名', NS: 'DNS 服务器域名' }
const defaults = { host: '', type: 'A', value: '', ttl: 600, priority: 10 }
const form = reactive({ ...defaults })
const valid = computed(() => form.host.trim() && form.value.trim() && Number.isInteger(form.ttl) &&
  (form.type !== 'MX' || Number.isInteger(form.priority)))

function loadRecords() { return result.load() }

function changePage(next) {
  page.value = next
  return loadRecords()
}

function changePageSize(next) {
  pageSize.value = next
  return changePage(1)
}

async function submitRecord() {
  if (!valid.value || !result.data?.can_create) return
  await run('create-dns-record', async () => {
    const host = form.host.trim()
    const name = host === '@' ? props.domain.instance_name : `${host}.${props.domain.instance_name}`
    const payload = { host, type: form.type, value: form.value, ttl: form.ttl }
    if (form.type === 'MX') payload.priority = form.priority
    await ElMessageBox.confirm(`将在 ${name} 添加一条 ${payload.type} 记录，线路为默认。`, '确认添加解析记录', {
      confirmButtonText: '添加到阿里云', cancelButtonText: '取消', type: 'warning',
    })
    await addDomainDnsRecord(props.domain.id, payload)
    ElMessage.success('阿里云已创建解析记录')
    editing.value = false
    Object.assign(form, defaults)
    await changePage(1)
  })
}

onMounted(loadRecords)
</script>

<style scoped>
.dns-toolbar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 16px; }
.dns-toolbar > span { margin-right: auto; color: var(--text-secondary); }
.dns-toolbar .el-button + .el-button { margin-left: 0; }
.record-context { margin: 0 0 20px; color: var(--text-secondary); font-size: 13px; }
.record-context strong { margin-inline-start: 8px; color: var(--text-primary); font-weight: 500; }
.record-identity, .record-options { display: grid; column-gap: 16px; }
.record-identity { grid-template-columns: minmax(0, 2fr) minmax(0, 1fr); }
.record-options { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.record-options.has-priority { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.record-form :deep(.el-input-number) { width: 100%; }
.record-actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; }
.record-actions .el-button + .el-button { margin-left: 0; }
:global(.domain-dns-editor > .el-drawer__footer) { border-top: 1px solid var(--divider); }
@media (min-width: 761px) and (min-height: 721px) {
  :global(.domain-dns-editor > .el-drawer__body) { flex: 0 1 auto; }
}
@media (max-width: 480px) {
  .record-identity, .record-options, .record-options.has-priority { grid-template-columns: minmax(0, 1fr); }
}
</style>
