import request from './request'

const params = (query = {}) => ({ params: query })

export const getOverview = (query) => request.get('/cloud-resource-center/overview', params(query))
const productCatalog = '/cloud-resource-center/product-catalog'
const productPath = (provider, code) => `${productCatalog}/${encodeURIComponent(provider)}/${encodeURIComponent(code)}`
export const listCatalogProducts = query => request.get(productCatalog, params(query))
export const listCatalogVersions = () => request.get(`${productCatalog}/versions`)
export const getCatalogProduct = (provider, code) => request.get(productPath(provider, code))
export const getCatalogDiscovery = (provider, code, accountId) =>
  request.get(`${productPath(provider, code)}/discovery`, params({ account_id: accountId }))

export const listResources = (query) => request.get('/cloud-resource-center/resources', params(query))
export const getResource = (id) => request.get(`/cloud-resource-center/resources/${id}`)
export const listDomainDnsRecords = (id, query) => request.get(`/cloud-resource-center/resources/${id}/dns-records`, params(query))
export const addDomainDnsRecord = (id, data) => request.post(`/cloud-resource-center/resources/${id}/dns-records`, data)
export const lifecycle = (id, data) => request.post(`/cloud-resource-center/resources/${id}/lifecycle`, data)
export const batchLifecycle = (data) => request.post('/cloud-resource-center/batch/lifecycle', data)

export const listTasks = (query) => request.get('/cloud-resource-center/tasks', params(query))
export const retryTask = (id) => request.post(`/cloud-resource-center/tasks/${id}/retry`)

export const listOperations = (query) => request.get('/cloud-resource-center/operations', params(query))

export const listProviders = () => request.get('/cloud-resource-center/providers')
export const checkProviders = (data = {}) => request.post('/cloud-resource-center/providers/check', data)
export const listRegions = (query = {}) => request.get('/cloud-resource-center/regions', params(query))
export const refreshRegions = () => request.post('/cloud-resource-center/regions/refresh')

export const listCosts = (query) => request.get('/cloud-resource-center/costs', params(query))
export const syncCosts = () => request.post('/cloud-resource-center/costs/sync')

export const listTags = () => request.get('/cloud-resource-center/tags')
export const listHistory = (query) => request.get('/cloud-resource-center/history', params(query))
export const listDrift = (query) => request.get('/cloud-resource-center/drift', params(query))
export const reconcileResource = (id) => request.post(`/cloud-resource-center/resources/${id}/reconcile`)
export const getTopology = () => request.get('/cloud-resource-center/topology')
export const getCostSummary = (query = {}) => request.get('/cloud-resource-center/cost-summary', params(query))
export const listEvents = (query) => request.get('/cloud-resource-center/events', params(query))
export const listAuditViews = (query) => request.get('/cloud-resource-center/audit-views', params(query))
