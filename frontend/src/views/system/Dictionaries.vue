<template>
  <div class="page-container ui-workbench">
    <PageHeader :title="&quot;字典管理&quot;" icon="Setting" accent="var(--color-primary)"><template #actions><el-button v-if="can('dict:manage')" type="primary" @click="handleCreate">新增字典</el-button></template></PageHeader>
    <QueryFeedback :state="pageQueryState" />
    <DataTableCard>


      <!-- 筛选 -->
      <ListFilterBar>
        <el-input v-model="filters.name" placeholder="字典名称" clearable @keyup.enter="handleSearch" />
        <el-input v-model="filters.key" placeholder="字典键" clearable @keyup.enter="handleSearch" />
        <div class="list-filter-actions">
          <el-button @click="handleReset">重置</el-button>
          <el-button type="primary" @click="handleSearch">查询</el-button>
        </div>
      </ListFilterBar>

      <!-- 字典列表 -->
      <el-table class="list-data-table" :data="dictionaries" stripe v-loading="(loading) || pageQueryState.loading">
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column v-bind="listColumns.name" prop="name" label="字典名称" />
        <el-table-column v-bind="listColumns.key" prop="key" label="字典键" />
        <el-table-column prop="value" label="字典值" width="160" show-overflow-tooltip />
        <el-table-column prop="sort" label="排序" width="100" />
        <el-table-column prop="description" label="描述" min-width="160" show-overflow-tooltip />
        <el-table-column v-bind="listColumns.status" label="状态">
          <template #default="{ row }">
            <el-tag :type="row.enabled ? 'success' : 'info'">
              {{ row.enabled ? '启用' : '禁用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column v-bind="listColumns.date" prop="created_at" label="创建时间" />
        <el-table-column v-if="can('dict:manage')" v-bind="listColumns.action" label="操作" fixed="right">
          <template #default="{ row }">
            <TableActions :actions="rowActions(row)" />
          </template>
        </el-table-column>
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
      <template #footer>
        <ListPagination :page="pagination.current" :page-size="pagination.size" :total="pageQueryState.error ? null : (pagination.total)" :page-sizes="[10, 20, 50, 100]" :disabled="pageQueryState.loading || !!pageQueryState.error" show-total @page-change="value => { pagination.current = value; loadDictionaries() }" @size-change="value => { pagination.size = value; pagination.current = 1; handleSearch() }" />
      </template>

    </DataTableCard>

    <!-- 创建/编辑对话框 -->
    <el-dialog
      :close-on-click-modal="!saving" :close-on-press-escape="!saving" :show-close="!saving" v-model="showFormDialog"
      :title="editingId ? '编辑字典' : '新增字典'"
      width="600px"
    >
      <el-form :disabled="saving" ref="formRef" :model="formData" :rules="formRules" label-width="100px">
        <el-form-item label="字典名称" prop="name">
          <el-input v-model="formData.name" placeholder="请输入字典名称" />
        </el-form-item>
        <el-form-item label="字典键" prop="key">
          <el-input
            v-model="formData.key"
            :disabled="!!editingId"
            placeholder="唯一键，如 env_type"
          />
        </el-form-item>
        <el-form-item label="字典值">
          <el-input v-model="formData.value" placeholder="请输入字典值" />
        </el-form-item>
        <el-form-item label="排序号">
          <el-input-number v-model="formData.sort" :min="0" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input
            v-model="formData.description"
            type="textarea"
            :rows="3"
            placeholder="请输入字典描述"
          />
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="formData.enabled" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button :disabled="saving" @click="showFormDialog = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleSave">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import ListFilterBar from '@/components/common/ListFilterBar.vue'
import { ref, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Edit, Delete } from '@element-plus/icons-vue'
import type { FormInstance, FormRules } from 'element-plus'
import * as systemApi from '@/api/system'
import TableActions from '@/components/common/TableActions.vue'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import ListPagination from '@/components/common/ListPagination.vue'
import { usePermission } from '@/composables/usePermission'
const { can } = usePermission()
const pageQueryState = usePageQuery()


const loading = ref(false)
const saving = ref(false)
const dictionaries = ref<any[]>([])
const showFormDialog = ref(false)
const editingId = ref<number | null>(null)
const formRef = ref<FormInstance>()

const pagination = reactive({ current: 1, size: 20, total: 0 })
const filters = reactive({ name: '', key: '' })

const formData = reactive({
  name: '',
  key: '',
  value: '',
  sort: 0,
  description: '',
  enabled: true,
})

const formRules: FormRules = {
  name: [{ required: true, message: '请输入字典名称', trigger: 'blur' }],
  key: [{ required: true, message: '请输入字典键', trigger: 'blur' }],
}

const loadDictionaries = async () => {
  return pageQueryState.run("loadDictionaries", async (_isCurrentQuery) => {
  dictionaries.value=[];pagination.total=0


  loading.value = true
  try {
    const data = await systemApi.listDictionaries({
      skip: (pagination.current - 1) * pagination.size,
      limit: pagination.size,
      name: filters.name || undefined,
      key: filters.key || undefined,
    })
 if (!_isCurrentQuery()) return;

    dictionaries.value = data?.items || []
    pagination.total = data?.total || 0
  } catch (queryCause) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadDictionaries", queryCause);

    /* handled by interceptor */
  } finally {
    loading.value = false
  }

  })
}

const handleSearch = () => {
  pagination.current = 1
  loadDictionaries()
}

const handleReset = () => {
  filters.name = ''
  filters.key = ''
  handleSearch()
}

const resetForm = () => {
  Object.assign(formData, {
    name: '',
    key: '',
    value: '',
    sort: 0,
    description: '',
    enabled: true,
  })
  formRef.value?.clearValidate()
}

const handleCreate = () => {
  editingId.value = null
  resetForm()
  showFormDialog.value = true
}

const handleEdit = (dict: any) => {
  editingId.value = dict.id
  formData.name = dict.name
  formData.key = dict.key
  formData.value = dict.value || ''
  formData.sort = dict.sort || 0
  formData.description = dict.description || ''
  formData.enabled = dict.enabled !== false
  formRef.value?.clearValidate()
  showFormDialog.value = true
}

const handleSave = async () => {
  if (!formRef.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid || saving.value) return
  saving.value = true
  try {
    if (editingId.value) {
      await systemApi.updateDictionary(editingId.value, { ...formData })
      ElMessage.success('字典更新成功')
    } else {
      await systemApi.createDictionary({ ...formData })
      ElMessage.success('字典创建成功')
    }
    showFormDialog.value = false
    editingId.value = null
    loadDictionaries()
  } catch {
    /* handled by interceptor */
  } finally {
    saving.value = false
  }
}

const handleDelete = async (dict: any) => {
  try {
    await ElMessageBox.confirm(`确定删除字典 "${dict.name}" 吗?`, '警告', {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }
  try {
    await systemApi.deleteDictionary(dict.id)
    ElMessage.success('字典删除成功')
    loadDictionaries()
  } catch {
    /* handled by interceptor */
  }
}

const rowActions = (row: any) => [
  { label: '编辑', icon: Edit, type: 'primary', pinned: true, onClick: () => handleEdit(row) },
  { label: '删除', icon: Delete, type: 'danger', onClick: () => handleDelete(row) },
]

onMounted(() => {
  loadDictionaries()
})
</script>

<style scoped lang="less">
.page-container {
  .card-header {
    display: flex;
    justify-content: space-between;
    align-items: center;

    h2 {
      margin: 0;
      font-size: 18px;
    }
  }

  .filter-row {
    margin-bottom: 20px;
  }
}
</style>
