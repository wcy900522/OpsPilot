<template>
  <canvas ref="canvas" class="login-flow" aria-hidden="true" />
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { useUiPreferences } from '@/composables/useUiPreferences'

const canvas = ref<HTMLCanvasElement>()
const { theme, motionEnabled } = useUiPreferences()
let frame = 0
let observer: ResizeObserver | undefined

onMounted(() => {
  const surface = canvas.value!
  const context = surface.getContext('2d')
  if (!context) return
  const ctx = context
  let width = 0, height = 0, elapsed = 0, last = 0
  let ink: CanvasGradient, grid: string, pulse: string
  const tau = Math.PI * 2

  // Each strand shifts out of phase as the band twists. Signals follow the same path.
  function ribbon(bottom: boolean) {
    const direction = bottom ? -1 : 1
    const time = elapsed * 0.00026 + (bottom ? 2.4 : 0)
    const amplitude = Math.min(height * 0.12, width * 0.17, 148)
    const count = width < 640 ? 17 : 29
    const steps = Math.ceil(width / 10)
    const origin = bottom ? height : 0
    for (let i = 0; i < count; i++) {
      const strand = i / (count - 1) - 0.5
      const offset = strand * 1.7
      const y = (u: number) => origin + direction * (height * 0.137 + amplitude * (
        0.62 * Math.sin(tau * u + time + offset) +
        0.35 * Math.cos(tau * u * 2.1 - time * 0.72 - offset) +
        strand * (0.76 + 0.55 * Math.sin(tau * u * 1.5 + time))
      ))
      ctx.beginPath()
      for (let j = 0; j <= steps; j++) ctx.lineTo(width * j / steps, y(j / steps))
      ctx.strokeStyle = ink
      ctx.lineWidth = i % 7 === 0 ? 1.1 : 0.75
      ctx.globalAlpha = i % 7 === 0 ? 0.48 : 0.23
      ctx.stroke()

      if (i % 4 !== 0) continue
      const progress = (elapsed / (14000 + i * 340) + i * 0.381 + (bottom ? 0.3 : 0)) % 1
      const head = bottom ? 1 - progress : progress
      const tail = head - direction * Math.min(0.16, 108 / width)
      const trail = ctx.createLinearGradient(tail * width, 0, head * width, 0)
      trail.addColorStop(0, 'transparent')
      trail.addColorStop(1, pulse)
      ctx.strokeStyle = trail
      ctx.globalAlpha = 0.9
      ctx.lineWidth = 1.5
      ctx.beginPath()
      for (let k = 0; k <= 14; k++) {
        const u = tail + (head - tail) * k / 14
        ctx.lineTo(u * width, y(u))
      }
      ctx.stroke()
    }
  }

  function draw() {
    if (!width || !height) return
    ctx.clearRect(0, 0, width, height)
    ctx.globalAlpha = 1
    ctx.fillStyle = grid
    for (let x = width / 2 % 48; x < width; x += 48) {
      for (let y = height / 2 % 48; y < height; y += 48) {
        ctx.fillRect(x, y, 1.5, 1.5)
        if ((x - width / 2) % 192 === 0 && (y - height / 2) % 192 === 0) {
          ctx.fillRect(x - 3, y, 7, 1)
          ctx.fillRect(x, y - 3, 1, 7)
        }
      }
    }
    ribbon(false)
    ribbon(true)
  }

  function refresh() {
    width = surface.clientWidth
    height = surface.clientHeight
    // Bound the backing store on high-DPI displays.
    const scale = Math.min(devicePixelRatio, 2, Math.sqrt(2800000 / Math.max(1, width * height)))
    surface.width = Math.round(width * scale)
    surface.height = Math.round(height * scale)
    ctx.setTransform(scale, 0, 0, scale, 0, 0)
    const style = getComputedStyle(surface)
    ink = ctx.createLinearGradient(0, 0, width, 0)
    ink.addColorStop(0, style.getPropertyValue('--flow-edge'))
    ink.addColorStop(0.48, style.getPropertyValue('--flow-mid'))
    ink.addColorStop(1, style.getPropertyValue('--flow-end'))
    grid = style.getPropertyValue('--flow-grid')
    pulse = style.getPropertyValue('--flow-pulse')
    draw()
  }

  function tick(now: number) {
    if (now - last >= 1000 / 30 - 1) {
      elapsed += Math.min(80, now - last)
      last = now
      draw()
    }
    frame = requestAnimationFrame(tick)
  }
  observer = new ResizeObserver(refresh)
  observer.observe(surface)
  watch(theme, refresh, { flush: 'post' })
  watch(motionEnabled, enabled => {
    cancelAnimationFrame(frame)
    last = performance.now()
    if (enabled) frame = requestAnimationFrame(tick)
  }, { immediate: true })
})

onUnmounted(() => {
  cancelAnimationFrame(frame)
  observer?.disconnect()
})
</script>

<style scoped>
.login-flow {
  position: fixed;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
  --flow-edge: var(--data-accent);
  --flow-mid: var(--support-blue);
  --flow-end: #a5b4fc;
  --flow-grid: rgb(136 187 235 / 23%);
  --flow-pulse: #b4f9f2;
  background: linear-gradient(120deg, #0b2030, var(--bg-page) 45%, #121c38);
}
html[data-theme="light"] .login-flow {
  --flow-edge: #0b9489;
  --flow-mid: #3476ca;
  --flow-end: #5875cc;
  --flow-grid: rgb(42 94 152 / 21%);
  --flow-pulse: #0369a1;
  background: linear-gradient(120deg, #e2f4f5, var(--bg-page) 45%, #e4ebfb);
}
</style>
