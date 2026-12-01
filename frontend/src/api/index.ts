import axios from 'axios'

const API_BASE_URL = '/api'

// ==================== 用户认证 ====================

const TOKEN_KEY = 'wms_token'

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

export function setToken(token: string) {
  localStorage.setItem(TOKEN_KEY, token)
}

export function clearToken() {
  localStorage.removeItem(TOKEN_KEY)
}

// 供 fetch 调用（SSE 流式接口）手动附带鉴权头
export function getAuthHeaders(): Record<string, string> {
  const token = getToken()
  return token ? { Authorization: `Bearer ${token}` } : {}
}

// 请求拦截器：自动附带 JWT Token
axios.interceptors.request.use((config) => {
  const token = getToken()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// 响应拦截器：登录态失效时清除 Token 并跳转登录页
axios.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      clearToken()
      if (!window.location.pathname.startsWith('/login')) {
        window.location.href = '/login'
      }
    }
    return Promise.reject(error)
  }
)

/** 用户级自定义模型服务商配置（脱敏返回形状：api_key 不回传） */
export interface UserProviderConfig {
  type: string
  base_url: string
  model: string
  endpoint_type?: string
  high_concurrency?: boolean
  short_prompt?: boolean
  async_poll?: boolean
  poll_timeout?: number
  image_size?: string
  size?: string
  quality?: string
  response_format?: string
  /** api_key 不回传，用这两个字段表示已配置状态 */
  has_api_key?: boolean
  api_key_masked?: string
}

export interface AuthUser {
  id: number
  username: string
  /** 余额，单位：分（展示时 /100 转元） */
  balance: number
  subscription_end: string | null
  is_admin: boolean
  /** 订阅用户每日生图额度（北京时间 0 点重置） */
  daily_quota?: { used: number; limit: number }
  custom_api_key_text: string | null
  custom_api_key_image: string | null
  /** 用户级自定义模型服务商（模型工厂，脱敏） */
  custom_text_provider?: UserProviderConfig | null
  custom_image_provider?: UserProviderConfig | null
}

export async function authLogin(
  username: string,
  password: string
): Promise<{ access_token: string; user: AuthUser }> {
  const response = await axios.post(`${API_BASE_URL}/auth/login`, { username, password })
  return response.data
}

export async function authRegister(username: string, password: string): Promise<void> {
  await axios.post(`${API_BASE_URL}/auth/register`, { username, password })
}

export async function authMe(): Promise<AuthUser> {
  const response = await axios.get(`${API_BASE_URL}/auth/me`)
  return response.data
}

export async function authUpdateMe(data: {
  custom_api_key_text?: string
  custom_api_key_image?: string
  /** 用户级自定义模型服务商：完整配置（含明文 api_key）或 null 清除；api_key 留空 = 保留原值 */
  custom_text_provider?: Record<string, unknown> | null
  custom_image_provider?: Record<string, unknown> | null
}): Promise<void> {
  await axios.put(`${API_BASE_URL}/auth/me`, data)
}

// 测试用户级自定义服务商连接（api_key 缺省时服务端从已存配置补全）
export async function testUserProvider(config: {
  purpose: 'text' | 'image'
  type?: string
  api_key?: string
  base_url?: string
  model?: string
  endpoint_type?: string
  async_poll?: boolean
}): Promise<{
  success: boolean
  message?: string
  error?: string
}> {
  const response = await axios.post(`${API_BASE_URL}/user/providers/test`, config)
  return response.data
}

export async function redeemGiftCode(code: string): Promise<{
  msg: string
  /** 兑换后余额，单位：分 */
  balance: number
  subscription_end: string | null
}> {
  const response = await axios.post(`${API_BASE_URL}/billing/cards/redeem`, { code })
  return response.data
}

export interface TransactionRecord {
  id: number
  /** 金额，单位：分（负数扣费、正数充值/退款） */
  amount: number
  description: string | null
  created_at: string
}

export async function getTransactions(): Promise<TransactionRecord[]> {
  const response = await axios.get(`${API_BASE_URL}/billing/transactions`)
  return response.data
}

// ==================== 套餐 ====================

export interface Plan {
  id: number
  name: string
  type: 'SUBSCRIPTION' | 'BALANCE'
  /** 售价，单位：分 */
  price: number
  /** SUBSCRIPTION: 天数；BALANCE: 到账金额（分） */
  value: number
  active?: boolean
  sort_order?: number
}

// 公开接口：上架中的套餐（前台展示价格）
export async function getPlans(): Promise<Plan[]> {
  const response = await axios.get(`${API_BASE_URL}/billing/plans`)
  return response.data.plans
}

// ==================== 管理后台 ====================

export async function getAdminPlans(): Promise<Plan[]> {
  const response = await axios.get(`${API_BASE_URL}/admin/plans`)
  return response.data.plans
}

export async function createPlan(data: {
  name: string
  type: 'SUBSCRIPTION' | 'BALANCE'
  price: number
  value: number
  sort_order?: number
}): Promise<Plan> {
  const response = await axios.post(`${API_BASE_URL}/admin/plans`, data)
  return response.data.plan
}

export async function updatePlan(planId: number, data: Partial<Omit<Plan, 'id'>>): Promise<Plan> {
  const response = await axios.put(`${API_BASE_URL}/admin/plans/${planId}`, data)
  return response.data.plan
}

export async function deletePlan(planId: number): Promise<void> {
  await axios.delete(`${API_BASE_URL}/admin/plans/${planId}`)
}

export interface CardGenerateResult {
  success: boolean
  batch_no: string
  type: string
  value: number
  count: number
  codes: string[]
}

export async function generateCards(data: {
  count: number
  plan_id?: number
  type?: 'SUBSCRIPTION' | 'BALANCE'
  value?: number
}): Promise<CardGenerateResult> {
  const response = await axios.post(`${API_BASE_URL}/admin/cards/generate`, data)
  return response.data
}

export interface AdminCard {
  id: number
  code: string
  type: string
  /** BALANCE: 面值（分）；SUBSCRIPTION: 天数 */
  value: number
  status: string
  batch_no: string | null
  used_by_id: number | null
  used_at: string | null
  created_at: string
}

export async function getAdminCards(params: {
  page?: number
  page_size?: number
  status?: string
  batch_no?: string
}): Promise<{ total: number; page: number; page_size: number; cards: AdminCard[] }> {
  const response = await axios.get(`${API_BASE_URL}/admin/cards`, { params })
  return response.data
}

// 下载礼品卡 CSV（需带鉴权头，用 fetch + blob 触发浏览器下载）
export async function exportCardsCsv(batchNo?: string): Promise<void> {
  const params = new URLSearchParams()
  if (batchNo) params.set('batch_no', batchNo)
  const response = await fetch(
    `${API_BASE_URL}/admin/cards/export?${params.toString()}`,
    { headers: getAuthHeaders() }
  )
  if (!response.ok) {
    throw new Error(await parseResponseError(response))
  }
  const blob = await response.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `giftcards_${batchNo || 'all'}.csv`
  a.click()
  URL.revokeObjectURL(url)
}

export interface AdminUser {
  id: number
  username: string
  /** 余额，单位：分 */
  balance: number
  subscription_active: boolean
  subscription_end: string | null
  is_admin: boolean
  created_at: string
}

export async function getAdminUsers(params: {
  page?: number
  page_size?: number
}): Promise<{ total: number; page: number; page_size: number; users: AdminUser[] }> {
  const response = await axios.get(`${API_BASE_URL}/admin/users`, { params })
  return response.data
}

/** 管理员重置用户密码（用户忘记密码时的兜底手段） */
export async function resetUserPassword(userId: number, newPassword: string): Promise<{ success: boolean; msg?: string }> {
  const response = await axios.post(`${API_BASE_URL}/admin/users/${userId}/reset_password`, {
    new_password: newPassword
  })
  return response.data
}

export interface Page {
  index: number
  type: 'cover' | 'content' | 'summary'
  content: string
}

export interface OutlineResponse {
  success: boolean
  outline?: string
  pages?: Page[]
  error?: string
}

export interface ProgressEvent {
  index: number
  status: 'generating' | 'done' | 'error'
  current?: number
  total?: number
  image_url?: string
  message?: string
}

// 解析 fetch 响应中的错误信息（如 402 余额不足、401 未登录）
async function parseResponseError(response: Response): Promise<string> {
  try {
    const data = await response.json()
    if (data?.error) {
      return data.error
    }
  } catch {
    // 响应体不是 JSON，使用默认信息
  }
  return `请求失败（HTTP ${response.status}）`
}

export interface FinishEvent {
  success: boolean
  task_id: string
  images: string[]
}

// 生成大纲（支持图片上传）
export async function generateOutline(
  topic: string,
  images?: File[]
): Promise<OutlineResponse & { has_images?: boolean }> {
  // 如果有图片，使用 FormData
  if (images && images.length > 0) {
    const formData = new FormData()
    formData.append('topic', topic)
    images.forEach((file) => {
      formData.append('images', file)
    })

    const response = await axios.post<OutlineResponse & { has_images?: boolean }>(
      `${API_BASE_URL}/outline`,
      formData,
      {
        headers: {
          'Content-Type': 'multipart/form-data'
        }
      }
    )
    return response.data
  }

  // 无图片，使用 JSON
  const response = await axios.post<OutlineResponse>(`${API_BASE_URL}/outline`, {
    topic
  })
  return response.data
}

// 获取图片 URL（新格式：task_id/filename）
// thumbnail 参数：true=缩略图（默认），false=原图
export function getImageUrl(taskId: string, filename: string, thumbnail: boolean = true): string {
  const thumbParam = thumbnail ? '?thumbnail=true' : '?thumbnail=false'
  return `${API_BASE_URL}/images/${taskId}/${filename}${thumbParam}`
}

// 重新生成图片（即使成功的也可以重新生成）
export async function regenerateImage(
  taskId: string,
  page: Page,
  useReference: boolean = true,
  context?: {
    fullOutline?: string
    userTopic?: string
  }
): Promise<{ success: boolean; index: number; image_url?: string; error?: string }> {
  const response = await axios.post(`${API_BASE_URL}/regenerate`, {
    task_id: taskId,
    page,
    use_reference: useReference,
    full_outline: context?.fullOutline,
    user_topic: context?.userTopic
  })
  return response.data
}

// 批量重试失败的图片（SSE）
export async function retryFailedImages(
  taskId: string,
  pages: Page[],
  onProgress: (event: ProgressEvent) => void,
  onComplete: (event: ProgressEvent) => void,
  onError: (event: ProgressEvent) => void,
  onFinish: (event: { success: boolean; total: number; completed: number; failed: number }) => void,
  onStreamError: (error: Error) => void
) {
  try {
    const response = await fetch(`${API_BASE_URL}/retry-failed`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...getAuthHeaders()
      },
      body: JSON.stringify({
        task_id: taskId,
        pages
      })
    })

    if (!response.ok) {
      throw new Error(await parseResponseError(response))
    }

    const reader = response.body?.getReader()
    if (!reader) {
      throw new Error('无法读取响应流')
    }

    const decoder = new TextDecoder()
    let buffer = ''

    while (true) {
      const { done, value } = await reader.read()

      if (done) break

      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n\n')
      buffer = lines.pop() || ''

      for (const line of lines) {
        if (!line.trim()) continue

        const [eventLine, dataLine] = line.split('\n')
        if (!eventLine || !dataLine) continue

        const eventType = eventLine.replace('event: ', '').trim()
        const eventData = dataLine.replace('data: ', '').trim()

        try {
          const data = JSON.parse(eventData)

          switch (eventType) {
            case 'retry_start':
              onProgress({ index: -1, status: 'generating', message: data.message })
              break
            case 'complete':
              onComplete(data)
              break
            case 'error':
              onError(data)
              break
            case 'retry_finish':
              onFinish(data)
              break
          }
        } catch (e) {
          console.error('解析 SSE 数据失败:', e)
        }
      }
    }
  } catch (error) {
    onStreamError(error as Error)
  }
}

// ==================== 历史记录相关 API ====================

export interface HistoryRecord {
  id: string
  title: string
  created_at: string
  updated_at: string
  status: string
  thumbnail: string | null
  page_count: number
  task_id: string | null
}

export interface HistoryDetail {
  id: string
  title: string
  created_at: string
  updated_at: string
  outline: {
    raw: string
    pages: Page[]
  }
  images: {
    task_id: string | null
    generated: string[]
  }
  status: string
  thumbnail: string | null
}

// 创建历史记录
export async function createHistory(
  topic: string,
  outline: { raw: string; pages: Page[] },
  taskId?: string
): Promise<{ success: boolean; record_id?: string; error?: string }> {
  const response = await axios.post(`${API_BASE_URL}/history`, {
    topic,
    outline,
    task_id: taskId
  })
  return response.data
}

// 获取历史记录列表
export async function getHistoryList(
  page: number = 1,
  pageSize: number = 20,
  status?: string
): Promise<{
  success: boolean
  records: HistoryRecord[]
  total: number
  page: number
  page_size: number
  total_pages: number
}> {
  const params: any = { page, page_size: pageSize }
  if (status) params.status = status

  const response = await axios.get(`${API_BASE_URL}/history`, { params })
  return response.data
}

// 获取历史记录详情
export async function getHistory(recordId: string): Promise<{
  success: boolean
  record?: HistoryDetail
  error?: string
}> {
  const response = await axios.get(`${API_BASE_URL}/history/${recordId}`)
  return response.data
}

// 更新历史记录
export async function updateHistory(
  recordId: string,
  data: {
    outline?: { raw: string; pages: Page[] }
    images?: { task_id: string | null; generated: string[] }
    status?: string
    thumbnail?: string
  }
): Promise<{ success: boolean; error?: string }> {
  const response = await axios.put(`${API_BASE_URL}/history/${recordId}`, data)
  return response.data
}

// 删除历史记录
export async function deleteHistory(recordId: string): Promise<{
  success: boolean
  error?: string
}> {
  const response = await axios.delete(`${API_BASE_URL}/history/${recordId}`)
  return response.data
}

// 搜索历史记录
export async function searchHistory(keyword: string): Promise<{
  success: boolean
  records: HistoryRecord[]
}> {
  const response = await axios.get(`${API_BASE_URL}/history/search`, {
    params: { keyword }
  })
  return response.data
}

// 获取统计信息
export async function getHistoryStats(): Promise<{
  success: boolean
  total: number
  by_status: Record<string, number>
}> {
  const response = await axios.get(`${API_BASE_URL}/history/stats`)
  return response.data
}

// 查询生成任务的内存态（已生成/失败页），用于页面刷新后恢复
export async function getTaskState(taskId: string): Promise<{
  success: boolean
  state?: {
    generated: Record<number, string>
    failed: Record<number, string>
    has_cover: boolean
  }
  error?: string
}> {
  try {
    const response = await axios.get(`${API_BASE_URL}/task/${taskId}`)
    return response.data
  } catch (e: any) {
    if (e.response?.data) return e.response.data
    throw e
  }
}

// 使用 POST 方式生成图片（更可靠）
export async function generateImagesPost(
  pages: Page[],
  taskId: string | null,
  fullOutline: string,
  onProgress: (event: ProgressEvent) => void,
  onComplete: (event: ProgressEvent) => void,
  onError: (event: ProgressEvent) => void,
  onFinish: (event: FinishEvent) => void,
  onStreamError: (error: Error) => void,
  userImages?: File[],
  userTopic?: string
) {
  try {
    // 将用户图片转换为 base64
    let userImagesBase64: string[] = []
    if (userImages && userImages.length > 0) {
      userImagesBase64 = await Promise.all(
        userImages.map(file => {
          return new Promise<string>((resolve, reject) => {
            const reader = new FileReader()
            reader.onload = () => resolve(reader.result as string)
            reader.onerror = reject
            reader.readAsDataURL(file)
          })
        })
      )
    }

    const response = await fetch(`${API_BASE_URL}/generate`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...getAuthHeaders()
      },
      body: JSON.stringify({
        pages,
        task_id: taskId,
        full_outline: fullOutline,
        user_images: userImagesBase64.length > 0 ? userImagesBase64 : undefined,
        user_topic: userTopic || ''
      })
    })

    if (!response.ok) {
      throw new Error(await parseResponseError(response))
    }

    const reader = response.body?.getReader()
    if (!reader) {
      throw new Error('无法读取响应流')
    }

    const decoder = new TextDecoder()
    let buffer = ''

    while (true) {
      const { done, value } = await reader.read()

      if (done) break

      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n\n')
      buffer = lines.pop() || ''

      for (const line of lines) {
        if (!line.trim()) continue

        const [eventLine, dataLine] = line.split('\n')
        if (!eventLine || !dataLine) continue

        const eventType = eventLine.replace('event: ', '').trim()
        const eventData = dataLine.replace('data: ', '').trim()

        try {
          const data = JSON.parse(eventData)

          switch (eventType) {
            case 'progress':
              onProgress(data)
              break
            case 'complete':
              onComplete(data)
              break
            case 'error':
              onError(data)
              break
            case 'finish':
              onFinish(data)
              break
          }
        } catch (e) {
          console.error('解析 SSE 数据失败:', e)
        }
      }
    }
  } catch (error) {
    onStreamError(error as Error)
  }
}

// 扫描所有任务并同步图片列表
export async function scanAllTasks(): Promise<{
  success: boolean
  total_tasks?: number
  synced?: number
  failed?: number
  orphan_tasks?: string[]
  results?: any[]
  error?: string
}> {
  const response = await axios.post(`${API_BASE_URL}/history/scan-all`)
  return response.data
}

// ==================== 配置管理 API ====================

export interface Config {
  text_generation: {
    active_provider: string
    providers: Record<string, any>
  }
  image_generation: {
    active_provider: string
    providers: Record<string, any>
  }
}

// 获取配置
export async function getConfig(): Promise<{
  success: boolean
  config?: Config
  error?: string
}> {
  const response = await axios.get(`${API_BASE_URL}/config`)
  return response.data
}

// 更新配置
export async function updateConfig(config: Partial<Config>): Promise<{
  success: boolean
  message?: string
  error?: string
}> {
  const response = await axios.post(`${API_BASE_URL}/config`, config)
  return response.data
}

// 测试服务商连接
export async function testConnection(config: {
  type: string
  provider_name?: string
  api_key?: string
  base_url?: string
  model: string
  endpoint_type?: string
  purpose?: 'text' | 'image'
}): Promise<{
  success: boolean
  message?: string
  error?: string
}> {
  const response = await axios.post(`${API_BASE_URL}/config/test`, config)
  return response.data
}
