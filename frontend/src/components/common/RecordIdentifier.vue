<template>
  <div class="record-identifier">
    <code ref="textNode">{{ text || '未获取' }}</code>
    <el-button v-if="text" text :icon="CopyDocument" :aria-label="`复制${label}`" :title="`复制${label}`" @click="copy" />
  </div>
</template>
<script setup>
import { computed, ref } from 'vue'
import { CopyDocument } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
const props = defineProps({value:[String,Number], label:{type:String,required:true}})
const text = computed(() => props.value == null ? '' : String(props.value))
const textNode = ref(null)
async function copy() {
  try {
    await navigator.clipboard.writeText(text.value)
    ElMessage.success('已复制' + props.label)
  } catch {
    if (!textNode.value) return
    const range = document.createRange()
    range.selectNodeContents(textNode.value)
    const selection = window.getSelection()
    selection?.removeAllRanges(); selection?.addRange(range)
    ElMessage.info('请手动复制所选标识')
  }
}
</script>
<style scoped>
.record-identifier{display:flex;align-items:center;gap:8px;min-width:0}.record-identifier code{min-width:0;overflow-wrap:anywhere;user-select:all;font-family:var(--font-mono)}.record-identifier .el-button{flex:none;min-width:44px;min-height:44px}.record-identifier .el-button:focus-visible{outline:2px solid var(--color-primary)}
</style>
