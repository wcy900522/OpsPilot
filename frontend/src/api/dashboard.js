import request from './request'

export const getSummary = () => request.get('/dashboard/summary')
export const getCloudDistribution = () => request.get('/dashboard/cloud')
export const getTypeStats = () => request.get('/dashboard/types')
export const getRegionStats = () => request.get('/dashboard/regions')
export const getGovernance = (staleHours = 24) =>
  request.get('/dashboard/governance', { params: { stale_hours: staleHours } })
export const getTrends = (days = 30) => request.get('/dashboard/trends', { params: { days } })
export const getCost = () => request.get('/dashboard/cost')
export const getProducts = (months = 6) =>
  request.get('/dashboard/products', { params: { months } })
