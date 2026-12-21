const two = n => String(n).padStart(2, '0')
export function localDate(now = new Date()) {
  return `${now.getFullYear()}-${two(now.getMonth()+1)}-${two(now.getDate())}`
}
export const bases = {amount:['标准账单金额','amount'], payable:['应付金额','payable_amount'], paid:['实付金额','paid_amount'], original:['原价金额','original_amount']}
export function readCostContext(query) {
  const cycle = typeof query.billing_cycle === 'string' && /^\d{4}-(0[1-9]|1[0-2])$/.test(query.billing_cycle) ? query.billing_cycle : null
  const anchor = typeof query.anchor_date === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(query.anchor_date) && localDate(new Date(query.anchor_date+'T12:00:00')) === query.anchor_date ? query.anchor_date : null
  const clouds = Array.isArray(query.cloud_type) ? query.cloud_type : [query.cloud_type]
  return {cycle:cycle || (anchor || localDate()).slice(0,7), anchor:anchor || (cycle ? `${cycle}-01` : localDate()),
    clouds:[...new Set(clouds.filter(c => typeof c === 'string' && /^[a-z][a-z0-9_-]{0,31}$/.test(c)))],
    currency:['CNY','USD'].includes(query.currency) ? query.currency : '',
    basis:Object.hasOwn(bases,query.amount_basis) ? query.amount_basis : 'amount',
    granularity:['day','month','quarter','year'].includes(query.granularity) ? query.granularity : 'day'}
}
