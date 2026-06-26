/**
 * Authentication state.
 *
 * The JWT and a minimal user profile are persisted to localStorage so a page
 * reload keeps the session. `request.js` reads `token` for the Authorization
 * header and calls `clear()` on a 401.
 */
import { defineStore } from 'pinia'
import { ref } from 'vue'
import * as authApi from '@/api/auth'

const TOKEN_KEY = 'opspilot_token'
const USER_KEY = 'opspilot_user'

export const useAuthStore = defineStore('auth', () => {
  const token = ref(localStorage.getItem(TOKEN_KEY) || '')
  const user = ref(JSON.parse(localStorage.getItem(USER_KEY) || 'null'))

  function setToken(value) {
    token.value = value || ''
    if (value) localStorage.setItem(TOKEN_KEY, value)
    else localStorage.removeItem(TOKEN_KEY)
  }

  function setUser(value) {
    user.value = value || null
    if (value) localStorage.setItem(USER_KEY, JSON.stringify(value))
    else localStorage.removeItem(USER_KEY)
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
