import request from './request'

export const fetchFilters = () => request.get('/resources/filters')
export const listResources = (params) => request.get('/resources', { params })
export const getResource = (id) => request.get(`/resources/${id}`)
export const refreshResource = (id) => request.post(`/resources/${id}/refresh`)
