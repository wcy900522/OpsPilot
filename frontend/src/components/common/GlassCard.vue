<template>
  <div
    class="glass-card"
    :class="{
      'glass-card--glass': glass,
      'glass-card--hover': hover,
      'glass-card--clickable': clickable,
    }"
    @click="clickable && $emit('click')"
  >
    <div v-if="title || $slots.header || $slots.extra" class="glass-card__header">
      <slot name="header">
        <div class="glass-card__title-group">
          <div v-if="!noKicker" class="glass-card__kicker" :style="kickerStyle"></div>
          <div class="glass-card__title-content">
            <h3 class="glass-card__title">{{ title }}</h3>
            <p v-if="subtitle" class="glass-card__subtitle">{{ subtitle }}</p>
          </div>
        </div>
      </slot>
      <div v-if="$slots.extra" class="glass-card__extra">
        <slot name="extra" />
      </div>
    </div>

    <div class="glass-card__body" v-loading="loading">
      <slot />
    </div>

    <div v-if="$slots.footer" class="glass-card__footer">
      <slot name="footer" />
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  title: { type: String, default: '' },
  subtitle: { type: String, default: '' },
  glass: { type: Boolean, default: false },  // 是否使用玻璃材质（仅浮层用）
  hover: { type: Boolean, default: true },   // hover 提升效果
  clickable: { type: Boolean, default: false },
  loading: { type: Boolean, default: false },
  noKicker: { type: Boolean, default: false },
  kickerColor: { type: String, default: '' },
})

defineEmits(['click'])

const kickerStyle = computed(() => {
  if (!props.kickerColor) return {}
  return {
    background: props.kickerColor,
  }
})
</script>

<style scoped>
.glass-card {
  background: var(--bg-container);
  border: 1px solid var(--border-color);
  border-radius: var(--radius-card);
  overflow: hidden;
  display: flex;
  flex-direction: column;
  box-shadow: var(--shadow-sm);
  transition: border-color var(--motion) var(--ease-out),
              box-shadow var(--motion) var(--ease-out),
              transform var(--motion) var(--ease-out);
}

/* Glass 材质（仅用于浮层组件，内容卡片不用） */
.glass-card--glass {
  background: var(--glass-bg);
  backdrop-filter: blur(var(--glass-blur));
  -webkit-backdrop-filter: blur(var(--glass-blur));
  border-color: var(--glass-border);
  box-shadow: var(--shadow-lg);
}

.glass-card--hover:hover {
  border-color: rgba(59, 130, 246, 0.34);
  box-shadow: var(--shadow-md);
}

.glass-card--clickable {
  cursor: pointer;
}

.glass-card--clickable.glass-card--hover:hover {
  transform: translateY(-3px);
}

.glass-card__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 56px;
  padding: 16px 20px;
  border-bottom: 1px solid var(--divider);
  flex-shrink: 0;
}

.glass-card__title-group {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
  flex: 1;
}

.glass-card__kicker {
  width: 3px;
  height: 24px;
  border-radius: var(--radius-pill);
  background: var(--color-primary);
  flex-shrink: 0;
}

.glass-card__title-content {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.glass-card__title {
  font-size: 15px;
  font-weight: 700;
  color: var(--text-primary);
  line-height: 1.3;
  margin: 0;
}

.glass-card__subtitle {
  font-size: 12px;
  color: var(--text-tertiary);
  line-height: 1.3;
  margin: 0;
}

.glass-card__extra {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.glass-card__body {
  padding: 20px;
  flex: 1;
  min-height: 0;
  overflow-y: auto;
}

.glass-card__footer {
  padding: 14px 20px;
  border-top: 1px solid var(--divider);
  flex-shrink: 0;
}
</style>
