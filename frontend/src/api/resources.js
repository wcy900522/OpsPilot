import request from './request'

export const fetchFilters = () => request.get('/resources/filters')
// CMDB and Cloud Resource Center share one canonical inventory endpoint.
export const listResources = (params) => request.get('/cloud-resource-center/resources', { params })
export const getResource = (id) => request.get(`/cloud-resource-center/resources/${id}`)
export const getResourceApplications = (id, params) => request.get(`/resources/${id}/applications`, { params })
export const refreshResource = (id) => request.post(`/resources/${id}/refresh`)

export const fetchTypeCatalog = (params) => request.get('/resources/type-catalog', { params })
