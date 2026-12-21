import request from './request'

const params = (query = {}) => ({ params: query })

export const getOverview = () => request.get('/log-center/overview')
export const listProviders = (query) => request.get('/log-center/providers', params(query))
export const createProvider = (data) => request.post('/log-center/providers', data)
export const updateProvider = (id, data) => request.put(`/log-center/providers/${id}`, data)
export const deleteProvider = (id) => request.delete(`/log-center/providers/${id}`)
export const testProvider = (id) => request.post(`/log-center/providers/${id}/test`)
export const listSources = (query) => request.get('/log-center/sources', params(query))
export const createSource = (data) => request.post('/log-center/sources', data)
export const updateSource = (id, data) => request.put(`/log-center/sources/${id}`, data)
export const deleteSource = (id) => request.delete(`/log-center/sources/${id}`)
export const searchLogs = (data) => request.post('/log-center/search', data)
export const tailLogs = (data) => request.post('/log-center/tail', data)
export const listAuditLogs = (query) => request.get('/log-center/audit', params(query))
export const listArchives = (query) => request.get('/log-center/archives', params(query))
export const createArchive = (data) => request.post('/log-center/archives', data)
export const listSavedQueries = (query) => request.get('/log-center/saved-queries', params(query))
export const createSavedQuery = (data) => request.post('/log-center/saved-queries', data)
export const listUnifiedAuditViews = (query) => request.get('/cloud-resource-center/audit-views', params(query))
export const listAuditViews = listUnifiedAuditViews
