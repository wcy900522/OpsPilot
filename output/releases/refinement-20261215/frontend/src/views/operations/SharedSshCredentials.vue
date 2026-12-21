<template>
  <el-dialog title="共享 SSH 凭据" :model-value="true" width="min(600px, 96vw)" :before-close="close">
    <el-form label-position="top" @submit.prevent>
      <el-form-item label="共享凭据">
        <el-select v-model="selected" :disabled="busy" @change="resetFields">
          <el-option label="创建共享凭据" :value="0" />
          <el-option v-for="p in profiles" :key="p.id" :value="p.id" :label="p.name + ' · ' + p.username" />
        </el-select>
      </el-form-item>
      <template v-if="!selected">
        <el-form-item label="凭据名称"><el-input v-model="name" maxlength="128" /></el-form-item>
        <el-form-item label="SSH 用户名"><el-input v-model="username" maxlength="128" autocomplete="off" /></el-form-item>
        <el-form-item label="认证方式"><el-radio-group v-model="authType" @change="secret = ''">
          <el-radio-button value="private_key">私钥</el-radio-button><el-radio-button value="password">密码</el-radio-button>
        </el-radio-group></el-form-item>
      </template>
      <el-radio-group v-else v-model="mode" :disabled="busy" @change="secret = ''">
        <el-radio-button value="bind">绑定主机</el-radio-button><el-radio-button value="rotate">轮换凭据</el-radio-button>
      </el-radio-group>
      <el-form-item v-if="!selected || mode === 'rotate'" :label="keyMode ? 'SSH 私钥' : 'SSH 密码'">
        <el-input v-model="secret" :type="keyMode ? 'textarea' : 'password'" :rows="5" autocomplete="new-password" :spellcheck="false" />
      </el-form-item>
      <template v-else>
        <el-form-item label="目标主机">
          <el-select v-model="hosts" multiple filterable remote :remote-method="search" :loading="searching" placeholder="搜索主机名或 IP，可多选" :multiple-limit="100">
            <el-option v-for="h in options" :key="h.id" :value="h.id" :label="(h.instance_name || h.instance_id || '主机') + ' · #' + h.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="SSH 端口"><el-input-number v-model="port" :min="1" :max="65535" /></el-form-item>
      </template>
      <el-alert v-if="error" type="error" :closable="false" :title="error" />
    </el-form>
    <template #footer>
      <el-button v-if="selected" type="danger" link :disabled="busy" @click="remove">删除共享凭据</el-button>
      <el-button :disabled="busy" @click="close">关闭</el-button>
      <el-button type="primary" :loading="busy" :disabled="!valid" @click="save">{{ !selected ? '创建' : mode === 'bind' ? '保存绑定' : '确认轮换' }}</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import request from '@/api/request'

const emit = defineEmits(['close', 'changed'])
const profiles = ref([]), selected = ref(0), mode = ref('bind')
const name = ref(''), username = ref(''), secret = ref(''), authType = ref('private_key')
const hosts = ref([]), options = ref([]), port = ref(22)
const busy = ref(false), searching = ref(false), error = ref('')
let searchId = 0
const keyMode = computed(() => (selected.value ? profiles.value.find(p => p.id === selected.value)?.auth_type : authType.value) === 'private_key')
const valid = computed(() => selected.value
  ? (mode.value === 'rotate' ? !!secret.value : hosts.value.length > 0 && Number.isInteger(port.value))
  : !!(name.value.trim() && username.value.trim() && secret.value))
function close() { if (!busy.value) { secret.value = ''; emit('close') } }
function resetFields() { secret.value = ''; hosts.value = []; error.value = ''; mode.value = 'bind'; port.value = 22 }
function failure(e) { return e.response?.data?.message || '操作失败，请重试' }
async function search(keyword) {
  const id = ++searchId
  searching.value = true
  try {
    const data = await request.get('/ops/resources', {params:{keyword, page_size:100}})
    if (id === searchId) options.value = data.items
  } catch (e) { if (id === searchId) error.value = failure(e) }
  finally { if (id === searchId) searching.value = false }
}
onMounted(async () => {
  try { profiles.value = await request.get('/ops/shared-ssh'); await search('') }
  catch (e) { error.value = failure(e) }
})
async function save() {
  if (busy.value || !valid.value) return
  busy.value = true; error.value = ''
  try {
    if (!selected.value) {
      const p = await request.post('/ops/shared-ssh', {name:name.value, username:username.value, auth_type:authType.value, secret:secret.value})
      profiles.value.push(p); selected.value = p.id; resetFields()
      ElMessage.success('凭据已创建，请选择要绑定的主机')
    } else if (mode.value === 'rotate') {
      await request.put(`/ops/shared-ssh/${selected.value}/secret`, {secret:secret.value})
      resetFields(); ElMessage.success('共享凭据已轮换')
    } else {
      const data = await request.post(`/ops/shared-ssh/${selected.value}/bindings`, {resource_ids:hosts.value, port:port.value})
      ElMessage.success(`已绑定 ${data.resource_ids.length} 台主机`); hosts.value = []; emit('changed')
    }
  } catch (e) { error.value = failure(e) } finally { busy.value = false }
}
async function remove() {
  if (busy.value) return
  try { await ElMessageBox.confirm('确认删除所选共享 SSH 凭据？', '删除凭据') } catch { return }
  busy.value = true
  try {
    await request.delete(`/ops/shared-ssh/${selected.value}`)
    profiles.value = profiles.value.filter(p => p.id !== selected.value)
    selected.value = 0; name.value = ''; username.value = ''; resetFields()
  } catch (e) { error.value = failure(e) } finally { busy.value = false }
}
</script>
