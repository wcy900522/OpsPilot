/**
 * Authentication state.
 *
 * The JWT and a minimal user profile are kept in sessionStorage so a page
 * reload keeps the session without leaving long-lived tokens on disk.
 */
import { defineStore } from 'pinia'
import { ref } from 'vue'
import * as authApi from '@/api/auth'

const TOKEN_KEY = 'opspilot_token'
const USER_KEY = 'opspilot_user'

export const useAuthStore = defineStore('auth', () => {
  const legacyToken = localStorage.getItem(TOKEN_KEY) || localStorage.getItem('token') || ''
  if (legacyToken) {
    sessionStorage.setItem(TOKEN_KEY, legacyToken)
    localStorage.removeItem(TOKEN_KEY)
    localStorage.removeItem('token')
  }

  const token = ref(sessionStorage.getItem(TOKEN_KEY) || '')
  const user = ref(readStoredUser())
  localStorage.removeItem(USER_KEY)

  /**
   * 读取并解析持久化的用户信息。storage 内容损坏时按未登录处理，
   * 避免裸 JSON.parse 抛错导致整站白屏。
   */
  function readStoredUser() {
    const raw = sessionStorage.getItem(USER_KEY) || localStorage.getItem(USER_KEY)
    if (!raw) return null
    try {
      return JSON.parse(raw)
    } catch {
      sessionStorage.removeItem(USER_KEY)
      localStorage.removeItem(USER_KEY)
      return null
    }
  }

  function setToken(value) {
    token.value = value || ''
    localStorage.removeItem(TOKEN_KEY)
    localStorage.removeItem('token')
    if (value) sessionStorage.setItem(TOKEN_KEY, value)
    else sessionStorage.removeItem(TOKEN_KEY)
  }

  function setUser(value) {
    user.value = value || null
    localStorage.removeItem(USER_KEY)
    if (value) sessionStorage.setItem(USER_KEY, JSON.stringify(value))
    else sessionStorage.removeItem(USER_KEY)
  }

  function clear() {
    setToken('')
    setUser(null)
  }

  async function login(credentials) {
    const data = await authApi.login(credentials)
    setToken(data.access_token)
    // Fetch profile right after to populate the header.
    await fetchProfile()
    return data
  }

  async function fetchProfile() {
    const me = await authApi.fetchMe()
    setUser(me)
    return me
  }

  async function logout() {
    try {
      await authApi.logout()
    } catch {
      // Even if the server call fails we still drop the local session.
    } finally {
      clear()
    }
  }

  return { token, user, setToken, setUser, clear, login, fetchProfile, logout }
})
