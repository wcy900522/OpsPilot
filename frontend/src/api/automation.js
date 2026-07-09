import request from './request'

const params = (query = {}) => ({ params: query })

export const getOverview = () => request.get('/automation/overview')
export const listScripts = (query) => request.get('/automation/scripts', params(query))
export const createScript = (data) => request.post('/automation/scripts', data)
export const updateScript = (id, data) => request.put(`/automation/scripts/${id}`, data)
export const deleteScript = (id) => request.delete(`/automation/scripts/${id}`)
export const listJobs = (query) => request.get('/automation/jobs', params(query))
export const createJob = (data) => request.post('/automation/jobs', data)
export const updateJob = (id, data) => request.put(`/automation/jobs/${id}`, data)
export const deleteJob = (id) => request.delete(`/automation/jobs/${id}`)
export const execute = (data) => request.post('/automation/execute', data)
export const listExecutions = (query) => request.get('/automation/executions', params(query))
export const listExecutionLogs = (id, query) => request.get(`/automation/executions/${id}/logs`, params(query))
export const approveExecution = (id, data) => request.post(`/automation/executions/${id}/approve`, data)
export const listTemplates = (query) => request.get('/automation/templates', params(query))
export const createTemplate = (data) => request.post('/automation/templates', data)
