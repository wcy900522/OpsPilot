import request from './request'

export const getOperationsSummary = () => request.get('/dashboard/operations-summary')
export const getActivityFeed = (limit = 30) => request.get('/dashboard/activity-feed', { params: { limit } })
export const getServiceHealth = () => request.get('/dashboard/service-health')
export const getGovernanceSummary = () => request.get('/dashboard/governance-summary')
export const getSignalTrends = (hours = 24, bucketMinutes = 60) =>
  request.get('/dashboard/signal-trends', { params: { hours, bucket_minutes: bucketMinutes } })

export const getSummary = () => request.get('/dashboard/summary')
export const getCloudDistribution = () => request.get('/dashboard/cloud')
export const getTypeStats = () => request.get('/dashboard/types')
export const getRegionStats = () => request.get('/dashboard/regions')
export const getRegionOperations = (staleHours = 24) =>
  request.get('/dashboard/regions/operations', { params: { stale_hours: staleHours } })
export const getGovernance = (staleHours = 24) =>
  request.get('/dashboard/governance', { params: { stale_hours: staleHours } })
export const getTrends = (days = 30) => request.get('/dashboard/trends', { params: { days } })
export const getCost = () => request.get('/dashboard/cost')
export const getProducts = (months = 6) =>
  request.get('/dashboard/products', { params: { months } })

export const getTaskActivity = () => request.get('/dashboard/task-activity')
