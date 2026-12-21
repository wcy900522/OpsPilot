<template><el-alert :title="title" type="info" :closable="false" show-icon class="setup-guide"><p>{{ description }}</p><ol v-if="steps.length"><li v-for="step in steps" :key="step">{{ step }}</li></ol><slot /></el-alert></template>
<script setup>defineProps({ title: { type: String, default: '接入指引' }, description: String, steps: { type: Array, default: () => [] } })</script>
<style scoped>.setup-guide{margin-bottom:16px}.setup-guide p{margin:4px 0}.setup-guide ol{margin:6px 0;padding-left:20px;line-height:1.8}</style>
