import request from './request'

export const listClusters = () => request.get('/k8s-clusters/')

export const listAccessGrants = (params = {}) =>
  request.get('/kubernetes/access-grants', { params })

export const listAccessSubjects = () =>
  request.get('/kubernetes/access-subjects')

export const createAccessGrant = (payload) =>
  request.post('/kubernetes/access-grants', payload)

export const deleteAccessGrant = (grantId) =>
  request.delete(`/kubernetes/access-grants/${grantId}`)

export const getClusterOverview = (clusterId) =>
  request.get(`/kubernetes/clusters/${clusterId}/overview`)

export const getFleetOverview = () => request.get('/kubernetes/overview', { timeout: 120000 })

export const runDiscovery = (clusterId) =>
  request.post(`/kubernetes/clusters/${clusterId}/discovery`)

export const listDiscoveryRuns = (clusterId, params = {}) =>
  request.get(`/kubernetes/clusters/${clusterId}/discovery-runs`, { params })

export const listDiscoveryChanges = (clusterId, runId, params = {}) =>
  request.get(`/kubernetes/clusters/${clusterId}/discovery-runs/${runId}/changes`, { params })

export const collectEventHistory = (clusterId) =>
  request.post(`/kubernetes/clusters/${clusterId}/events/collect`)

export const listEventHistory = (clusterId, params = {}) =>
  request.get(`/kubernetes/clusters/${clusterId}/events/history`, { params })

export const listResources = (clusterId, resourceKey, params = {}) =>
  request.get(`/kubernetes/clusters/${clusterId}/resources/${resourceKey}`, { params })

export const createResourceExport = (clusterId, resourceKey, payload = {}) =>
  request.post(`/kubernetes/clusters/${clusterId}/resources/${resourceKey}/exports`, payload)

export const getResourceExport = (taskNo) =>
  request.get(`/kubernetes/exports/${encodeURIComponent(taskNo)}`)

export const listResourceExports = (params = {}) =>
  request.get('/kubernetes/exports', { params })

export const cancelResourceExport = (taskNo) =>
  request.delete(`/kubernetes/exports/${encodeURIComponent(taskNo)}`)

export const retryResourceExport = (taskNo) =>
  request.post(`/kubernetes/exports/${encodeURIComponent(taskNo)}/retry`)

export const downloadResourceExport = (taskNo) =>
  request.get(`/kubernetes/exports/${encodeURIComponent(taskNo)}/download`, {
    responseType: 'blob',
    timeout: 120000,
  })

export const getResource = (clusterId, resourceKey, name, params = {}) =>
  request.get(`/kubernetes/clusters/${clusterId}/resources/${resourceKey}/${encodeURIComponent(name)}`, { params })

export const getRelatedResources = (clusterId, resourceKey, name, params = {}) =>
  request.get(`/kubernetes/clusters/${clusterId}/resources/${resourceKey}/${encodeURIComponent(name)}/related`, { params })

export const revealSecret = (clusterId, namespace, name) =>
  request.post(`/kubernetes/clusters/${clusterId}/secrets/${encodeURIComponent(namespace)}/${encodeURIComponent(name)}/reveal`)

export const listExecSessions = (params = {}) =>
  request.get('/kubernetes/exec-sessions', { params })

export const getExecSession = (sessionId) =>
  request.get(`/kubernetes/exec-sessions/${encodeURIComponent(sessionId)}`)

export const createResource = (clusterId, resourceKey, payload) =>
  request.post(`/kubernetes/clusters/${clusterId}/resources/${resourceKey}`, payload)

export const patchResource = (clusterId, resourceKey, name, payload, params = {}) =>
  request.patch(
    `/kubernetes/clusters/${clusterId}/resources/${resourceKey}/${encodeURIComponent(name)}`,
    payload,
    { params },
  )

export const deleteResource = (clusterId, resourceKey, name, payload, params = {}) =>
  request.delete(
    `/kubernetes/clusters/${clusterId}/resources/${resourceKey}/${encodeURIComponent(name)}`,
    { data: payload, params },
  )

export const scaleWorkload = (clusterId, resourceKey, namespace, name, replicas) =>
  request.post(
    `/kubernetes/clusters/${clusterId}/workloads/${resourceKey}/${encodeURIComponent(namespace)}/${encodeURIComponent(name)}/scale`,
    { replicas },
  )

export const restartWorkload = (clusterId, resourceKey, namespace, name) =>
  request.post(
    `/kubernetes/clusters/${clusterId}/workloads/${resourceKey}/${encodeURIComponent(namespace)}/${encodeURIComponent(name)}/restart`,
  )

export const getPodLogs = (clusterId, namespace, pod, params = {}) =>
  request.get(
    `/kubernetes/clusters/${clusterId}/pods/${encodeURIComponent(namespace)}/${encodeURIComponent(pod)}/logs`,
    { params },
  )

export const downloadPodLogs = (clusterId, namespace, pod, params = {}) =>
  request.get(
    `/kubernetes/clusters/${clusterId}/pods/${encodeURIComponent(namespace)}/${encodeURIComponent(pod)}/logs/download`,
    { params, responseType: 'blob', timeout: 120000 },
  )

export const listHelmReleases = (clusterId, params = {}) =>
  request.get(`/kubernetes/clusters/${clusterId}/helm/releases`, { params })

export const getHelmHistory = (clusterId, namespace, name) =>
  request.get(`/kubernetes/clusters/${clusterId}/helm/releases/${encodeURIComponent(namespace)}/${encodeURIComponent(name)}/history`)

export const getHelmValues = (clusterId, namespace, name) =>
  request.get(`/kubernetes/clusters/${clusterId}/helm/releases/${encodeURIComponent(namespace)}/${encodeURIComponent(name)}/values`)

export const listHelmOperations = (clusterId, params = {}) =>
  request.get(`/kubernetes/clusters/${clusterId}/helm/operations`, { params })

export const installHelmRelease = (clusterId, payload) =>
  request.post(`/kubernetes/clusters/${clusterId}/helm/releases`, payload, { timeout: (payload.timeout_seconds + 30) * 1000 })

export const upgradeHelmRelease = (clusterId, namespace, name, payload) =>
  request.put(
    `/kubernetes/clusters/${clusterId}/helm/releases/${encodeURIComponent(namespace)}/${encodeURIComponent(name)}`,
    payload,
    { timeout: (payload.timeout_seconds + 30) * 1000 },
  )

export const rollbackHelmRelease = (clusterId, namespace, name, payload) =>
  request.post(
    `/kubernetes/clusters/${clusterId}/helm/releases/${encodeURIComponent(namespace)}/${encodeURIComponent(name)}/rollback`,
    payload,
    { timeout: (payload.timeout_seconds + 30) * 1000 },
  )

export const uninstallHelmRelease = (clusterId, namespace, name, payload) =>
  request.delete(
    `/kubernetes/clusters/${clusterId}/helm/releases/${encodeURIComponent(namespace)}/${encodeURIComponent(name)}`,
    { data: payload, timeout: (payload.timeout_seconds + 30) * 1000 },
  )

export const listArgoCDServers = () => request.get('/kubernetes/argocd/servers')
export const createArgoCDServer = (payload) => request.post('/kubernetes/argocd/servers', payload)
export const updateArgoCDServer = (serverId, payload) => request.put(`/kubernetes/argocd/servers/${serverId}`, payload)
export const deleteArgoCDServer = (serverId) => request.delete(`/kubernetes/argocd/servers/${serverId}`)
export const testArgoCDServer = (serverId) => request.post(`/kubernetes/argocd/servers/${serverId}/test`)
export const listArgoCDApplications = (serverId, params = {}) => request.get(`/kubernetes/argocd/servers/${serverId}/applications`, { params })
export const getArgoCDApplication = (serverId, application) => request.get(`/kubernetes/argocd/servers/${serverId}/applications/${encodeURIComponent(application)}`)
export const listArgoCDProjects = (serverId) => request.get(`/kubernetes/argocd/servers/${serverId}/projects`)
export const listArgoCDRepositories = (serverId) => request.get(`/kubernetes/argocd/servers/${serverId}/repositories`)
export const refreshArgoCDApplication = (serverId, application, payload) => request.post(`/kubernetes/argocd/servers/${serverId}/applications/${encodeURIComponent(application)}/refresh`, payload)
export const syncArgoCDApplication = (serverId, application, payload) => request.post(`/kubernetes/argocd/servers/${serverId}/applications/${encodeURIComponent(application)}/sync`, payload)
export const rollbackArgoCDApplication = (serverId, application, payload) => request.post(`/kubernetes/argocd/servers/${serverId}/applications/${encodeURIComponent(application)}/rollback`, payload)
export const listArgoCDOperations = (serverId, params = {}) => request.get(`/kubernetes/argocd/servers/${serverId}/operations`, { params })
