<template>
  <div id="app">
    <!-- 侧边栏 Sidebar（登录页隐藏） -->
    <aside v-if="showSidebar" class="layout-sidebar">
      <div class="logo-area">
        <img src="/logo.svg" alt="万木生" class="logo-icon" />
        <span class="logo-text">万木生</span>
      </div>

      <nav class="nav-menu">
        <RouterLink to="/" class="nav-item" active-class="active">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7"></rect><rect x="14" y="3" width="7" height="7"></rect><rect x="14" y="14" width="7" height="7"></rect><rect x="3" y="14" width="7" height="7"></rect></svg>
          创作中心
        </RouterLink>
        <RouterLink to="/history" class="nav-item" active-class="active">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="16" y1="13" x2="8" y2="13"></line><line x1="16" y1="17" x2="8" y2="17"></line><polyline points="10 9 9 9 8 9"></polyline></svg>
          历史记录
        </RouterLink>
        <RouterLink to="/settings" class="nav-item" active-class="active">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"></circle><path d="M12 1v6m0 6v6m-6-6h6m6 0h-6"></path><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"></path></svg>
          系统设置
        </RouterLink>
        <RouterLink v-if="auth.isAdmin" to="/admin" class="nav-item" active-class="active">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"></path></svg>
          管理后台
        </RouterLink>
      </nav>

      <!-- 用户信息区 -->
      <div v-if="auth.user" class="user-area">
        <div class="user-info">
          <div class="user-avatar">{{ auth.user.username.charAt(0).toUpperCase() }}</div>
          <div class="user-detail">
            <div class="user-name">{{ auth.user.username }}</div>
            <div class="user-quota">
              <template v-if="auth.isSubscribed">订阅至 {{ formatDate(auth.user.subscription_end) }}</template>
              <template v-else>余额 ¥{{ (auth.user.balance / 100).toFixed(2) }}</template>
            </div>
          </div>
        </div>
        <button
          class="logout-btn"
          title="退出登录"
          @click="handleLogout"
        >
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"></path><polyline points="16 17 21 12 16 7"></polyline><line x1="21" y1="12" x2="9" y2="12"></line></svg>
        </button>
      </div>
    </aside>

    <!-- 主内容区 -->
    <main class="layout-main">
      <!-- 刷新恢复横幅：上次生成被页面刷新中断 -->
      <div v-if="store.resumedNotice" class="resume-banner" :class="store.resumedNotice">
        <template v-if="store.resumedNotice === 'unfinished'">
          <span>检测到上次生成被刷新中断，已完成 {{ store.progress.current }}/{{ store.progress.total }} 张，剩余页面可重试</span>
          <RouterLink to="/result" class="resume-action">查看结果并重试</RouterLink>
        </template>
        <template v-else>
          <span>上次生成任务已全部完成（{{ store.progress.total }} 张）</span>
          <RouterLink to="/result" class="resume-action">查看结果</RouterLink>
        </template>
        <button class="resume-dismiss" title="关闭" @click="store.resumedNotice = null">✕</button>
      </div>

      <RouterView v-slot="{ Component, route }">
        <component :is="Component" />

        <!-- 全局页脚版权信息（首页除外） -->
        <footer v-if="route.path !== '/'" class="global-footer">
          <div class="footer-content">
            <div class="footer-text">
              © 2025 万木生
            </div>
            <div class="footer-license">
              Licensed under <a href="https://creativecommons.org/licenses/by-nc-sa/4.0/" target="_blank" rel="noopener noreferrer">CC BY-NC-SA 4.0</a>
            </div>
          </div>
        </footer>
      </RouterView>
    </main>
  </div>
</template>

<script setup lang="ts">
import { RouterView, RouterLink, useRoute, useRouter } from 'vue-router'
import { computed, onMounted } from 'vue'
import { setupAutoSave, useGeneratorStore } from './stores/generator'
import { useAuthStore } from './stores/auth'

// 启用自动保存到 localStorage
onMounted(async () => {
  setupAutoSave()
  // 页面刷新后，若上次生成中断则与后端任务状态对账并提示恢复
  await store.reconcileAfterRefresh()
})

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const store = useGeneratorStore()

// 登录页不显示侧边栏
const showSidebar = computed(() => route.path !== '/login')

function formatDate(dateStr: string | null): string {
  if (!dateStr) return ''
  const d = new Date(dateStr)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

async function handleLogout() {
  auth.logout()
  router.replace('/login')
}
</script>

<style scoped>
/* 用户信息区 */
.user-area {
  margin-top: auto;
  padding: 16px 0 0;
  border-top: 1px solid var(--border-color);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.user-info {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.user-avatar {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  background: var(--primary);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 16px;
  font-weight: 600;
  flex-shrink: 0;
}

.user-detail {
  min-width: 0;
}

.user-name {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-main);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.user-quota {
  font-size: 12px;
  color: var(--text-sub);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.logout-btn {
  border: none;
  background: transparent;
  color: var(--text-secondary);
  cursor: pointer;
  padding: 6px;
  border-radius: var(--radius-sm);
  display: flex;
  align-items: center;
}

.logout-btn:hover {
  color: var(--primary);
  background: var(--primary-fade);
}

/* 刷新恢复横幅（提升层级：避免被首页展示区等绝对定位元素遮挡） */
.resume-banner {
  position: relative;
  z-index: 10;
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 16px 24px 0;
  padding: 10px 16px;
  border-radius: var(--radius-sm);
  font-size: 14px;
  background: #fff7e6;
  border: 1px solid #ffd591;
  color: #874d00;
}

.resume-banner.done {
  background: #f6ffed;
  border-color: #b7eb8f;
  color: #237804;
}

.resume-action {
  color: var(--primary);
  font-weight: 600;
  text-decoration: none;
  white-space: nowrap;
}

.resume-action:hover {
  text-decoration: underline;
}

.resume-dismiss {
  margin-left: auto;
  border: none;
  background: transparent;
  color: inherit;
  cursor: pointer;
  font-size: 13px;
  padding: 2px 6px;
  border-radius: var(--radius-sm);
}

.resume-dismiss:hover {
  background: rgba(0, 0, 0, 0.06);
}
</style>
