/**
 * Cloud region-code → China-map province mapping.
 *
 * The dashboard's `regionStats` is keyed by raw provider region codes
 * (e.g. `ap-nanjing`, `cn-beijing`). To plot them on the China map we map each
 * code to a GeoJSON province name (must match src/assets/china.json `name`)
 * and a [lng, lat] coordinate for the glowing scatter marker.
 *
 * Overseas regions have no China-map province; they are returned with
 * `province: null` so callers can list them separately instead of dropping.
 */

// code -> { province (matches geojson name | null), name (friendly), coord }
export const REGION_GEO = {
  // ---- Aliyun (cn-*) ----
  'cn-qingdao': { province: '山东省', name: '青岛', coord: [120.38, 36.07] },
  'cn-beijing': { province: '北京市', name: '北京', coord: [116.405, 39.905] },
  'cn-zhangjiakou': { province: '河北省', name: '张家口', coord: [114.89, 40.81] },
  'cn-huhehaote': { province: '内蒙古自治区', name: '呼和浩特', coord: [111.67, 40.82] },
  'cn-wulanchabu': { province: '内蒙古自治区', name: '乌兰察布', coord: [113.13, 41.0] },
  'cn-hangzhou': { province: '浙江省', name: '杭州', coord: [120.15, 30.29] },
  'cn-shanghai': { province: '上海市', name: '上海', coord: [121.47, 31.23] },
  'cn-nanjing': { province: '江苏省', name: '南京', coord: [118.77, 32.04] },
  'cn-shenzhen': { province: '广东省', name: '深圳', coord: [114.06, 22.55] },
  'cn-heyuan': { province: '广东省', name: '河源', coord: [114.7, 23.74] },
  'cn-guangzhou': { province: '广东省', name: '广州', coord: [113.28, 23.13] },
  'cn-fuzhou': { province: '福建省', name: '福州', coord: [119.31, 26.08] },
  'cn-wuhan': { province: '湖北省', name: '武汉', coord: [114.3, 30.58] },
  'cn-chengdu': { province: '四川省', name: '成都', coord: [104.07, 30.66] },
  'cn-hongkong': { province: '香港特别行政区', name: '香港', coord: [114.17, 22.32] },

  // ---- Tencent (ap-* domestic) ----
  'ap-beijing': { province: '北京市', name: '北京', coord: [116.405, 39.905] },
  'ap-tianjin': { province: '天津市', name: '天津', coord: [117.19, 39.13] },
  'ap-shijiazhuang-ec': { province: '河北省', name: '石家庄', coord: [114.5, 38.05] },
  'ap-shanghai': { province: '上海市', name: '上海', coord: [121.47, 31.23] },
  'ap-shanghai-fsi': { province: '上海市', name: '上海金融', coord: [121.47, 31.23] },
  'ap-nanjing': { province: '江苏省', name: '南京', coord: [118.77, 32.04] },
  'ap-nanjing': { province: '江苏省', name: '南京', coord: [118.77, 32.04] },
  'ap-guangzhou': { province: '广东省', name: '广州', coord: [113.28, 23.13] },
  'ap-guangzhou-open': { province: '广东省', name: '广州Open', coord: [113.28, 23.13] },
  'ap-shenzhen-fsi': { province: '广东省', name: '深圳金融', coord: [114.06, 22.55] },
  'ap-chengdu': { province: '四川省', name: '成都', coord: [104.07, 30.66] },
  'ap-chongqing': { province: '重庆市', name: '重庆', coord: [106.5, 29.53] },
  'ap-hongkong': { province: '香港特别行政区', name: '香港', coord: [114.17, 22.32] },
  'ap-taipei': { province: '台湾省', name: '台北', coord: [121.51, 25.04] },

  // ---- Overseas (no China province) ----
  'ap-singapore': { province: null, name: '新加坡', coord: [103.82, 1.35] },
  'ap-bangkok': { province: null, name: '曼谷', coord: [100.5, 13.76] },
  'ap-jakarta': { province: null, name: '雅加达', coord: [106.85, -6.21] },
  'ap-seoul': { province: null, name: '首尔', coord: [126.98, 37.57] },
  'ap-tokyo': { province: null, name: '东京', coord: [139.69, 35.69] },
  'ap-mumbai': { province: null, name: '孟买', coord: [72.88, 19.08] },
  'ap-southeast-1': { province: null, name: '新加坡', coord: [103.82, 1.35] },
  'ap-southeast-2': { province: null, name: '悉尼', coord: [151.21, -33.87] },
  'ap-southeast-3': { province: null, name: '吉隆坡', coord: [101.69, 3.14] },
  'ap-southeast-5': { province: null, name: '雅加达', coord: [106.85, -6.21] },
  'ap-northeast-1': { province: null, name: '东京', coord: [139.69, 35.69] },
  'ap-south-1': { province: null, name: '孟买', coord: [72.88, 19.08] },
  'na-siliconvalley': { province: null, name: '硅谷', coord: [-121.96, 37.41] },
  'na-ashburn': { province: null, name: '弗吉尼亚', coord: [-77.49, 39.04] },
  'na-toronto': { province: null, name: '多伦多', coord: [-79.38, 43.65] },
  'sa-saopaulo': { province: null, name: '圣保罗', coord: [-46.63, -23.55] },
  'eu-frankfurt': { province: null, name: '法兰克福', coord: [8.68, 50.11] },
  'eu-moscow': { province: null, name: '莫斯科', coord: [37.62, 55.75] },
  'us-east-1': { province: null, name: '弗吉尼亚', coord: [-77.49, 39.04] },
  'us-west-1': { province: null, name: '硅谷', coord: [-121.96, 37.41] },
  'eu-central-1': { province: null, name: '法兰克福', coord: [8.68, 50.11] },
  'eu-west-1': { province: null, name: '伦敦', coord: [-0.13, 51.51] },
}

/** Reverse index: friendly Chinese name (北京) -> geo descriptor.
 *  Lets us resolve when only a label (not a raw code) is available. */
const NAME_INDEX = Object.values(REGION_GEO).reduce((acc, geo) => {
  if (geo.name && !(geo.name in acc)) acc[geo.name] = geo
  return acc
}, {})

/**
 * Resolve a region to its geo descriptor (or a graceful fallback).
 * Accepts a raw region code (`cn-beijing`) or a friendly label (`北京`):
 * the dashboard merges provider codes under a Chinese label, so either may
 * reach the map.
 */
export function resolveRegion(codeOrName) {
  return (
    REGION_GEO[codeOrName] ||
    NAME_INDEX[codeOrName] || { province: null, name: codeOrName || '未知', coord: null }
  )
}
