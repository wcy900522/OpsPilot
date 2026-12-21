import request from './request'

export const listApplications = (params) => request.get('/applications', { params })
export const listAllApplications = async (params = {}) => {
  const pageSize = 200
  const items = []
  let page = 1
  let total = 0

  do {
    const data = await listApplications({ ...params, page, page_size: pageSize })
    const pageItems = data.items || []
    items.push(...pageItems)
    total = data.total || items.length
    page += 1
    if (!pageItems.length) break
  } while (items.length < total)

  return { items, total }
}
export const getApplication = (id) => request.get(`/applications/${id}`)
export const createApplication = (payload) => request.post('/applications', payload)
export const updateApplication = (id, payload) => request.put(`/applications/${id}`, payload)
export const deleteApplication = (id) => request.delete(`/applications/${id}`)

export const listEnvironments = (params) => request.get('/applications/environments', { params })
export const listApplicationEnvironments = (appId, params) =>
  request.get(`/applications/${appId}/environments`, { params })
export const createEnvironment = (appId, payload) =>
  request.post(`/applications/${appId}/environments`, payload)
export const updateEnvironment = (appId, envId, payload) =>
  request.put(`/applications/${appId}/environments/${envId}`, payload)
export const deleteEnvironment = (appId, envId) =>
  request.delete(`/applications/${appId}/environments/${envId}`)

export const listResourceCandidates = (params) =>
  request.get('/applications/resource-candidates', { params })
export const listEnvironmentResources = (appId, envId) =>
  request.get(`/applications/${appId}/environments/${envId}/resources`)
export const bindEnvironmentResource = (appId, envId, payload) =>
  request.post(`/applications/${appId}/environments/${envId}/resources`, payload)
export const unbindEnvironmentResource = (appId, envId, bindingId, bindingSource) =>
  request.delete(`/applications/${appId}/environments/${envId}/resources/${bindingId}`, { params: { binding_source: bindingSource } })

export const getApplicationTopology = (appId) => request.get(`/applications/${appId}/topology`)
export const getApplicationCostOverview = (appId, params) => request.get(`/applications/${appId}/cost-overview`, { params })
export const getApplicationResourceReconciliation = (appId) => request.get(`/applications/${appId}/resource-reconciliation`)
export const getApplicationEfficiency = (appId) => request.get(`/applications/${appId}/efficiency`)
export const getApplicationRecommendations = (appId) => request.get(`/applications/${appId}/recommendations`)
export const listApplicationAuditLogs = (params) => request.get('/applications/audit-logs', { params })
export const listApplicationPipelines = (appId, params) =>
  request.get(`/applications/${appId}/pipelines`, { params })
export const attachApplicationPipeline = (appId, pipelineId, payload) =>
  request.post(`/applications/${appId}/pipelines/${pipelineId}/attach`, payload)
export const detachApplicationPipeline = (appId, pipelineId) =>
  request.delete(`/applications/${appId}/pipelines/${pipelineId}/attach`)
export const listApplicationReleases = (appId, params) =>
  request.get(`/applications/${appId}/releases`, { params })
export const createApplicationRelease = (appId, payload) =>
  request.post(`/applications/${appId}/releases`, payload)
export const updateApplicationRelease = (appId, releaseId, payload) =>
  request.patch(`/applications/${appId}/releases/${releaseId}`, payload)
export const requestApplicationReleaseRollback = (appId, releaseId, payload) =>
  request.post(`/applications/${appId}/releases/${releaseId}/rollback`, payload)
export const getApplicationMonitoring = (appId) => request.get(`/applications/${appId}/monitoring`)
export const getApplicationMonitoringMetrics = (appId, params) =>
  request.get(`/applications/${appId}/monitoring/metrics`, { params })
export const listMonitoringIntegrations = (appId) =>
  request.get(`/applications/${appId}/monitoring/integrations`)
export const createMonitoringIntegration = (appId, payload) =>
  request.post(`/applications/${appId}/monitoring/integrations`, payload)
export const updateMonitoringIntegration = (appId, integrationId, payload) =>
  request.put(`/applications/${appId}/monitoring/integrations/${integrationId}`, payload)
export const deleteMonitoringIntegration = (appId, integrationId) =>
  request.delete(`/applications/${appId}/monitoring/integrations/${integrationId}`)
export const testMonitoringIntegration = (appId, integrationId) =>
  request.post(`/applications/${appId}/monitoring/integrations/${integrationId}/test`)
