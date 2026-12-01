<template>
  <div class="container">
    <div class="page-header">
      <h1 class="page-title">管理后台</h1>
      <p class="page-subtitle">套餐价格、礼品卡与用户管理（仅管理员可见）</p>
    </div>

    <div class="admin-container">
      <div class="tabs-container">
        <button
          v-for="tab in tabs"
          :key="tab.key"
          class="tab-item"
          :class="{ active: activeTab === tab.key }"
          @click="activeTab = tab.key"
        >
          {{ tab.label }}
        </button>
      </div>

      <!-- ==================== 套餐管理 ==================== -->
      <div v-if="activeTab === 'plans'" class="card">
        <div class="section-header">
          <div>
            <h2 class="section-title">套餐管理</h2>
            <p class="section-desc">调整价格后立即生效，礼品卡按套餐类型/面值生成</p>
          </div>
          <button class="btn btn-small btn-primary" @click="openPlanForm()">+ 新增套餐</button>
        </div>

        <table class="admin-table">
          <thead>
            <tr>
              <th>名称</th><th>类型</th><th>售价</th><th>面值</th><th>状态</th><th>排序</th><th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="plan in plans" :key="plan.id">
              <td>{{ plan.name }}</td>
              <td>{{ plan.type === 'SUBSCRIPTION' ? '订阅' : '充值' }}</td>
              <td>¥{{ yuan(plan.price) }}</td>
              <td>{{ plan.type === 'SUBSCRIPTION' ? plan.value + ' 天' : '¥' + yuan(plan.value) }}</td>
              <td>
                <span :class="plan.active ? 'badge-active' : 'badge-off'">
                  {{ plan.active ? '上架' : '下架' }}
                </span>
              </td>
              <td>{{ plan.sort_order }}</td>
              <td class="table-actions">
                <button class="btn btn-small" @click="openPlanForm(plan)">编辑</button>
                <button
                  class="btn btn-small"
                  @click="togglePlan(plan)"
                >{{ plan.active ? '下架' : '上架' }}</button>
                <button class="btn btn-small btn-danger" @click="removePlan(plan)">删除</button>
              </td>
            </tr>
          </tbody>
        </table>
        <p v-if="plans.length === 0" class="empty-tip">暂无套餐</p>
      </div>

      <!-- ==================== 批量发卡 ==================== -->
      <div v-if="activeTab === 'generate'" class="card">
        <div class="section-header">
          <div>
            <h2 class="section-title">批量发卡</h2>
            <p class="section-desc">生成礼品卡并导出 CSV，上传到发卡平台售卖；用户购买后输入兑换码到账</p>
          </div>
        </div>

        <div class="form-row">
          <div class="form-field">
            <label class="form-label">套餐</label>
            <select v-model.number="genPlanId" class="input">
              <option :value="null">手动指定类型/面值</option>
              <option v-for="p in plans" :key="p.id" :value="p.id">
                {{ p.name }}（{{ p.type === 'SUBSCRIPTION' ? p.value + '天' : '¥' + yuan(p.value) }}）
              </option>
            </select>
          </div>
          <div class="form-field" v-if="genPlanId === null">
            <label class="form-label">类型</label>
            <select v-model="genType" class="input">
              <option value="BALANCE">余额充值</option>
              <option value="SUBSCRIPTION">订阅时长</option>
            </select>
          </div>
          <div class="form-field" v-if="genPlanId === null">
            <label class="form-label">{{ genType === 'SUBSCRIPTION' ? '天数' : '充值金额' }}</label>
            <input v-model.number="genValue" class="input" type="number" min="1" />
          </div>
          <div class="form-field">
            <label class="form-label">数量（1-500）</label>
            <input v-model.number="genCount" class="input" type="number" min="1" max="500" />
          </div>
          <div class="form-field form-submit">
            <button class="btn btn-primary" :disabled="generating" @click="handleGenerate">
              {{ generating ? '生成中...' : '生成礼品卡' }}
            </button>
          </div>
        </div>

        <div v-if="genError" class="error-msg">{{ genError }}</div>

        <div v-if="lastResult" class="result-box">
          <div class="result-meta">
            <span>批次号：<b>{{ lastResult.batch_no }}</b></span>
            <span>类型：{{ lastResult.type === 'SUBSCRIPTION' ? '订阅' : '余额' }}</span>
            <span>面值：{{ lastResult.type === 'SUBSCRIPTION' ? lastResult.value + ' 天' : '¥' + yuan(lastResult.value) }}</span>
            <span>数量：{{ lastResult.count }}</span>
          </div>
          <textarea class="input codes-textarea" readonly :value="lastResult.codes.join('\n')"></textarea>
          <div class="result-actions">
            <button class="btn btn-primary" @click="downloadCsv(lastResult.batch_no)">下载 CSV（发卡平台用）</button>
            <button class="btn" @click="copyCodes">复制卡密</button>
          </div>
          <div v-if="copyTip" class="copy-tip">{{ copyTip }}</div>
        </div>
      </div>

      <!-- ==================== 礼品卡列表 ==================== -->
      <div v-if="activeTab === 'cards'" class="card">
        <div class="section-header">
          <div>
            <h2 class="section-title">礼品卡列表</h2>
            <p class="section-desc">按状态/批次筛选</p>
          </div>
          <div class="filter-row">
            <select v-model="cardStatusFilter" class="input filter-input" @change="loadCards(1)">
              <option value="">全部状态</option>
              <option value="UNUSED">未使用</option>
              <option value="USED">已使用</option>
            </select>
            <input
              v-model="cardBatchFilter"
              class="input filter-input"
              placeholder="批次号"
              @keyup.enter="loadCards(1)"
            />
            <button class="btn btn-small" @click="loadCards(1)">筛选</button>
            <button class="btn btn-small btn-primary" @click="downloadCsv(cardBatchFilter || undefined)">
              导出 CSV
            </button>
          </div>
        </div>

        <table class="admin-table">
          <thead>
            <tr><th>卡密</th><th>类型</th><th>面值</th><th>状态</th><th>批次</th><th>使用者</th></tr>
          </thead>
          <tbody>
            <tr v-for="card in cards" :key="card.id">
              <td class="mono">{{ card.code }}</td>
              <td>{{ card.type === 'SUBSCRIPTION' ? '订阅' : '余额' }}</td>
              <td>{{ card.type === 'SUBSCRIPTION' ? card.value + ' 天' : '¥' + yuan(card.value) }}</td>
              <td>
                <span :class="card.status === 'UNUSED' ? 'badge-active' : 'badge-off'">
                  {{ card.status === 'UNUSED' ? '未使用' : '已使用' }}
                </span>
              </td>
              <td class="mono">{{ card.batch_no || '-' }}</td>
              <td>{{ card.used_by_id || '-' }}</td>
            </tr>
          </tbody>
        </table>
        <p v-if="cards.length === 0" class="empty-tip">暂无礼品卡</p>
        <div v-if="cardsTotal > cardsPageSize" class="pager">
          <button class="btn btn-small" :disabled="cardsPage <= 1" @click="loadCards(cardsPage - 1)">上一页</button>
          <span>{{ cardsPage }} / {{ totalPages }}</span>
          <button class="btn btn-small" :disabled="cardsPage >= totalPages" @click="loadCards(cardsPage + 1)">下一页</button>
        </div>
      </div>

      <!-- ==================== 用户列表 ==================== -->
      <div v-if="activeTab === 'users'" class="card">
        <div class="section-header">
          <div>
            <h2 class="section-title">用户列表</h2>
            <p class="section-desc">共 {{ usersTotal }} 位用户</p>
          </div>
        </div>

        <table class="admin-table">
          <thead>
            <tr><th>ID</th><th>用户名</th><th>余额</th><th>订阅状态</th><th>角色</th><th>注册时间</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="user in users" :key="user.id">
              <td>{{ user.id }}</td>
              <td>{{ user.username }}</td>
              <td>¥{{ yuan(user.balance) }}</td>
              <td>
                <span :class="user.subscription_active ? 'badge-active' : 'badge-off'">
                  {{ user.subscription_active ? '有效' : '无' }}
                </span>
              </td>
              <td>
                <span :class="user.is_admin ? 'badge-admin' : ''">{{ user.is_admin ? '管理员' : '普通用户' }}</span>
              </td>
              <td>{{ formatDateTime(user.created_at) }}</td>
              <td class="table-actions">
                <button class="btn btn-small" @click="handleResetPassword(user)">重置密码</button>
              </td>
            </tr>
          </tbody>
        </table>
        <p v-if="users.length === 0" class="empty-tip">暂无用户</p>
        <div v-if="usersTotal > usersPageSize" class="pager">
          <button class="btn btn-small" :disabled="usersPage <= 1" @click="loadUsers(usersPage - 1)">上一页</button>
          <span>{{ usersPage }} / {{ userTotalPages }}</span>
          <button class="btn btn-small" :disabled="usersPage >= userTotalPages" @click="loadUsers(usersPage + 1)">下一页</button>
        </div>
      </div>

      <!-- ==================== 模型服务商（平台共享配置） ==================== -->
      <div v-if="activeTab === 'providers'" class="card">
        <div class="section-header">
          <div>
            <h2 class="section-title">文本生成配置</h2>
            <p class="section-desc">用于生成小红书图文大纲（平台共享配置，未配置自定义服务商的用户按量计费）</p>
          </div>
          <button class="btn btn-small" @click="openAddTextModal">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <line x1="12" y1="5" x2="12" y2="19"></line>
              <line x1="5" y1="12" x2="19" y2="12"></line>
            </svg>
            添加
          </button>
        </div>

        <ProviderTable
          :providers="textConfig.providers"
          :activeProvider="textConfig.active_provider"
          @activate="activateTextProvider"
          @edit="openEditTextModal"
          @delete="deleteTextProvider"
          @test="testTextProviderInList"
        />
      </div>

      <div v-if="activeTab === 'providers'" class="card">
        <div class="section-header">
          <div>
            <h2 class="section-title">图片生成配置</h2>
            <p class="section-desc">用于生成小红书配图（平台共享配置，按 0.4 元/张计费）</p>
          </div>
          <button class="btn btn-small" @click="openAddImageModal">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <line x1="12" y1="5" x2="12" y2="19"></line>
              <line x1="5" y1="12" x2="19" y2="12"></line>
            </svg>
            添加
          </button>
        </div>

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

    <!-- 套餐编辑弹窗 -->
    <div v-if="showPlanForm" class="modal-mask" @click.self="showPlanForm = false">
      <div class="modal-card card">
        <h3 class="modal-title">{{ editingPlan ? '编辑套餐' : '新增套餐' }}</h3>
        <div class="form-field">
          <label class="form-label">名称</label>
          <input v-model="planForm.name" class="input" placeholder="如：月度订阅" />
        </div>
        <div class="form-field">
          <label class="form-label">类型</label>
          <select v-model="planForm.type" class="input" :disabled="!!editingPlan">
            <option value="SUBSCRIPTION">订阅（按天数）</option>
            <option value="BALANCE">充值（按金额）</option>
          </select>
        </div>
        <div class="form-field">
          <label class="form-label">售价（元）</label>
          <input v-model.number="planForm.price" class="input" type="number" min="0.1" step="0.1" />
        </div>
        <div class="form-field">
          <label class="form-label">{{ planForm.type === 'SUBSCRIPTION' ? '时长（天）' : '到账金额（元）' }}</label>
          <input v-model.number="planForm.value" class="input" type="number" min="1" />
        </div>
        <div class="form-field">
          <label class="form-label">排序（越小越靠前）</label>
          <input v-model.number="planForm.sort_order" class="input" type="number" />
        </div>
        <div v-if="planFormError" class="error-msg">{{ planFormError }}</div>
        <div class="modal-actions">
          <button class="btn" @click="showPlanForm = false">取消</button>
          <button class="btn btn-primary" :disabled="savingPlan" @click="savePlan">
            {{ savingPlan ? '保存中...' : '保存' }}
          </button>
        </div>
      </div>
    </div>

    <!-- 文本服务商弹窗（模型服务商 tab） -->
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

    <!-- 图片服务商弹窗（模型服务商 tab） -->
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
import { onMounted, ref, computed } from 'vue'
import {
  getAdminPlans,
  createPlan,
  updatePlan,
  deletePlan,
  generateCards,
  getAdminCards,
  exportCardsCsv,
  getAdminUsers,
  resetUserPassword,
  type Plan,
  type AdminCard,
  type AdminUser,
  type CardGenerateResult
} from '../api'
import ProviderTable from '../components/settings/ProviderTable.vue'
import ProviderModal from '../components/settings/ProviderModal.vue'
import ImageProviderModal from '../components/settings/ImageProviderModal.vue'
import { useProviderForm, textTypeOptions, imageTypeOptions } from '../composables/useProviderForm'

/**
 * 管理后台：套餐管理 / 批量发卡（对接发卡平台）/ 礼品卡列表 / 用户列表
 *
 * 金额约定：后端与数据库一律存「分」（integer），本页表单以「元」输入，
 * 提交前 ×100（toFen），展示时 ÷100（yuan）。
 */

/** 分 → 元字符串（展示用，如 880 -> '8.80'） */
const yuan = (fen: number) => (fen / 100).toFixed(2)

/** 元 → 分（提交用；SUBSCRIPTION 的天数不转换，由调用方判断） */
const toFen = (y: number) => Math.round(y * 100)

const tabs = [
  { key: 'plans', label: '套餐管理' },
  { key: 'generate', label: '批量发卡' },
  { key: 'cards', label: '礼品卡' },
  { key: 'users', label: '用户' },
  { key: 'providers', label: '模型服务商' }
] as const

const activeTab = ref<'plans' | 'generate' | 'cards' | 'users' | 'providers'>('plans')

// ==================== 套餐 ====================
const plans = ref<Plan[]>([])
const showPlanForm = ref(false)
const editingPlan = ref<Plan | null>(null)
const savingPlan = ref(false)
const planFormError = ref('')
const planForm = ref({ name: '', type: 'SUBSCRIPTION' as 'SUBSCRIPTION' | 'BALANCE', price: 9.9, value: 30, sort_order: 0 })

async function loadPlans() {
  plans.value = await getAdminPlans()
}

function openPlanForm(plan?: Plan) {
  editingPlan.value = plan || null
  planFormError.value = ''
  // 回显：后端存分，表单按元编辑（SUBSCRIPTION 的 value 是天数，不转换）
  planForm.value = plan
    ? {
        name: plan.name,
        type: plan.type,
        price: plan.price / 100,
        value: plan.type === 'SUBSCRIPTION' ? plan.value : plan.value / 100,
        sort_order: plan.sort_order || 0
      }
    : { name: '', type: 'SUBSCRIPTION', price: 9.9, value: 30, sort_order: (plans.value.length + 1) * 10 }
  showPlanForm.value = true
}

async function savePlan() {
  savingPlan.value = true
  planFormError.value = ''
  try {
    const data = {
      name: planForm.value.name,
      type: planForm.value.type,
      // 提交换算为分：price 恒为分；value 仅 BALANCE 为分（SUBSCRIPTION 是天数）
      price: toFen(planForm.value.price),
      value: planForm.value.type === 'SUBSCRIPTION' ? planForm.value.value : toFen(planForm.value.value),
      sort_order: planForm.value.sort_order
    }
    if (editingPlan.value) {
      await updatePlan(editingPlan.value.id, data)
    } else {
      await createPlan(data)
    }
    showPlanForm.value = false
    await loadPlans()
  } catch (e: any) {
    planFormError.value = e.response?.data?.error || e.message || '保存失败'
  } finally {
    savingPlan.value = false
  }
}

async function togglePlan(plan: Plan) {
  await updatePlan(plan.id, { active: !plan.active })
  await loadPlans()
}

async function removePlan(plan: Plan) {
  if (!confirm(`确定删除套餐「${plan.name}」？`)) return
  await deletePlan(plan.id)
  await loadPlans()
}

// ==================== 批量发卡 ====================
const genPlanId = ref<number | null>(null)
const genType = ref<'SUBSCRIPTION' | 'BALANCE'>('BALANCE')
const genValue = ref(10)
const genCount = ref(10)
const generating = ref(false)
const genError = ref('')
const lastResult = ref<CardGenerateResult | null>(null)
const copyTip = ref('')

async function handleGenerate() {
  generating.value = true
  genError.value = ''
  lastResult.value = null
  try {
    lastResult.value = await generateCards({
      count: genCount.value,
      ...(genPlanId.value
        ? { plan_id: genPlanId.value }
        // 手动指定面值：BALANCE 输入元 → 提交分；SUBSCRIPTION 输入天数，不转换
        : { type: genType.value, value: genType.value === 'SUBSCRIPTION' ? genValue.value : toFen(genValue.value) })
    })
  } catch (e: any) {
    genError.value = e.response?.data?.error || e.message || '生成失败'
  } finally {
    generating.value = false
  }
}

async function downloadCsv(batchNo?: string) {
  await exportCardsCsv(batchNo)
}

async function copyCodes() {
  if (!lastResult.value) return
  await navigator.clipboard.writeText(lastResult.value.codes.join('\n'))
  copyTip.value = '已复制到剪贴板'
  setTimeout(() => (copyTip.value = ''), 2000)
}

// ==================== 礼品卡列表 ====================
const cards = ref<AdminCard[]>([])
const cardsTotal = ref(0)
const cardsPage = ref(1)
const cardsPageSize = 20
const cardStatusFilter = ref('')
const cardBatchFilter = ref('')

const totalPages = computed(() => Math.max(1, Math.ceil(cardsTotal.value / cardsPageSize)))

async function loadCards(page = 1) {
  const result = await getAdminCards({
    page,
    page_size: cardsPageSize,
    status: cardStatusFilter.value || undefined,
    batch_no: cardBatchFilter.value.trim() || undefined
  })
  cards.value = result.cards
  cardsTotal.value = result.total
  cardsPage.value = result.page
}

// ==================== 用户列表 ====================
const users = ref<AdminUser[]>([])
const usersTotal = ref(0)
const usersPage = ref(1)
const usersPageSize = 20

const userTotalPages = computed(() => Math.max(1, Math.ceil(usersTotal.value / usersPageSize)))

async function loadUsers(page = 1) {
  const result = await getAdminUsers({ page, page_size: usersPageSize })
  users.value = result.users
  usersTotal.value = result.total
  usersPage.value = result.page
}

/** 管理员重置用户密码（prompt 输入新密码，二次确认） */
async function handleResetPassword(user: AdminUser) {
  const newPassword = window.prompt(`为用户 [${user.username}] 设置新密码（至少 6 位）：`)
  if (!newPassword) return
  if (newPassword.length < 6) {
    alert('新密码至少 6 位')
    return
  }
  if (!window.confirm(`确认将用户 [${user.username}] 的密码重置为上述新密码？`)) return
  try {
    await resetUserPassword(user.id, newPassword)
    alert(`用户 [${user.username}] 密码已重置`)
  } catch (e: any) {
    alert('重置失败：' + (e.response?.data?.error || e.message || '未知错误'))
  }
}

function formatDateTime(dateStr: string | null): string {
  if (!dateStr) return '-'
  const d = new Date(dateStr)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

onMounted(() => {
  loadPlans()
  loadCards()
  loadUsers()
})

// ==================== 模型服务商（平台共享配置） ====================
// 使用 composable 管理表单状态和逻辑（配置读写接口后端均已限管理员）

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
</script>

<style scoped>
.admin-container {
  max-width: 1000px;
  margin: 0 auto;
}

.section-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  margin-bottom: 20px;
  flex-wrap: wrap;
  gap: 12px;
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

.admin-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 14px;
}

.admin-table th,
.admin-table td {
  padding: 10px 12px;
  text-align: left;
  border-bottom: 1px solid var(--border-color);
}

.admin-table th {
  color: var(--text-secondary);
  font-weight: 500;
  font-size: 13px;
}

.table-actions {
  display: flex;
  gap: 6px;
}

.btn-danger {
  color: var(--primary);
}

.btn-danger:hover:not(:disabled) {
  background: var(--primary-fade);
}

.mono {
  font-family: 'SF Mono', Menlo, Consolas, monospace;
  font-size: 13px;
}

.badge-active {
  color: #276749;
  background: #f0fff4;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 12px;
}

.badge-off {
  color: var(--text-secondary);
  background: var(--bg-body);
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 12px;
}

.badge-admin {
  color: var(--primary);
  font-weight: 600;
}

.empty-tip {
  text-align: center;
  color: var(--text-secondary);
  padding: 24px 0;
}

.pager {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 16px;
  padding-top: 16px;
  font-size: 14px;
  color: var(--text-sub);
}

/* 表单 */
.form-row {
  display: flex;
  gap: 12px;
  align-items: flex-end;
  flex-wrap: wrap;
}

.form-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 150px;
  flex: 1;
}

.form-submit {
  flex: 0;
  min-width: auto;
}

.form-label {
  font-size: 13px;
  color: var(--text-sub);
}

.filter-row {
  display: flex;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
}

.filter-input {
  width: 160px;
}

/* 生成结果 */
.result-box {
  margin-top: 16px;
  padding: 16px;
  background: var(--bg-body);
  border-radius: var(--radius-md);
}

.result-meta {
  display: flex;
  gap: 20px;
  flex-wrap: wrap;
  font-size: 13px;
  color: var(--text-sub);
  margin-bottom: 10px;
}

.codes-textarea {
  height: 160px;
  font-family: 'SF Mono', Menlo, Consolas, monospace;
  font-size: 13px;
  resize: vertical;
}

.result-actions {
  display: flex;
  gap: 10px;
  margin-top: 12px;
}

.copy-tip {
  margin-top: 8px;
  font-size: 13px;
  color: #276749;
}

/* 弹窗 */
.modal-mask {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.4);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 200;
}

.modal-card {
  width: 100%;
  max-width: 420px;
  padding: 24px;
  max-height: 90vh;
  overflow: auto;
}

.modal-title {
  font-size: 17px;
  font-weight: 600;
  margin: 0 0 16px;
}

.modal-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  margin-top: 16px;
}
</style>
