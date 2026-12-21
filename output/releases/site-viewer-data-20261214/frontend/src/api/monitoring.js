import request from './request'

const params = (query = {}) => ({ params: query })

export const getOverview = () => request.get('/monitoring/overview')

export const listObjects = (type, query) => request.get(`/monitoring/objects/${type}`, params(query))

export const listDatasources = (query) => request.get('/monitoring/datasources', params(query))
export const createDatasource = (data) => request.post('/monitoring/datasources', data)
export const updateDatasource = (id, data) => request.put(`/monitoring/datasources/${id}`, data)
export const deleteDatasource = (id) => request.delete(`/monitoring/datasources/${id}`)
export const testDatasource = (id) => request.post(`/monitoring/datasources/${id}/test`)
export const syncTargets = (id) => request.post(`/monitoring/datasources/${id}/sync-targets`)
export const syncMetrics = (id) => request.post(`/monitoring/datasources/${id}/sync-metrics`)
export const syncAlerts = (id) => request.post(`/monitoring/datasources/${id}/sync-alerts`)

export const listTargets = (query) => request.get('/monitoring/targets', params(query))
export const listMetrics = (query) => request.get('/monitoring/metrics', params(query))

export const queryPrometheus = (data) => request.post('/monitoring/prometheus/query', data)
export const queryPrometheusRange = (data) => request.post('/monitoring/prometheus/query-range', data)
export const validatePromql = (data) => request.post('/monitoring/prometheus/validate', data)

export const listDashboards = (query) => request.get('/monitoring/dashboards', params(query))
export const createDashboard = (data) => request.post('/monitoring/dashboards', data)
export const updateDashboard = (id, data) => request.put(`/monitoring/dashboards/${id}`, data)
export const deleteDashboard = (id) => request.delete(`/monitoring/dashboards/${id}`)
export const listWidgets = (dashboardId, query) => request.get(`/monitoring/dashboards/${dashboardId}/widgets`, params(query))
export const createWidget = (dashboardId, data) => request.post(`/monitoring/dashboards/${dashboardId}/widgets`, data)
export const updateWidget = (id, data) => request.put(`/monitoring/widgets/${id}`, data)
export const deleteWidget = (id) => request.delete(`/monitoring/widgets/${id}`)

export const listAlerts = (query) => request.get('/monitoring/alerts', params(query))
export const ackAlerts = (alertIds, comment) => request.post('/monitoring/alerts/ack', { alert_ids: alertIds, comment })
export const recoverAlerts = (alertIds, comment) => request.post('/monitoring/alerts/recover', { alert_ids: alertIds, comment })
export const closeAlerts = (alertIds, comment) => request.post('/monitoring/alerts/close', { alert_ids: alertIds, comment })

export const listAlertRules = (query) => request.get('/monitoring/alert-rules', params(query))
export const createAlertRule = (data) => request.post('/monitoring/alert-rules', data)
export const updateAlertRule = (id, data) => request.put(`/monitoring/alert-rules/${id}`, data)
export const deleteAlertRule = (id) => request.delete(`/monitoring/alert-rules/${id}`)
export const testAlertRule = (id) => request.post(`/monitoring/alert-rules/${id}/test`)

export const listNotifications = (query) => request.get('/monitoring/notifications', params(query))
export const createNotification = (data) => request.post('/monitoring/notifications', data)
export const updateNotification = (id, data) => request.put(`/monitoring/notifications/${id}`, data)
export const deleteNotification = (id) => request.delete(`/monitoring/notifications/${id}`)
export const testNotification = (id, data) => request.post(`/monitoring/notifications/${id}/test`, data)

export const listSla = (query) => request.get('/monitoring/sla', params(query))
export const computeSla = (data) => request.post('/monitoring/sla/compute', data)
