<template>
  <div class="container">
    <div class="page-header">
      <h1 class="page-title">系统设置</h1>
      <p class="page-subtitle">管理账户余额、API Key 与平台服务配置</p>
    </div>

    <div class="settings-container">
      <!-- 套餐价格（公开展示） -->
      <div class="card">
        <div class="section-header">
          <div>
            <h2 class="section-title">套餐与价格</h2>
            <p class="section-desc">在发卡平台购买礼品卡后，于「我的账户」输入兑换码即可到账</p>
          </div>
        </div>
        <div v-if="plans.length === 0" class="empty-tip">暂无可售套餐</div>
        <div v-else class="plans-grid">
          <div v-for="plan in plans" :key="plan.id" class="plan-item">
            <div class="plan-name">{{ plan.name }}</div>
            <div class="plan-price">¥{{ (plan.price / 100).toFixed(2) }}</div>
            <div class="plan-value">
              {{ plan.type === 'SUBSCRIPTION' ? `订阅 ${plan.value} 天` : `到账 ¥${(plan.value / 100).toFixed(2)}` }}
            </div>
          </div>
        </div>
      </div>

      <!-- 我的账户 -->
      <div class="card">
        <div class="section-header">
          <div>
            <h2 class="section-title">我的账户</h2>
            <p class="section-desc">余额充值（礼品卡兑换）与个人 API Key 配置</p>
          </div>
        </div>

        <div v-if="!auth.user" class="account-loading">
          <div class="spinner spinner-sm"></div>
        </div>

        <div v-else class="account-body">
          <!-- 账户状态 -->
          <div class="account-stats">
            <div class="stat-item">
              <span class="stat-label">用户名</span>
              <span class="stat-value">{{ auth.user.username }}</span>
            </div>
            <div class="stat-item">
              <span class="stat-label">余额</span>
              <span class="stat-value" :class="{ 'text-primary': !auth.isSubscribed }">
                ¥{{ (auth.user.balance / 100).toFixed(2) }}
              </span>
            </div>
            <div class="stat-item">
              <span class="stat-label">订阅状态</span>
              <span class="stat-value">
                <template v-if="auth.isSubscribed">
                  有效期至 {{ formatDate(auth.user.subscription_end) }}
                </template>
                <template v-else>未订阅</template>
              </span>
            </div>
            <div class="stat-item" v-if="auth.isSubscribed && auth.user.daily_quota">
              <span class="stat-label">今日生图额度</span>
              <span class="stat-value">
                已用 {{ auth.user.daily_quota.used }} / {{ auth.user.daily_quota.limit }} 张（北京时间 0 点重置）
              </span>
            </div>
          </div>

          <!-- 计费说明 -->
          <p class="billing-tip">
            使用平台服务按量计费：每生成一张图片扣除 ¥{{ (IMAGE_UNIT_PRICE / 100).toFixed(2) }}。
            填写自己的 API Key 后将使用你自己的额度，不再扣费。
          </p>

          <!-- 礼品卡兑换 -->
          <div class="redeem-row">
            <input
              v-model="redeemCode"
              class="input redeem-input"
              type="text"
              placeholder="输入礼品卡兑换码（充值余额或订阅时长）"
              @keyup.enter="handleRedeem"
            />
            <button class="btn btn-primary" :disabled="redeeming || !redeemCode.trim()" @click="handleRedeem">
              {{ redeeming ? '兑换中...' : '兑换' }}
            </button>
          </div>
          <div v-if="redeemMsg" class="success-msg">{{ redeemMsg }}</div>
          <div v-if="redeemError" class="error-msg">{{ redeemError }}</div>

          <!-- 自定义 API Key -->
          <div class="keys-section">
            <h3 class="keys-title">自定义 API Key（可选）</h3>
            <div class="key-field">
              <label class="key-label">文本生成（大纲）</label>
              <input
                v-model="keyText"
                class="input"
                :type="showKeys ? 'text' : 'password'"
                placeholder="留空则使用平台服务（计费）"
                autocomplete="off"
              />
            </div>
            <div class="key-field">
              <label class="key-label">图片生成</label>
              <input
                v-model="keyImage"
                class="input"
                :type="showKeys ? 'text' : 'password'"
                placeholder="留空则使用平台服务（计费）"
                autocomplete="off"
              />
            </div>
            <div class="keys-actions">
              <label class="show-keys-toggle">
                <input v-model="showKeys" type="checkbox" />
                显示明文
              </label>
              <button class="btn btn-primary" :disabled="savingKeys" @click="handleSaveKeys">
                {{ savingKeys ? '保存中...' : '保存 Key' }}
              </button>
            </div>
            <div v-if="keysMsg" class="success-msg">{{ keysMsg }}</div>
            <div v-if="keysError" class="error-msg">{{ keysError }}</div>
          </div>
        </div>
      </div>

      <!-- 文本生成配置（平台级，仅管理员） -->
      <div v-if="auth.isAdmin" class="card">
        <div class="section-header">
          <div>
            <h2 class="section-title">文本生成配置</h2>
            <p class="section-desc">用于生成小红书图文大纲（平台共享配置）</p>
          </div>
          <button class="btn btn-small" @click="openAddTextModal">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <line x1="12" y1="5" x2="12" y2="19"></line>
              <line x1="5" y1="12" x2="19" y2="12"></line>
            </svg>
            添加
          </button>
        </div>

        <!-- 服务商列表表格 -->
        <ProviderTable
          :providers="textConfig.providers"
          :activeProvider="textConfig.active_provider"
          @activate="activateTextProvider"
          @edit="openEditTextModal"
          @delete="deleteTextProvider"
          @test="testTextProviderInList"
        />
      </div>

      <!-- 图片生成配置（平台级，仅管理员） -->
      <div v-if="auth.isAdmin" class="card">
        <div class="section-header">
          <div>
            <h2 class="section-title">图片生成配置</h2>
            <p class="section-desc">用于生成小红书配图（平台共享配置）</p>
          </div>
          <button class="btn btn-small" @click="openAddImageModal">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <line x1="12" y1="5" x2="12" y2="19"></line>
              <line x1="5" y1="12" x2="19" y2="12"></line>
            </svg>
            添加
          </button>
        </div>

        <!-- 服务商列表表格 -->
        <ProviderTable
          :providers="imageConfig.providers"
          :activeProvider="imageConfig.active_provider"
          @activate="activateImageProvider"
          @edit="openEditImageModal"
          @delete="deleteImageProvider"
          @test="testImageProviderInList"
        />
      </div>
    </div>

    <!-- 文本服务商弹窗 -->
    <ProviderModal
      :visible="showTextModal"
      :isEditing="!!editingTextProvider"
      :formData="textForm"
      :testing="testingText"
      :typeOptions="textTypeOptions"
      providerCategory="text"
      @close="closeTextModal"
      @save="saveTextProvider"
      @test="testTextConnection"
      @update:formData="updateTextForm"
    />

    <!-- 图片服务商弹窗 -->
    <ImageProviderModal
      :visible="showImageModal"
      :isEditing="!!editingImageProvider"
      :formData="imageForm"
      :testing="testingImage"
      :typeOptions="imageTypeOptions"
      @close="closeImageModal"
      @save="saveImageProvider"
      @test="testImageConnection"
      @update:formData="updateImageForm"
    />
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import ProviderTable from '../components/settings/ProviderTable.vue'
import ProviderModal from '../components/settings/ProviderModal.vue'
import ImageProviderModal from '../components/settings/ImageProviderModal.vue'
import { useProviderForm, textTypeOptions, imageTypeOptions } from '../composables/useProviderForm'
import { useAuthStore } from '../stores/auth'
import { getPlans, type Plan } from '../api'

/**
 * 系统设置页面
 *
 * 功能：
 * - 账户管理：余额 / 订阅状态 / 礼品卡兑换 / 自定义 API Key
 * - 平台服务商配置：管理文本与图片生成服务商
 * - 测试 API 连接
 */

// 平台按量计费单价（与后端 image_routes.py 保持一致）
// 平台按量计费单价（分/张，即 ¥0.40），需与 backend/services/billing.py 保持一致
const IMAGE_UNIT_PRICE = 40

const auth = useAuthStore()

// ==================== 账户 ====================

const redeemCode = ref('')
const redeeming = ref(false)
const redeemMsg = ref('')
const redeemError = ref('')

const keyText = ref('')
const keyImage = ref('')
const showKeys = ref(false)
const savingKeys = ref(false)
const keysMsg = ref('')
const keysError = ref('')

function formatDate(dateStr: string | null): string {
  if (!dateStr) return ''
  const d = new Date(dateStr)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

async function handleRedeem() {
  if (!redeemCode.value.trim()) return
  redeeming.value = true
  redeemMsg.value = ''
  redeemError.value = ''
  try {
    const result = await auth.redeem(redeemCode.value.trim())
    redeemMsg.value = result.msg || '兑换成功'
    redeemCode.value = ''
  } catch (e: any) {
    redeemError.value = e.response?.data?.msg || e.message || '兑换失败'
  } finally {
    redeeming.value = false
  }
}

async function handleSaveKeys() {
  savingKeys.value = true
  keysMsg.value = ''
  keysError.value = ''
  try {
    await auth.updateKeys(keyText.value.trim() || '', keyImage.value.trim() || '')
    keysMsg.value = 'API Key 已保存'
  } catch (e: any) {
    keysError.value = e.response?.data?.msg || e.message || '保存失败'
  } finally {
    savingKeys.value = false
  }
}

// ==================== 平台服务商配置 ====================

// 套餐价格展示（公开接口）
const plans = ref<Plan[]>([])

async function loadPlans() {
  try {
    plans.value = await getPlans()
  } catch (e) {
    console.error('加载套餐失败:', e)
  }
}

// 使用 composable 管理表单状态和逻辑
const {
  // 状态
  loading,
  testingText,
  testingImage,

  // 配置数据
  textConfig,
  imageConfig,

  // 文本服务商弹窗
  showTextModal,
  editingTextProvider,
  textForm,

  // 图片服务商弹窗
  showImageModal,
  editingImageProvider,
  imageForm,

  // 方法
  loadConfig,

  // 文本服务商方法
  activateTextProvider,
  openAddTextModal,
  openEditTextModal,
  closeTextModal,
  saveTextProvider,
  deleteTextProvider,
  testTextConnection,
  testTextProviderInList,
  updateTextForm,

  // 图片服务商方法
  activateImageProvider,
  openAddImageModal,
  openEditImageModal,
  closeImageModal,
  saveImageProvider,
  deleteImageProvider,
  testImageConnection,
  testImageProviderInList,
  updateImageForm
} = useProviderForm()

onMounted(() => {
  // 平台服务商配置仅管理员需要（后端也已限制写权限）
  if (auth.isAdmin) {
    loadConfig()
  } else {
    loading.value = false
  }
  loadPlans()
  auth.fetchProfile().then(() => {
    if (auth.user) {
      keyText.value = auth.user.custom_api_key_text || ''
      keyImage.value = auth.user.custom_api_key_image || ''
    }
  })
})
</script>

<style scoped>
.settings-container {
  max-width: 900px;
  margin: 0 auto;
}

.section-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  margin-bottom: 20px;
}

.section-title {
  font-size: 18px;
  font-weight: 600;
  margin-bottom: 4px;
  color: #1a1a1a;
}

.section-desc {
  font-size: 14px;
  color: #666;
  margin: 0;
}

/* 按钮样式 */
.btn-small {
  padding: 6px 12px;
  font-size: 13px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

/* 加载状态 */
.loading-container {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 80px 20px;
  color: #666;
}

/* ==================== 我的账户 ==================== */

.account-loading {
  display: flex;
  justify-content: center;
  padding: 24px 0;
}

.account-stats {
  display: flex;
  gap: 40px;
  padding: 16px 20px;
  background: var(--bg-body);
  border-radius: var(--radius-md);
  margin-bottom: 16px;
}

.stat-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.stat-label {
  font-size: 13px;
  color: var(--text-secondary);
}

.stat-value {
  font-size: 16px;
  font-weight: 600;
  color: var(--text-main);
}

.text-primary {
  color: var(--primary);
}

.billing-tip {
  font-size: 13px;
  color: var(--text-sub);
  background: var(--primary-light);
  padding: 10px 14px;
  border-radius: var(--radius-sm);
  margin: 0 0 16px;
}

.redeem-row {
  display: flex;
  gap: 10px;
  margin-bottom: 12px;
}

.redeem-input {
  flex: 1;
}

.success-msg {
  padding: 10px 14px;
  border-radius: var(--radius-sm);
  background: #f0fff4;
  border: 1px solid #9ae6b4;
  color: #276749;
  font-size: 14px;
  margin-bottom: 12px;
}

.error-msg {
  margin-bottom: 12px;
}

.keys-section {
  border-top: 1px dashed var(--border-color);
  padding-top: 16px;
  margin-top: 8px;
}

.keys-title {
  font-size: 15px;
  font-weight: 600;
  color: var(--text-main);
  margin: 0 0 12px;
}

.key-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 12px;
}

.key-label {
  font-size: 13px;
  color: var(--text-sub);
}

.keys-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 4px;
}

.show-keys-toggle {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: var(--text-sub);
  cursor: pointer;
}

/* ==================== 套餐展示 ==================== */

.plans-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
  gap: 12px;
}

.plan-item {
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
  padding: 16px;
  text-align: center;
  transition: all 0.2s;
}

.plan-item:hover {
  border-color: var(--primary);
  box-shadow: var(--shadow-sm);
}

.plan-name {
  font-size: 14px;
  color: var(--text-sub);
  margin-bottom: 6px;
}

.plan-price {
  font-size: 22px;
  font-weight: 700;
  color: var(--primary);
}

.plan-value {
  font-size: 12px;
  color: var(--text-secondary);
  margin-top: 4px;
}

.empty-tip {
  text-align: center;
  color: var(--text-secondary);
  padding: 16px 0;
}
</style>
