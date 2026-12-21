import request from './request'

const base = '/monitoring/certificates'
export const listCertificates = (params) => request.get(base, { params })
export const getCertificate = (id) => request.get(`${base}/${id}`)
export const createCertificate = (data) => request.post(base, data)
export const updateCertificate = (id, data) => request.put(`${base}/${id}`, data)
export const deleteCertificate = (id) => request.delete(`${base}/${id}`)
export const checkCertificate = (id) => request.post(`${base}/${id}/check`)
