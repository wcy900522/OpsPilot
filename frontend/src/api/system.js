import request from './request'

// --- 用户管理 -------------------------------------------------------------- #
// 角色变更与密码重置各有独立的管理员专用接口，不再混在 updateUser 里：
// 持有 user:update 不等于可以给人升权或接管账号。
export const listUsers = (params) => request.get('/users/', { params })
export const createUser = (payload) => request.post('/users/', payload)
export const getUser = (id) => request.get(`/users/${id}`)
export const updateUser = (id, payload) => request.put(`/users/${id}`, payload)
export const setUserStatus = (id, status) => request.put(`/users/${id}/status`, { status })
export const deleteUser = (id) => request.delete(`/users/${id}`)
export const getUserRoles = (id) => request.get(`/users/${id}/roles`)
export const setUserRole = (id, role) => request.put(`/users/${id}/role`, { role })
export const resetUserPassword = (id) =>
  request.post(`/users/${id}/reset-password`, {})

// --- 角色管理 -------------------------------------------------------------- #
export const listRoles = () => request.get('/roles/')
export const createRole = (payload) => request.post('/roles/', payload)
export const getRole = (id) => request.get(`/roles/${id}`)
export const updateRole = (id, payload) => request.put(`/roles/${id}`, payload)
export const deleteRole = (id) => request.delete(`/roles/${id}`)
export const getRolePermissions = (id) => request.get(`/roles/${id}/permissions`)
export const setRolePermissions = (id, permissionIds) =>
  request.put(`/roles/${id}/permissions`, { permission_ids: permissionIds })

// --- 权限管理 -------------------------------------------------------------- #
export const listPermissions = () => request.get('/permissions/')
export const createPermission = (payload) => request.post('/permissions/', payload)

// --- 数据字典 -------------------------------------------------------------- #
export const listDictionaries = (params) => request.get('/dictionaries/', { params })
export const createDictionary = (payload) => request.post('/dictionaries/', payload)
export const updateDictionary = (id, payload) => request.put(`/dictionaries/${id}`, payload)
export const deleteDictionary = (id) => request.delete(`/dictionaries/${id}`)

// --- 操作审计日志 ---------------------------------------------------------- #
export const listAuditLogs = (params) => request.get('/audit-logs/', { params })
