import request from './request'

export const listAccounts = () => request.get('/accounts')
export const createAccount = (payload) => request.post('/accounts', payload)
export const updateAccount = (id, payload) => request.put(`/accounts/${id}`, payload)
export const deleteAccount = (id) => request.delete(`/accounts/${id}`)
export const testConnection = (id) => request.post(`/accounts/${id}/test`)
export const syncAccount = (id) => request.post(`/accounts/${id}/sync`)
