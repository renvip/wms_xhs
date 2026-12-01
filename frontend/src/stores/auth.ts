import { defineStore } from 'pinia'
import {
  authLogin,
  authRegister,
  authMe,
  authUpdateMe,
  redeemGiftCode,
  getToken,
  setToken,
  clearToken,
  type AuthUser
} from '../api'

/**
 * 用户认证与账户状态
 *
 * - token 持久化在 localStorage，刷新页面后自动恢复登录态
 * - user 信息由路由守卫在首次导航时拉取
 */
export const useAuthStore = defineStore('auth', {
  state: () => ({
    token: getToken() || '',
    user: null as AuthUser | null
  }),

  getters: {
    isLoggedIn: (state) => !!state.token,
    isAdmin: (state) => !!state.user?.is_admin,
    // 订阅是否有效
    isSubscribed: (state) => {
      if (!state.user?.subscription_end) return false
      return new Date(state.user.subscription_end).getTime() > Date.now()
    }
  },

  actions: {
    async login(username: string, password: string) {
      const data = await authLogin(username, password)
      this.token = data.access_token
      this.user = data.user
      setToken(data.access_token)
    },

    async register(username: string, password: string) {
      await authRegister(username, password)
    },

    // 拉取当前用户信息（余额、订阅状态、自定义 Key）
    async fetchProfile() {
      if (!this.token) return
      this.user = await authMe()
    },

    // 保存用户自定义 API Key（留空表示清除，改用平台服务）
    async updateKeys(custom_api_key_text?: string, custom_api_key_image?: string) {
      await authUpdateMe({
        ...(custom_api_key_text !== undefined && { custom_api_key_text }),
        ...(custom_api_key_image !== undefined && { custom_api_key_image })
      })
      await this.fetchProfile()
    },

    // 保存用户级自定义模型服务商（模型工厂）：完整配置；null = 清除恢复平台服务
    async saveUserProvider(purpose: 'text' | 'image', config: Record<string, unknown> | null) {
      await authUpdateMe(
        purpose === 'text'
          ? { custom_text_provider: config }
          : { custom_image_provider: config }
      )
      await this.fetchProfile()
    },

    // 兑换礼品卡（充值余额或延长订阅）
    async redeem(code: string) {
      const result = await redeemGiftCode(code)
      await this.fetchProfile()
      return result
    },

    logout() {
      this.token = ''
      this.user = null
      clearToken()
    }
  }
})
