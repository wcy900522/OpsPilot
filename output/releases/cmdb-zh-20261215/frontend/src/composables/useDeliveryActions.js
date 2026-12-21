import { computed, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useAuthStore } from '@/stores/auth'
import * as api from '@/api/cicd'

export function useDeliveryActions(refresh, { rollback = false } = {}) {
  const auth=useAuthStore()
  const canManage=computed(()=>['admin','operator'].includes(auth.user?.role))
  const busy = ref(null)
  const idFor = row => rollback ? row.release_id : row.id
  async function submit(row, operation, success) {
    if (busy.value != null) return
    busy.value = row.id
    try { await operation(idFor(row)); ElMessage.success(success); await refresh() }
    catch { /* The API interceptor displays the error. */ }
    finally { busy.value = null }
  }
  const approve = row => submit(row, api.approveRelease, '审批已通过')
  const execute = row => submit(row, id => api.executeRelease(id, {}), row.pipeline_id ? '已启动并触发流水线' : '已启动执行')
  async function reject(row) {
    const result = await ElMessageBox.prompt('请输入拒绝原因', rollback ? '拒绝回滚' : '拒绝发布', {
      inputType: 'textarea', confirmButtonText: '拒绝', cancelButtonText: '取消',
      inputValidator: value => !!value?.trim(), inputErrorMessage: '请填写拒绝原因',
    }).catch(() => null)
    if (result) await submit(row, id => api.rejectRelease(id, { message: result.value.trim() }), '审批已拒绝')
  }
  return { busy, canManage, approve, reject, execute }
}
