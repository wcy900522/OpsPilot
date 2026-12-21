import request from './request'

export const login = (payload) => request.post('/auth/login', payload)
export const fetchMe = () => request.get('/auth/me')
export const logout = () => request.post('/auth/logout')

// `skipAuthRefresh` keeps the request interceptor from trying to refresh the
// token before the refresh call itself — that would recurse.
export const refresh = () => request.post('/auth/refresh', null, { skipAuthRefresh: true })

export const changePassword = (payload) => request.post('/auth/change-password', payload)
