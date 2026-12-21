import base from '../../vite.config.js'
export default async options => {
 const config = await base(options)
 return { ...config, preview: { proxy: config.server.proxy, headers: {
  'Content-Security-Policy': "default-src 'self'; connect-src 'self' ws: wss:; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; font-src 'self' data:; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
  'X-Content-Type-Options': 'nosniff',
 } }, optimizeDeps: { noDiscovery: true, include: ['vue','vue-router','pinia','axios','element-plus','@element-plus/icons-vue','echarts','xterm','xterm-addon-fit','vditor','markdown-it','dompurify','highlight.js/lib/common'] } }
}
