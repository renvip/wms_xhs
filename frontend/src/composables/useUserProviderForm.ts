import { ref } from 'vue'
import { testUserProvider, type UserProviderConfig } from '../api'
import { useAuthStore } from '../stores/auth'
import type { TextProviderForm, ImageProviderForm } from './useProviderForm'

/**
 * 用户级自定义模型服务商表单管理（模型工厂）
 *
 * 与平台级 useProviderForm 的区别：每用户每用途只有一套配置，
 * 持久化走 PUT /api/auth/me（custom_text_provider / custom_image_provider），
 * 测试走 /api/user/providers/test（普通用户可用）。
 * 弹窗组件 ProviderModal / ImageProviderModal 直接复用（纯受控组件）。
 */

function createEmptyTextForm(): TextProviderForm {
  return {
    name: 'my_text',
    type: 'openai_compatible',
    api_key: '',
    api_key_masked: '',
    base_url: '',
    model: '',
    endpoint_type: '/v1/chat/completions',
    _has_api_key: false
  }
}

function createEmptyImageForm(): ImageProviderForm {
  return {
    name: 'my_image',
    type: 'image_api',
    api_key: '',
    api_key_masked: '',
    base_url: '',
    model: '',
    high_concurrency: false,
    short_prompt: false,
    endpoint_type: 'auto',
    async_poll: false,
    _has_api_key: false
  }
}

export function useUserProviderForm() {
  const auth = useAuthStore()

  const saving = ref(false)
  const testingText = ref(false)
  const testingImage = ref(false)

  const showTextModal = ref(false)
  const showImageModal = ref(false)
  const textForm = ref<TextProviderForm>(createEmptyTextForm())
  const imageForm = ref<ImageProviderForm>(createEmptyImageForm())

  /** 从登录用户资料回填表单（api_key 留空 = 不修改） */
  function loadFromProfile() {
    const text = auth.user?.custom_text_provider as UserProviderConfig | null | undefined
    const image = auth.user?.custom_image_provider as UserProviderConfig | null | undefined

    textForm.value = text
      ? {
          name: 'my_text',
          type: text.type || 'openai_compatible',
          api_key: '',
          api_key_masked: text.api_key_masked || '',
          base_url: text.base_url || '',
          model: text.model || '',
          endpoint_type: text.endpoint_type || '/v1/chat/completions',
          _has_api_key: !!text.has_api_key
        }
      : createEmptyTextForm()

    imageForm.value = image
      ? {
          name: 'my_image',
          type: image.type || 'image_api',
          api_key: '',
          api_key_masked: image.api_key_masked || '',
          base_url: image.base_url || '',
          model: image.model || '',
          high_concurrency: !!image.high_concurrency,
          short_prompt: !!image.short_prompt,
          endpoint_type: image.endpoint_type || 'auto',
          async_poll: !!image.async_poll,
          _has_api_key: !!image.has_api_key
        }
      : createEmptyImageForm()
  }

  function openTextModal() {
    loadFromProfile()
    showTextModal.value = true
  }

  function openImageModal() {
    loadFromProfile()
    showImageModal.value = true
  }

  function closeModals() {
    showTextModal.value = false
    showImageModal.value = false
  }

  /** 表单 → 提交配置（剥离表单辅助字段；api_key 留空 = 保留原值） */
  function textPayload(): Record<string, unknown> {
    const f = textForm.value
    return {
      type: f.type,
      api_key: f.api_key.trim(),
      base_url: f.base_url.trim(),
      model: f.model.trim(),
      endpoint_type: f.endpoint_type
    }
  }

  function imagePayload(): Record<string, unknown> {
    const f = imageForm.value
    return {
      type: f.type,
      api_key: f.api_key.trim(),
      base_url: f.base_url.trim(),
      model: f.model.trim(),
      endpoint_type: f.type === 'image_api' ? f.endpoint_type : undefined,
      async_poll: f.type === 'image_api' ? f.async_poll : undefined,
      high_concurrency: f.high_concurrency,
      short_prompt: f.short_prompt
    }
  }

  async function saveTextProvider() {
    const f = textForm.value
    if (!f.base_url.trim() || !f.model.trim()) {
      alert('请填写 Base URL 与模型名称')
      return
    }
    if (!f.api_key.trim() && !f._has_api_key) {
      alert('请填写 API Key')
      return
    }
    saving.value = true
    try {
      await auth.saveUserProvider('text', textPayload())
      showTextModal.value = false
      return true
    } finally {
      saving.value = false
    }
  }

  async function saveImageProvider() {
    const f = imageForm.value
    if (!f.base_url.trim() || !f.model.trim()) {
      alert('请填写 Base URL 与模型名称')
      return
    }
    if (!f.api_key.trim() && !f._has_api_key) {
      alert('请填写 API Key')
      return
    }
    saving.value = true
    try {
      await auth.saveUserProvider('image', imagePayload())
      showImageModal.value = false
      return true
    } finally {
      saving.value = false
    }
  }

  /** 清除自定义配置，恢复使用平台服务 */
  async function clearProvider(purpose: 'text' | 'image') {
    const label = purpose === 'text' ? '文本生成' : '图片生成'
    if (!confirm(`确定清除自定义${label}服务商，恢复使用平台服务吗？`)) return
    saving.value = true
    try {
      await auth.saveUserProvider(purpose, null)
    } finally {
      saving.value = false
    }
  }

  /** 测试连接（弹窗内：新表单值优先，已存值由服务端补全） */
  async function testTextConnection() {
    testingText.value = true
    try {
      const payload = textPayload() as Record<string, unknown>
      const result = await testUserProvider({ purpose: 'text', ...payload } as any)
      alert('✅ ' + (result.message || '连接成功'))
      return true
    } catch (e: any) {
      alert('❌ 连接失败：' + (e.response?.data?.error || e.message))
      return false
    } finally {
      testingText.value = false
    }
  }

  async function testImageConnection() {
    testingImage.value = true
    try {
      const payload = imagePayload() as Record<string, unknown>
      const result = await testUserProvider({ purpose: 'image', ...payload } as any)
      alert('✅ ' + (result.message || '连接成功'))
      return true
    } catch (e: any) {
      alert('❌ 连接失败：' + (e.response?.data?.error || e.message))
      return false
    } finally {
      testingImage.value = false
    }
  }

  /** 已保存配置快速测试（不弹表单，直接测已存值） */
  async function testSavedProvider(purpose: 'text' | 'image') {
    try {
      const result = await testUserProvider({ purpose })
      alert('✅ ' + (result.message || '连接成功'))
    } catch (e: any) {
      alert('❌ 连接失败：' + (e.response?.data?.error || e.message))
    }
  }

  return {
    saving,
    testingText,
    testingImage,
    showTextModal,
    showImageModal,
    textForm,
    imageForm,
    loadFromProfile,
    openTextModal,
    openImageModal,
    closeModals,
    saveTextProvider,
    saveImageProvider,
    clearProvider,
    testTextConnection,
    testImageConnection,
    testSavedProvider
  }
}
