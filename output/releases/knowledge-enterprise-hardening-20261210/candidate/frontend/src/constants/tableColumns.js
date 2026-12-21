/**
 * 全局 Table 列宽 / 字段类型规范（单一事实来源）
 * =====================================================================
 * 目的：所有资源列表页共用同一套「按字段类型」的列宽与溢出策略，
 *       杜绝各页面平均分配、随手拍宽度导致的 Badge 截断 / 按钮压缩 /
 *       列内容重叠问题。新增资源页面直接引用本模块，无需再调列宽。
 *
 * 使用方式（模板中）：
 *   import { CW, colProps } from '@/constants/tableColumns'
 *
 *   // 方式一：直接取宽度常量
 *   <el-table-column label="状态" :width="CW.status"> ... </el-table-column>
 *
 *   // 方式二：按字段类型一次性展开固定宽 + 溢出策略
 *   <el-table-column label="实例ID" prop="instance_id" v-bind="colProps.id" />
 *
 * 字段类型分两类：
 *   ① 固定宽列（fixed width）—— 内容长度可预期，必须完整显示、不省略：
 *      Status / Provider / Region / Type / Zone / Time / IP / 数字 / 操作
 *   ② 弹性宽列（min-width，吸收剩余空间，可省略 + Tooltip）：
 *      Name / ID / Description / URL / ARN 等长文本
 *
 * 铁律：
 *   - 一张表最多 1~2 个弹性列（主标识列 + 至多 1 个长文本列），其余固定宽，
 *     避免多个自适应列互相挤压。
 *   - 固定宽列永不加 show-overflow-tooltip（不省略）。
 *   - 弹性列必须加 show-overflow-tooltip（省略 + 悬停全文）。
 *   - 列总宽超出容器时由表格横向滚动兜底（见全局样式），绝不靠压缩列宽。
 */

/** 固定宽度常量（px），按字段语义取值 */
export const CW = {
  // —— 标识 / 状态类：固定宽，完整显示 ——
  status: 120,   // 状态 Badge（含英文 Available/Unavailable）
  provider: 110, // 云厂商 / Provider
  region: 110,   // 地域 / Region
  zone: 110,     // 可用区 / AZ
  type: 110,     // 类型 / 等级 / 协议
  // —— 时间类：固定宽，保证完整日期时间 ——
  time: 170,     // 创建 / 更新 / 同步时间
  // —— 网络 / 数值类 ——
  ip: 140,       // 内网 / 公网 IP
  number: 100,   // 计数 / 端口 / 大小 / 数量
  id: 80,        // 纯数字自增 ID
  // —— 操作类：固定宽，不参与压缩 ——
  action: 120,       // 常规操作列（详情 + 操作▼）
  actionWide: 150,   // 主操作文字较长时（如 RDP登录 / 终端连接）
}

/** 弹性列最小宽度（配合 min-width 使用） */
export const CW_FLEX = {
  name: 180,  // 主标识列（名称 / 实例名 / 主机名）
  text: 160,  // 长文本（实例ID / 描述 / URL / ARN / 路径）
}

/**
 * 按字段类型一次性绑定「宽度 + 溢出策略」的 props 集。
 * 固定宽列不省略；弹性列 min-width + 省略 + Tooltip。
 */
export const colProps = {
  // 固定宽（不省略）
  status: { width: CW.status },
  provider: { width: CW.provider },
  region: { width: CW.region },
  zone: { width: CW.zone },
  type: { width: CW.type },
  time: { width: CW.time },
  ip: { width: CW.ip },
  number: { width: CW.number },
  id: { width: CW.id },
  action: { width: CW.action, fixed: 'right' },
  actionWide: { width: CW.actionWide, fixed: 'right' },
  // 弹性宽（省略 + Tooltip）
  name: { minWidth: CW_FLEX.name, showOverflowTooltip: true },
  text: { minWidth: CW_FLEX.text, showOverflowTooltip: true },
}
