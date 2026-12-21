<template>
  <div class="page-container ui-workbench">
    <PageHeader :title="&quot;权限管理&quot;" icon="Setting" accent="var(--color-primary)"><template #actions><el-button v-if="isAdmin" type="primary" @click="showCreateDialog = true">
            新增权限
          </el-button></template></PageHeader>
    <QueryFeedback :state="pageQueryState" />
    <DataTableCard>


      <el-alert
        type="info"
        :closable="false"
        show-icon
        style="margin-bottom: 16px"
        :title="isAdmin ? '可在角色管理中为自定义角色分配权限。' : '可在角色管理中查看各角色的授权明细。'"
      />

      <el-table class="list-data-table"
        :data="permissions"
        stripe
        row-key="id"
        default-expand-all
        v-loading="(loading) || pageQueryState.loading"
      >
        <el-table-column v-bind="listColumns.name" prop="name" label="权限名称" />
        <el-table-column v-bind="listColumns.key" prop="code" label="编码" />
        <el-table-column prop="resource" label="资源" width="140" />
        <el-table-column prop="action" label="动作" width="120" />
        <el-table-column prop="description" label="描述" min-width="160" show-overflow-tooltip />
      <template #empty><ListEmptyState :error="pageQueryState.error" :loading="pageQueryState.loading" :title="&quot;暂无记录&quot;" @retry="pageQueryState.retry" /></template></el-table>
    </DataTableCard>

    <!-- 新增权限对话框 -->
    <el-dialog :close-on-click-modal="!saving" :close-on-press-escape="!saving" :show-close="!saving" v-model="showCreateDialog" title="新增权限" width="520px">
      <el-form :disabled="saving" ref="formRef" :model="formData" :rules="formRules" label-width="90px">
        <el-form-item label="权限名称" prop="name">
          <el-input v-model="formData.name" placeholder="如 用户:创建" />
        </el-form-item>
        <el-form-item label="权限编码" prop="code">
          <el-input v-model="formData.code" placeholder="如 user:create" />
        </el-form-item>
        <el-form-item label="资源" prop="resource">
          <el-input v-model="formData.resource" placeholder="如 user" />
        </el-form-item>
        <el-form-item label="动作" prop="action">
          <el-input v-model="formData.action" placeholder="如 create / read / update" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="formData.description" type="textarea" :rows="2" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button :disabled="saving" @click="showCreateDialog = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleSave">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import DataTableCard from '@/components/common/DataTableCard.vue'
import { listColumns } from '@/components/common/listColumns'
import { ref, reactive, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import type { FormInstance, FormRules } from 'element-plus'
import * as systemApi from '@/api/system'
import { usePageQuery } from '@/composables/usePageQuery'
import QueryFeedback from '@/components/common/QueryFeedback.vue'
import ListEmptyState from '@/components/common/ListEmptyState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import { usePermission } from '@/composables/usePermission'
const { isAdmin } = usePermission()
const pageQueryState = usePageQuery()


const loading = ref(false)
const saving = ref(false)
const permissions = ref<any[]>([])
const showCreateDialog = ref(false)
const formRef = ref<FormInstance>()

const formData = reactive({
  name: '',
  code: '',
  resource: '',
  action: '',
  description: '',
})

const formRules: FormRules = {
  name: [{ required: true, message: '请输入权限名称', trigger: 'blur' }],
  code: [{ required: true, message: '请输入权限编码', trigger: 'blur' }],
}

const loadPermissions = async () => {
  return pageQueryState.run("loadPermissions", async (_isCurrentQuery) => {
  permissions.value=[]


  loading.value = true
  try {
    const _queriedValue0 = (await systemApi.listPermissions()) || [];
 if (!_isCurrentQuery()) return;
 permissions.value = _queriedValue0;
 if (!_isCurrentQuery()) return;

  } catch (queryCause) {
 if (!_isCurrentQuery()) return; pageQueryState.fail("loadPermissions", queryCause);

    /* handled by interceptor */
  } finally {
    loading.value = false
  }

  })
}

const handleSave = async () => {
  if (!formRef.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid || saving.value) return
  saving.value = true
  try {
    await systemApi.createPermission({ ...formData })
    ElMessage.success('权限创建成功')
    showCreateDialog.value = false
    Object.assign(formData, {
      name: '',
      code: '',
      resource: '',
      action: '',
      description: '',
    })
    loadPermissions()
  } catch {
    /* handled by interceptor */
  } finally {
    saving.value = false
  }
}

onMounted(() => {
  loadPermissions()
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
}
</style>
