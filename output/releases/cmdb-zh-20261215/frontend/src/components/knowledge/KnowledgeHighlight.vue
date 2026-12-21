<template><template v-for="(part,i) in parts" :key="i"><mark v-if="part.hit">{{ part.text }}</mark><template v-else>{{ part.text }}</template></template></template>
<script setup>
import { computed } from 'vue'
const props=defineProps({text:{type:String,default:''},query:{type:String,default:''}})
const parts=computed(()=>{const terms=props.query.trim().split(/\s+/).filter(Boolean).map(s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'));if(!terms.length)return [{text:props.text,hit:false}];const expr=new RegExp(`(${terms.join('|')})`,'gi');return props.text.split(expr).map((text,i)=>({text,hit:i%2===1}))})
</script>
<style scoped>mark{background:var(--color-primary-soft);color:var(--color-primary-light);padding:0 1px;border-radius:2px}</style>
