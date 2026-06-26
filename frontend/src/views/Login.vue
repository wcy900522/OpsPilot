<template>
  <div class="login-page">
    <!-- animated particle-network background -->
    <canvas ref="canvas" class="bg-canvas"></canvas>
    <div class="scanline"></div>

    <div class="login-card">
      <div class="login-brand">
        <span class="logo">☁️</span>
        <h1>OpsPilot</h1>
        <p class="subtitle">企业级 · 多云资源管理平台</p>
      </div>

      <el-form
        ref="formRef"
        :model="form"
        :rules="rules"
        size="large"
        @submit.prevent="onSubmit"
      >
        <el-form-item prop="username">
          <el-input
            v-model="form.username"
            placeholder="用户名"
            :prefix-icon="User"
            autocomplete="username"
          />
        </el-form-item>
        <el-form-item prop="password">
          <el-input
            v-model="form.password"
            type="password"
            placeholder="密码"
            :prefix-icon="Lock"
            show-password
            autocomplete="current-password"
            @keyup.enter="onSubmit"
          />
        </el-form-item>
        <el-form-item>
          <el-button
            type="primary"
            class="submit"
            :loading="loading"
            native-type="submit"
          >
            登 录
          </el-button>
        </el-form-item>
      </el-form>

      <p class="hint text-muted">默认账号 admin / Admin@123456</p>
    </div>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Lock, User } from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()

const formRef = ref()
const loading = ref(false)
const form = reactive({ username: 'admin', password: '' })

const rules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}

async function onSubmit() {
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return
  loading.value = true
  try {
    await auth.login({ username: form.username, password: form.password })
    ElMessage.success('登录成功')
    const redirect = route.query.redirect
    router.replace(typeof redirect === 'string' ? redirect : { name: 'dashboard' })
  } catch {
    // request.js already surfaced the error message.
  } finally {
    loading.value = false
  }
}

/* ---- Particle-network canvas background ---- */
const canvas = ref(null)
let ctx = null
let raf = null
let particles = []
let width = 0
let height = 0

function resize() {
  if (!canvas.value) return
  width = canvas.value.width = canvas.value.offsetWidth
  height = canvas.value.height = canvas.value.offsetHeight
}

function initParticles() {
  const count = Math.min(90, Math.floor((width * height) / 16000))
  particles = Array.from({ length: count }, () => ({
    x: Math.random() * width,
    y: Math.random() * height,
    vx: (Math.random() - 0.5) * 0.5,
    vy: (Math.random() - 0.5) * 0.5,
  }))
}

function tick() {
  if (!ctx) return
  ctx.clearRect(0, 0, width, height)

  for (const p of particles) {
    p.x += p.vx
    p.y += p.vy
    if (p.x < 0 || p.x > width) p.vx *= -1
    if (p.y < 0 || p.y > height) p.vy *= -1
  }

  // connect near particles
  for (let i = 0; i < particles.length; i++) {
    const a = particles[i]
    for (let j = i + 1; j < particles.length; j++) {
      const b = particles[j]
      const dx = a.x - b.x
      const dy = a.y - b.y
      const dist = Math.hypot(dx, dy)
      if (dist < 130) {
        ctx.strokeStyle = `rgba(0,212,255,${0.16 * (1 - dist / 130)})`
        ctx.lineWidth = 1
        ctx.beginPath()
        ctx.moveTo(a.x, a.y)
        ctx.lineTo(b.x, b.y)
        ctx.stroke()
      }
    }
  }
  // nodes
  for (const p of particles) {
    ctx.fillStyle = 'rgba(90,160,255,0.85)'
    ctx.beginPath()
    ctx.arc(p.x, p.y, 1.6, 0, Math.PI * 2)
    ctx.fill()
  }

  raf = requestAnimationFrame(tick)
}

function onResize() {
  resize()
  initParticles()
}

onMounted(() => {
  ctx = canvas.value.getContext('2d')
  resize()
  initParticles()
  tick()
  window.addEventListener('resize', onResize)
})

onBeforeUnmount(() => {
  cancelAnimationFrame(raf)
  window.removeEventListener('resize', onResize)
})
</script>

<style scoped>
.login-page {
  position: relative;
  height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  background:
    radial-gradient(1000px 700px at 20% 10%, rgba(47, 123, 255, 0.22), transparent 60%),
    radial-gradient(900px 600px at 85% 90%, rgba(124, 92, 255, 0.2), transparent 60%),
    linear-gradient(135deg, #0c1430 0%, #070b18 100%);
}
.bg-canvas {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}
/* slow scanning highlight */
.scanline {
  position: absolute;
  inset: 0;
  pointer-events: none;
  background: linear-gradient(
    180deg,
    transparent 0%,
    rgba(0, 212, 255, 0.06) 50%,
    transparent 100%
  );
  height: 40%;
  animation: scan 7s linear infinite;
}
@keyframes scan {
  0% { transform: translateY(-100%); }
  100% { transform: translateY(350%); }
}

.login-card {
  position: relative;
  z-index: 2;
  width: 400px;
  padding: 44px 38px 30px;
  background: rgba(16, 22, 38, 0.72);
  border: 1px solid rgba(0, 212, 255, 0.25);
  border-radius: 18px;
  backdrop-filter: blur(18px);
  -webkit-backdrop-filter: blur(18px);
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.5),
    0 0 40px rgba(0, 212, 255, 0.12),
    inset 0 1px 0 rgba(255, 255, 255, 0.06);
  animation: fade-up 0.6s ease both;
}
.login-brand {
  text-align: center;
  margin-bottom: 30px;
}
.login-brand .logo {
  font-size: 48px;
  display: inline-block;
  filter: drop-shadow(0 0 14px rgba(0, 212, 255, 0.6));
  animation: pulse-glow 3s ease-in-out infinite;
}
.login-brand h1 {
  margin: 10px 0 6px;
  font-size: 28px;
  font-weight: 700;
  letter-spacing: 3px;
  background: linear-gradient(90deg, #eaf2ff, #00d4ff);
  -webkit-background-clip: text;
  background-clip: text;
  -webkit-text-fill-color: transparent;
}
.subtitle {
  margin: 0;
  color: var(--txt-muted);
  font-size: 13px;
  letter-spacing: 1px;
}
.submit {
  width: 100%;
  letter-spacing: 4px;
  font-weight: 600;
}
.hint {
  text-align: center;
  font-size: 12px;
  margin: 8px 0 0;
}
</style>
