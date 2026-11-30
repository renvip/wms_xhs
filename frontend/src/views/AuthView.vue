<template>
  <div class="auth-page">
    <div class="auth-card card">
      <div class="auth-logo">
        <img src="/logo.svg" alt="万木生" class="auth-logo-icon" />
        <span class="auth-logo-text">万木生</span>
      </div>
      <p class="auth-slogan">一句话，生成小红书图文</p>

      <!-- 登录 / 注册切换 -->
      <div class="auth-tabs">
        <button
          class="auth-tab"
          :class="{ active: mode === 'login' }"
          @click="switchMode('login')"
        >
          登录
        </button>
        <button
          class="auth-tab"
          :class="{ active: mode === 'register' }"
          @click="switchMode('register')"
        >
          注册
        </button>
      </div>

      <form class="auth-form" @submit.prevent="handleSubmit">
        <input
          v-model="username"
          class="input"
          type="text"
          placeholder="用户名"
          autocomplete="username"
          required
        />
        <input
          v-model="password"
          class="input"
          type="password"
          placeholder="密码"
          :autocomplete="mode === 'login' ? 'current-password' : 'new-password'"
          required
        />

        <div v-if="error" class="error-msg">{{ error }}</div>
        <div v-if="successMsg" class="success-msg">{{ successMsg }}</div>

        <button class="btn btn-primary auth-submit" type="submit" :disabled="submitting">
          {{ submitting ? '请稍候...' : mode === 'login' ? '登 录' : '注 册' }}
        </button>
      </form>

      <p class="auth-tip">
        {{ mode === 'login' ? '还没有账号？' : '已有账号？' }}
        <a href="#" @click.prevent="switchMode(mode === 'login' ? 'register' : 'login')">
          {{ mode === 'login' ? '立即注册' : '去登录' }}
        </a>
      </p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useAuthStore } from '../stores/auth'

/**
 * 登录 / 注册页
 * 登录成功后跳转来源页（redirect 参数）或首页
 */

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()

const mode = ref<'login' | 'register'>((route.query.mode as string) === 'register' ? 'register' : 'login')
const username = ref('')
const password = ref('')
const error = ref('')
const successMsg = ref('')
const submitting = ref(false)

function switchMode(newMode: 'login' | 'register') {
  mode.value = newMode
  error.value = ''
  successMsg.value = ''
}

async function handleSubmit() {
  if (!username.value.trim() || !password.value) {
    error.value = '请输入用户名和密码'
    return
  }

  submitting.value = true
  error.value = ''
  successMsg.value = ''

  try {
    if (mode.value === 'register') {
      await auth.register(username.value.trim(), password.value)
      successMsg.value = '注册成功，正在为您登录...'
      // 注册成功后直接登录
      await auth.login(username.value.trim(), password.value)
    } else {
      await auth.login(username.value.trim(), password.value)
    }

    const redirect = (route.query.redirect as string) || '/'
    router.replace(redirect)
  } catch (e: any) {
    error.value = e.response?.data?.msg || e.message || '操作失败，请重试'
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.auth-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
  background: linear-gradient(135deg, var(--primary-light) 0%, var(--bg-body) 60%);
}

.auth-card {
  width: 100%;
  max-width: 400px;
  padding: 40px 36px;
}

.auth-logo {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  margin-bottom: 8px;
}

.auth-logo-icon {
  width: 44px;
  height: 44px;
  border-radius: 10px;
}

.auth-logo-text {
  font-size: 28px;
  font-weight: 700;
  color: var(--text-main);
}

.auth-slogan {
  text-align: center;
  font-size: 14px;
  color: var(--text-sub);
  margin: 0 0 28px;
}

.auth-tabs {
  display: flex;
  gap: 4px;
  background: var(--bg-body);
  border-radius: var(--radius-md);
  padding: 4px;
  margin-bottom: 24px;
}

.auth-tab {
  flex: 1;
  padding: 10px;
  border: none;
  border-radius: var(--radius-sm);
  background: transparent;
  font-size: 15px;
  color: var(--text-sub);
  cursor: pointer;
  transition: all 0.2s;
}

.auth-tab.active {
  background: #fff;
  color: var(--primary);
  font-weight: 600;
  box-shadow: var(--shadow-sm);
}

.auth-form {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.auth-submit {
  width: 100%;
  padding: 12px;
  font-size: 16px;
  margin-top: 6px;
}

.success-msg {
  padding: 10px 14px;
  border-radius: var(--radius-sm);
  background: #f0fff4;
  border: 1px solid #9ae6b4;
  color: #276749;
  font-size: 14px;
}

.auth-tip {
  text-align: center;
  font-size: 14px;
  color: var(--text-sub);
  margin: 20px 0 0;
}

.auth-tip a {
  color: var(--primary);
  text-decoration: none;
  font-weight: 500;
}

.auth-tip a:hover {
  text-decoration: underline;
}
</style>
