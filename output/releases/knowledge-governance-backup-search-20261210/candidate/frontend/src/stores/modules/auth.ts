import { defineStore } from 'pinia'
import { ref } from 'vue'

interface User {
  id?: number
  username: string
  role?: string
}

export const useUserStore = defineStore('user', () => {
  const currentUser = ref<User | null>(null)
  const legacyToken = localStorage.getItem('opspilot_token') || localStorage.getItem('token') || ''
  if (legacyToken) {
    sessionStorage.setItem('opspilot_token', legacyToken)
    localStorage.removeItem('opspilot_token')
    localStorage.removeItem('token')
  }
  const token = ref<string>(sessionStorage.getItem('opspilot_token') || '')

  const setUser = (user: User) => {
    currentUser.value = user
  }

  const setToken = (newToken: string) => {
    token.value = newToken
    localStorage.removeItem('opspilot_token')
    localStorage.removeItem('token')
    sessionStorage.setItem('opspilot_token', newToken)
  }

  const logout = () => {
    currentUser.value = null
    token.value = ''
    sessionStorage.removeItem('opspilot_token')
    localStorage.removeItem('opspilot_token')
    localStorage.removeItem('token')
  }

  const isLoggedIn = () => {
    return !!token.value
  }

  return {
    currentUser,
    token,
    setUser,
    setToken,
    logout,
    isLoggedIn
  }
})
