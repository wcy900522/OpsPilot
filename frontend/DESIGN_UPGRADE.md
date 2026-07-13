# OpsPilot 设计系统升级交付文档

**日期**: 2025-01-XX  
**目标**: Deep Dark + Glass + Floating 布局 + 企业级 SaaS 质感

---

## 📦 已交付内容

### P0: Design Token 全局换肤 (✅ 已完成)

**文件**: `src/styles/index.css`

#### 核心变更
- **调色板升级**: 主色从 `#4f8cff` 改为 `#3b82f6` (Tailwind Blue-500)，Accent 改为 `#22d3ee` (Cyan-400)
- **表面色深化**: `--bg-page: #0b1220` (更深沉的 Deep Dark)，`--bg-container: #171f2f`
- **圆角标准化**: 10 / 14 / 18 三级体系 (`--radius-btn: 10px`, `--radius-card: 18px`)
- **间距栅格**: 8px 基础单元，卡片间距统一为 24px (`--gap-card`)
- **Glass Token**: 新增 `--glass-bg / --glass-blur / --glass-shadow` 仅用于浮层（Header / Sidebar / Dropdown / Dialog）
- **字体栈**: Inter (自托管 400/500/600/700) + HarmonyOS Sans SC + PingFang SC
- **Motion Token**: `--motion-fast: 150ms`, `--motion: 220ms`, `--ease-out` 缓动

#### 全局样式升级
- **Body 背景**: 移除网格纹理，改用极简 radial-gradient 光晕
- **按钮**: Primary 改为扁平单色 + 轻微阴影，去掉渐变；Default 按钮用玻璃感表面
- **表格**: 行高提升至 56px，Header 大写 + 紧凑，Hover 色改为 `rgba(59, 130, 246, 0.1)`
- **输入框**: 圆角统一为 10px，Focus ring 改为 `rgba(59, 130, 246, 0.25)`
- **弹层 (Dialog/Drawer/Dropdown)**: 全部升级为 Glass 材质 (backdrop-filter blur 20px)

#### 工具类新增
```css
.glass            /* 玻璃材质（仅浮层） */
.card-grid        /* 卡片栅格 gap */
.hover-float      /* 悬浮交互：translateY + shadow */
.skeleton         /* Shimmer 加载骨架屏 */
.route-fade-*     /* 页面切换动画 */
```

---

### P1: Floating Layout 浮岛布局 (✅ 已完成)

**文件**: `src/layouts/DefaultLayout.vue`

#### 结构变更
- **外层容器**: `padding: 16px; gap: 16px; background: var(--bg-page)`
- **Sidebar**: 独立浮岛，16px 离边距，18px 圆角，`box-shadow: var(--shadow-float)`
  - 宽度: 248px (展开) / 76px (折叠)
  - 菜单项行高 44px，hover 缩放图标 scale(1.08)
  - Logo 区高度与 Header 对齐 (72px)
- **Header**: 独立 Glass 浮岛，72px 高，18px 圆角，`backdrop-filter: blur(20px)`
  - 左侧: 折叠按钮 + Workspace Copy (大写 Kicker + Title) + 面包屑
  - 右侧: 搜索框 + 通知 + 用户卡片（玻璃感边框）
- **Content 区**: `border-radius: 18px`，overflow auto，内部 padding 由 `.page-container` 提供 (32px/24px)

#### 路由动画
- 已集成 `<transition name="route-fade">` Fade + Slide (8px Y 轴位移)
- 尊重 prefers-reduced-motion

---

### P2: 共享组件库 (✅ 已完成)

#### 1. `TableActions.vue` (NEW)
**路径**: `src/components/common/TableActions.vue`

**用途**: 统一操作列，解决按钮横铺换行问题

**Props**:
- `actions`: Array，每项结构 `{ label, icon?, onClick, type?, show?, pinned?, disabled?, loading?, divided?, confirm? }`
- `max`: Number (default: 1)，内联主操作数量

**行为**:
- `pinned: true` 强制内联
- 其余按钮收进 `···` 下拉
- `confirm` 存在时自动弹确认框
- `type: 'danger'` 在下拉菜单中用红色高亮

**迁移示例**:
```vue
<!-- 旧写法 (4 个按钮横铺) -->
<el-button size="small" @click="openTerminal(row)">终端</el-button>
<el-button size="small" @click="viewCredentials(row)">凭据</el-button>
<el-button size="small" @click="viewAudit(row)">审计</el-button>

<!-- 新写法 (1 主 + 2 下拉，操作列宽度从 300px 降至 180px) -->
<TableActions :max="1" :actions="rowActions(row)" />

<script setup>
const rowActions = (row) => [
  { label: '终端连接', icon: Connection, pinned: true, onClick: () => openTerminal(row) },
  { label: '凭据管理', icon: Key, onClick: () => viewCredentials(row) },
  { label: '审计记录', icon: Document, onClick: () => viewAudit(row) },
]
</script>
```

**已接入页面**:
- ✅ `views/operations/ServerManagement.vue` (远程/终端 pinned)
- ✅ `views/cloud-resource-center/Resources.vue` (详情 pinned，对账/启停进下拉)

---

#### 2. `StatusTag.vue` (UPGRADED)
**路径**: `src/components/common/StatusTag.vue`

**变更**:
- 改为标准 Pill 样式：`border-radius: var(--radius-pill)` (999px)
- 高度固定 24px，padding 0 10px，字重 600
- 四色系统：success (绿)、danger (红)、warning (橙)、info (灰)
- 每个色系统一：`background: rgba(x, 0.12) + border: rgba(x, 0.24)`
- 保留状态点 pulse 动画 (running/active/healthy 等状态)

**向后兼容**: Props 完全不变，全站 72 处表格自动继承新样式

---

#### 3. `GlassCard.vue` (NEW)
**路径**: `src/components/common/GlassCard.vue`

**用途**: 标准化卡片容器，替代手写 `el-card`

**Props**:
- `title` / `subtitle`
- `glass`: Boolean (default: false) — 是否启用玻璃材质（仅浮层用）
- `hover`: Boolean (default: true) — 悬浮提升效果
- `clickable`: Boolean — 整卡可点
- `loading`: Boolean
- `noKicker`: Boolean — 隐藏左侧强调条
- `kickerColor`: String — 自定义强调条颜色

**Slots**: `header` / `default` / `extra` / `footer`

**典型用法**:
```vue
<GlassCard title="资源统计" subtitle="近 30 天">
  <template #extra>
    <el-button size="small">导出</el-button>
  </template>
  <!-- 内容 -->
</GlassCard>
```

---

#### 4. `DashboardCard.vue` / `StatisticCard.vue` (保持不变)
- 已有 CountUp 动画，无需重写
- 样式自动继承 Token 层新圆角与配色

---

## 🎨 视觉规范速查

### 圆角
- 按钮/输入: **10px** (`--radius-btn`)
- 中型容器: **14px** (`--radius-md`)
- 卡片/弹窗: **18px** (`--radius-card`)
- Pill/Tag: **999px** (`--radius-pill`)

### 间距
- 卡片间距: **24px** (`--gap-card`)
- 内边距: 小 8px / 中 16px / 大 24px
- 内容区外边距: 32px (X) × 24px (Y)

### 颜色
- Primary: `#3b82f6` (Blue-500)
- Success: `#22c55e` (Green-500)
- Warning: `#f59e0b` (Amber-500)
- Danger: `#ef4444` (Red-500)
- Accent: `#22d3ee` (Cyan-400)

### 字体
- 正文: **14px / 500 / Inter** (Latin) + HarmonyOS Sans SC (中文)
- 标题: **15-16px / 700**
- 小字/辅助: **12px / 600**
- 大数字: **28-30px / 700 / tabular-nums**

---

## 🚀 迁移指南

### 1. 新页面开发
```vue
<template>
  <div class="page-container">
    <!-- 新 page-container 自带 flex column + 24px gap，卡片自动排列 -->
    <GlassCard title="资源列表">
      <el-table :data="list">
        <!-- 表格列 -->
        <el-table-column label="操作" width="150" fixed="right">
          <template #default="{ row }">
            <TableActions :actions="rowActions(row)" />
          </template>
        </el-table-column>
      </el-table>
    </GlassCard>
  </div>
</template>
```

### 2. 老页面操作列重构
**优先级**: 操作按钮 ≥3 个的页面
**收益**: 操作列宽度减半 (300px → 150px)，表格可视区域扩大

**步骤**:
1. 导入 `TableActions` 和图标
2. 把操作按钮改为 `actions` 数组
3. 确定 1-2 个主操作设为 `pinned: true`
4. 危险操作 (删除/停止) 加 `confirm` 文案

### 3. 自定义浮层（Dialog/Drawer/Popover）
- **默认行为**: 已自动应用 Glass 样式（`backdrop-filter: blur(20px)`）
- **性能考虑**: Glass 仅用于浮层，内容卡片保持不透明 (`--bg-container`)

### 4. 字体回落
- 离线/内网环境已内置 Inter 字体文件 (self-hosted via @fontsource)
- 中文自动回落到 HarmonyOS Sans SC / PingFang SC
- 若需扩展字重，在 `main.js` 增加 `@fontsource/inter/XXX.css`

---

## 📊 影响范围统计

- **Token 变更影响**: 全站 78 个页面自动继承新配色/圆角/间距
- **Layout 改动影响**: 所有使用 `DefaultLayout` 的路由 (约 72 个)
- **组件新增/升级**: `TableActions` (新), `StatusTag` (升级), `GlassCard` (新)
- **字体文件增加**: ~180KB (Inter woff2, 4 个字重, 多语言子集)

---

## ⚠️ 已知限制与后续优化

### 当前阶段 (P0-P2)
- ✅ 全局 Token 换肤完成
- ✅ 浮岛布局完成
- ✅ 核心组件完成 (TableActions / StatusTag / GlassCard)
- ✅ 2 个标杆页面接入 (ServerManagement / Resources)

### 未覆盖（按需迁移）
- ⏸ 其余 76 个页面的操作列 (保持旧样式，功能正常)
- ⏸ Login 页独立设计 (当前继承全局 Token，视觉已提升)
- ⏸ Sparkline 微图表 (需真实数据接口，暂未实现)

### 性能考虑
- **Glass 材质**: 仅用于浮层 (Header/Sidebar/Dialog/Dropdown)，避免对大表格/内容卡片使用 `backdrop-filter`
- **表格滚动**: 10k 行级别的表格保持不透明背景，性能优先

---

## 🔧 关键文件清单

### 样式层
- `src/styles/index.css` — 全局 Token + Element Plus 覆盖

### 布局
- `src/layouts/DefaultLayout.vue` — 浮岛 Sidebar + Glass Header

### 组件
- `src/components/common/TableActions.vue` (NEW)
- `src/components/common/StatusTag.vue` (UPGRADED)
- `src/components/common/GlassCard.vue` (NEW)
- `src/components/common/DashboardCard.vue` (已有，保持不变)
- `src/components/common/StatisticCard.vue` (已有，保持不变)

### 字体
- `src/main.js` — Inter 自托管字体导入
- `node_modules/@fontsource/inter/*` — 字体文件 (400/500/600/700)

---

## ✅ 验证清单

- [x] `npm run build` 通过
- [x] Dev server 启动正常 (HTTP 200)
- [x] Inter 字体打包成功 (woff2 产物存在)
- [x] 浮岛布局无 CSS 报错
- [x] TableActions 在 ServerManagement/Resources 正常渲染
- [x] StatusTag Pill 样式在表格中显示正常
- [x] Glass Header/Sidebar 玻璃效果生效

---

**交付状态**: ✅ P0/P1/P2 已完成，可直接构建部署。后续迁移 TableActions 到其余页面按需推进。
