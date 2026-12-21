<template>
  <section aria-label="构建日志" class="log-reader">
    <div class="log-tools">
      <el-input v-model="query" clearable aria-label="查找日志行" placeholder="查找日志行" />
      <el-button @click="jumpFailure" :disabled="failure < 0">首个失败行</el-button>
      <span role="status">{{ matches.length }} 行</span>
    </div>
    <p v-if="!matches.length">{{ query ? '没有匹配行' : '暂无构建日志' }}</p>
    <ol v-else ref="panel" class="log-lines" aria-label="日志行" tabindex="0">
      <li v-for="line in visible" :key="line.index" :value="line.index + 1" :class="{selected:line.index === selected}"><span>{{ line.offset < 0 ? line.text : line.text.slice(0,line.offset) }}</span><template v-if="line.offset >= 0"><mark>{{ line.text.slice(line.offset, line.offset + query.length) }}</mark>{{ line.text.slice(line.offset + query.length) }}</template></li>
    </ol>
    <el-pagination v-if="matches.length > size" v-model:current-page="page" :page-size="size" :total="matches.length" layout="prev, pager, next" :pager-count="5" />
  </section>
</template>
<script setup>
import { computed, ref, watch, nextTick } from 'vue'
const props = defineProps({text: {type:String, default:''}})
const query = ref(''), page = ref(1), selected = ref(-1), size = 80, panel = ref(null)
const lines = computed(() => props.text ? props.text.split(/\r?\n/) : [])
const matches = computed(() => {
  const needle = query.value.toLowerCase()
  return lines.value.flatMap((text,index) => {
    const offset = needle ? text.toLowerCase().indexOf(needle) : -1
    return !needle || offset >= 0 ? [{text,index,offset}] : []
  })
})
const visible = computed(() => matches.value.slice((page.value-1)*size,page.value*size))
const failure = computed(() => matches.value.findIndex(row => /\b(error|fatal|failed|failure)\b|失败|错误/i.test(row.text)))
async function jumpFailure() {
  if (failure.value < 0) return
  selected.value = matches.value[failure.value].index
  page.value = Math.floor(failure.value / size) + 1
  await nextTick(); panel.value?.querySelector('.selected')?.scrollIntoView({block:'nearest'})
}
watch([query, () => props.text], () => {page.value=1;selected.value=-1}, {flush:'sync'})
</script>
<style scoped>
.log-tools{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.log-tools .el-input{width:min(100%,240px)}.log-lines{max-height:50dvh;overflow:auto;padding:8px 12px 8px 5em;background:var(--bg-input);font:13px/1.7 var(--font-mono);font-variant-numeric:tabular-nums}.log-lines li{white-space:pre-wrap;overflow-wrap:anywhere;min-height:1.7em}.log-lines mark,.log-lines .selected{background:var(--color-warning-soft);color:var(--text-primary)}
</style>
