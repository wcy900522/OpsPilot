/**
 * Authentication state.
 *
 * The JWT and a minimal user profile are kept in sessionStorage so a page
 * reload keeps the session without leaving long-lived tokens on disk.
 *
 * Access tokens are short-lived (at most 1h) — the lifetime is the blast radius
 * of a stolen token. `ensureFreshToken` renews one that is close to expiring, so
 * a working session is never interrupted by that shorter window.
 */
import { defineStore } from 'pinia'
import { ref } from 'vue'
import * as authApi from '@/api/auth'

const TOKEN_KEY = 'opspilot_token'
const USER_KEY = 'opspilot_user'

// Renew once the token has less than this left. Comfortably longer than any
// single request, so a request never travels with an about-to-expire token.
const REFRESH_MARGIN_MS = 10 * 60 * 1000

/** Expiry of a JWT in ms, or 0 when it cannot be read. */
function readTokenExpiry(token) {
  if (!token) return 0
  try {
    const [, payload] = token.split('.')
    if (!payload) return 0
    const normalized = payload.replace(/-/g, '+').replace(/_/g, '/')
    const claims = JSON.parse(atob(normalized))
    return claims.exp ? claims.exp * 1000 : 0
  } catch {
    // A token we cannot parse is treated as "no known expiry": never
    // pre-emptively refreshed, still rejected by the server when invalid.
    return 0
  }
}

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
  let refreshPromise = null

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
    setUser({ must_change_password: data.must_change_password === true })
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

  /**
   * Renew the token when it is about to expire.
   *
   * Single-flight: concurrent callers await the same request instead of firing
   * one refresh per in-flight API call. Never throws — a failed refresh leaves
   * the current token in place and lets the normal 401 path handle it.
   */
  function ensureFreshToken() {
    if (!token.value || user.value?.must_change_password) return Promise.resolve()

    const expiresAt = readTokenExpiry(token.value)
    if (!expiresAt) return Promise.resolve()
    const remaining = expiresAt - Date.now()
    // Already expired: refreshing would fail anyway, let the 401 path run.
    if (remaining <= 0 || remaining > REFRESH_MARGIN_MS) return Promise.resolve()

    if (!refreshPromise) {
      refreshPromise = authApi
        .refresh()
        .then((data) => {
          if (data?.access_token) setToken(data.access_token)
        })
        .catch(() => {})
        .finally(() => {
          refreshPromise = null
        })
    }
    return refreshPromise
  }

  return {
    token,
    user,
    setToken,
    setUser,
    clear,
    login,
    fetchProfile,
    logout,
    ensureFreshToken,
  }
})
