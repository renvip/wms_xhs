"""Image API 图片生成器"""
import logging
import time
import random
import base64
import requests
from typing import Dict, Any, Optional, List, Union
from .base import ImageGeneratorBase
from ..utils.image_compressor import compress_image

logger = logging.getLogger(__name__)


def retry_on_error(max_retries: int = 3, base_delay: float = 2):
    """错误重试装饰器"""
    def decorator(func):
        def wrapper(*args, **kwargs):
            last_error = None
            for attempt in range(max_retries):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    last_error = e
                    if attempt < max_retries - 1:
                        delay = base_delay * (2 ** attempt) + random.uniform(0, 1)
                        logger.warning(f"请求失败，{delay:.1f}秒后重试 (尝试 {attempt + 2}/{max_retries}): {str(e)[:100]}")
                        time.sleep(delay)
            raise last_error
        return wrapper
    return decorator


class ImageApiGenerator(ImageGeneratorBase):
    """Image API 生成器"""

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        logger.debug("初始化 ImageApiGenerator...")
        # 测试连接等场景 config 字段可能显式为 None（key 存在但值空），
        # dict.get 的默认值不生效，统一用 or 兜底
        # 去除末尾 /v1（rstrip 会把以 v/1 结尾的路径误截断）
        _base = (config.get('base_url') or 'https://api.example.com').rstrip('/')
        if _base.endswith('/v1'):
            _base = _base[:-3]
        self.base_url = _base
        self.model = config.get('model') or 'default-model'
        self.default_aspect_ratio = config.get('default_aspect_ratio') or '3:4'
        self.image_size = config.get('image_size') or '4K'

        # 异步任务制（如 Right Code /draw）：提交带 async=true 立即返回 task_id，
        # 再轮询站点级 /v1/tasks/{task_id} 直到 completed 取结果
        self.async_poll = bool(config.get('async_poll', False))
        self.poll_timeout = int(config.get('poll_timeout') or 300)
        self.poll_interval = float(config.get('poll_interval') or 2.5)
        # 任务查询地址默认从 base_url 推导站点根（scheme://netloc），可显式覆盖
        self.task_query_base_url = config.get('task_query_base_url') or ''

        # 端点路径：支持 auto（默认）——按模型名自动分配接口协议；
        # 不同模型必须走对应协议（GPT Image 系 → OpenAI Images，Nano Banana 等
        # Gemini 图像模型 → generateContent），选错接口网关直接拒绝
        endpoint_type = (config.get('endpoint_type') or '').strip() or 'auto'
        if endpoint_type == 'auto':
            endpoint_type = self._infer_endpoint_by_model(self.model)
        # 兼容旧的简写格式
        elif endpoint_type == 'images':
            endpoint_type = '/v1/images/generations'
        elif endpoint_type == 'chat':
            endpoint_type = '/v1/chat/completions'
        elif endpoint_type == 'gemini_draw':
            # Gemini 图像模型（Nano Banana 系列）：generateContent 协议
            endpoint_type = 'gemini_generate'
        elif endpoint_type == 'gemini' and 'generateContent' in (config.get('base_url') or ''):
            endpoint_type = 'gemini_generate'
        # 确保以 / 开头
        if endpoint_type != 'gemini_generate' and not endpoint_type.startswith('/'):
            endpoint_type = '/' + endpoint_type
        self.endpoint_type = endpoint_type

        # 异步 OpenAI 协议的图片编辑端点（带参考图时使用，JSON 传图支持异步）
        self.edits_endpoint = config.get('edits_endpoint') or '/v1/images/edits'
        # 显式配置 size 时直接透传（如 rightapi GPT Image 系列要求像素值 1536x2048）
        self.size_override = config.get('size') or ''

        logger.info(f"ImageApiGenerator 初始化完成: base_url={self.base_url}, model={self.model}, endpoint={self.endpoint_type}, async_poll={self.async_poll}")

    @staticmethod
    def _infer_endpoint_by_model(model: str) -> str:
        """
        按模型名自动分配接口协议（endpoint_type: auto 时调用）

        - Nano Banana / Gemini 图像模型（gemini-nano-banana-2.1、
          gemini-3-pro-image-preview 等）→ generateContent 协议
        - 其余（gpt-image 系、flux 等）→ OpenAI Images 协议
        """
        name = (model or '').lower()
        if 'nano-banana' in name or ('gemini' in name and 'image' in name):
            return 'gemini_generate'
        return '/v1/images/generations'

    def validate_config(self) -> bool:
        """验证配置是否有效"""
        if not self.api_key:
            logger.error("Image API Key 未配置")
            raise ValueError(
                "Image API Key 未配置。\n"
                "解决方案：在系统设置页面编辑该服务商，填写 API Key"
            )
        return True

    def get_supported_sizes(self) -> List[str]:
        """获取支持的图片尺寸"""
        return ["1K", "2K", "4K"]

    def get_supported_aspect_ratios(self) -> List[str]:
        """获取支持的宽高比"""
        return ["1:1", "2:3", "3:2", "3:4", "4:3", "4:5", "5:4", "9:16", "16:9", "21:9"]

    @retry_on_error(max_retries=3, base_delay=2)
    def generate_image(
        self,
        prompt: str,
        aspect_ratio: str = None,
        temperature: float = 1.0,
        model: str = None,
        reference_image: Optional[bytes] = None,
        reference_images: Optional[List[bytes]] = None,
        **kwargs
    ) -> bytes:
        """
        生成图片

        Args:
            prompt: 图片描述
            aspect_ratio: 宽高比
            temperature: 创意度（未使用，保留接口兼容）
            model: 模型名称
            reference_image: 单张参考图片数据（向后兼容）
            reference_images: 多张参考图片数据列表

        Returns:
            生成的图片二进制数据
        """
        self.validate_config()

        if aspect_ratio is None:
            aspect_ratio = self.default_aspect_ratio

        if model is None:
            model = self.model

        logger.info(f"Image API 生成图片: model={model}, aspect_ratio={aspect_ratio}, endpoint={self.endpoint_type}, async_poll={self.async_poll}")

        # 根据端点类型选择不同的生成方式
        if self.endpoint_type == 'gemini_generate':
            return self._generate_via_gemini_api(prompt, aspect_ratio, model, reference_image, reference_images)
        elif 'chat' in self.endpoint_type or 'completions' in self.endpoint_type:
            return self._generate_via_chat_api(prompt, aspect_ratio, model, reference_image, reference_images)
        else:
            return self._generate_via_images_api(prompt, aspect_ratio, model, reference_image, reference_images)

    def _generate_via_images_api(
        self,
        prompt: str,
        aspect_ratio: str,
        model: str,
        reference_image: Optional[bytes] = None,
        reference_images: Optional[List[bytes]] = None
    ) -> bytes:
        """通过 /v1/images/generations 端点生成图片"""
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        if self.async_poll:
            # 异步任务制服务商（如 Right Code /draw）：固定带 async=true，
            # 非标字段 aspect_ratio/image_size 不发送，避免被网关校验拒绝。
            # GPT Image 系列的 size 是像素值（宽高需为 16 的倍数）；
            # 配置 size 可直接覆盖，否则按比例查内置映射表。
            payload = {
                "model": model,
                "prompt": prompt,
                "n": 1,
                "size": self.size_override or self._ratio_to_pixels(aspect_ratio),
                "async": True,
            }
            # quality 档位（gpt-image 系列 auto/low/medium/high/xhigh/max），配置才发送
            quality = self.config.get('quality', '')
            if quality:
                payload["quality"] = quality
        else:
            payload = {
                "model": model,
                "prompt": prompt,
                "aspect_ratio": aspect_ratio,
                "image_size": self.image_size
            }

            # response_format 可配置：部分服务商（如智谱 CogView）不支持该参数或只返回 url。
            # 默认不发送，由响应解析端同时兼容 b64_json 与 url 两种返回。
            response_format = self.config.get('response_format', '')
            if response_format:
                payload["response_format"] = response_format

        # 收集所有参考图片
        all_reference_images = []
        if reference_images and len(reference_images) > 0:
            all_reference_images.extend(reference_images)
        if reference_image and reference_image not in all_reference_images:
            all_reference_images.append(reference_image)

        # 如果有参考图片，添加到 image 数组
        has_reference = False
        if all_reference_images:
            logger.debug(f"  添加 {len(all_reference_images)} 张参考图片")
            image_uris = []
            for idx, img_data in enumerate(all_reference_images):
                compressed_img = compress_image(img_data, max_size_kb=200)
                logger.debug(f"  参考图 {idx}: {len(img_data)} -> {len(compressed_img)} bytes")
                base64_image = base64.b64encode(compressed_img).decode('utf-8')
                data_uri = f"data:image/png;base64,{base64_image}"
                image_uris.append(data_uri)

            payload["image"] = image_uris
            has_reference = True

            ref_count = len(all_reference_images)
            enhanced_prompt = f"""参考提供的 {ref_count} 张图片的风格（色彩、光影、构图、氛围），生成一张新图片。

新图片内容：{prompt}

要求：
1. 保持相似的色调和氛围
2. 使用相似的光影处理
3. 保持一致的画面质感
4. 如果参考图中有人物或产品，可以适当融入"""
            payload["prompt"] = enhanced_prompt

        # 异步任务制下，带参考图必须走图片编辑端点（如 Right Code：
        # /v1/images/generations 不接收 image 字段，编辑走 /v1/images/edits），
        # JSON 传图（data URL 数组）支持异步任务
        endpoint_path = self.endpoint_type
        if self.async_poll and has_reference and 'images/generations' in endpoint_path:
            endpoint_path = self.edits_endpoint
            if not endpoint_path.startswith('/'):
                endpoint_path = '/' + endpoint_path
            logger.info(f"  带参考图，切换到图片编辑端点: {endpoint_path}")

        api_url = f"{self.base_url}{endpoint_path}"
        logger.debug(f"  发送请求到: {api_url}")
        response = requests.post(api_url, headers=headers, json=payload, timeout=300)

        if response.status_code != 200:
            error_detail = response.text[:500]
            logger.error(f"Image API 请求失败: status={response.status_code}, error={error_detail}")
            raise Exception(
                f"Image API 请求失败 (状态码: {response.status_code})\n"
                f"错误详情: {error_detail}\n"
                f"请求地址: {api_url}\n"
                "可能原因：\n"
                "1. API密钥无效或已过期\n"
                "2. 请求参数不符合API要求\n"
                "3. API服务端错误\n"
                "4. Base URL配置错误\n"
                "建议：检查API密钥和base_url配置"
            )

        result = response.json()
        logger.debug(f"  API 响应: data 长度={len(result.get('data', []) or [])}")

        # 提交阶段直接失败（参数错误/余额不足/上游拒绝）：status=failed 立即抛错，
        # 不进轮询（该任务可能已不可查询）
        if result.get("status") == "failed" and not result.get("data"):
            error = result.get("error")
            err_msg = error.get("message") if isinstance(error, dict) else error
            raise Exception(f"绘图任务提交失败: {err_msg or str(result)[:300]}")

        # 异步任务制：提交响应只带 task_id（即使未显式开启 async_poll 也兜底识别）
        if not result.get("data") and result.get("task_id"):
            logger.info(f"  服务商返回异步任务: task_id={result['task_id']}")
            return self._poll_async_task(result["task_id"])

        if "data" in result and len(result["data"]):
            return self._extract_image_from_item(result["data"][0])

        logger.error(f"无法从响应中提取图片数据: {str(result)[:200]}")
        raise Exception(
            f"图片数据提取失败：未找到 b64_json 或 url 数据。\n"
            f"API响应片段: {str(result)[:500]}\n"
            "可能原因：\n"
            "1. API返回格式与预期不符\n"
            "2. 该模型不支持当前请求参数\n"
            "建议：检查API文档确认返回格式要求"
        )

    def _ratio_to_pixels(self, aspect_ratio: str) -> str:
        """
        宽高比转像素尺寸（GPT Image 系列要求像素值，且宽高须为 16 的倍数，
        总像素 655,360~8,294,400）。无匹配映射时原样返回比例串（部分服务商支持）。
        """
        mapping = {
            "1:1": "2048x2048",
            "3:4": "1536x2048",   # 小红书标准竖图，精确 3:4
            "4:3": "2048x1536",
            "2:3": "1024x1536",
            "3:2": "1536x1024",
            "4:5": "1280x1600",
            "5:4": "1600x1280",
            "9:16": "1152x2048",
            "16:9": "2048x1152",
            "21:9": "2688x1152",
        }
        return mapping.get(aspect_ratio, aspect_ratio)

    def _site_root(self) -> str:
        """从 base_url 推导站点根（scheme://netloc），用于站点级任务查询接口"""
        from urllib.parse import urlparse
        parsed = urlparse(self.base_url)
        return f"{parsed.scheme}://{parsed.netloc}"

    def _poll_async_task(self, task_id: str) -> bytes:
        """
        轮询异步绘图任务直到完成（Right Code 等异步任务制服务商）

        任务查询为站点级接口：{站点根}/v1/tasks/{task_id}，不带 /draw 前缀。
        完成响应按提交协议回译：OpenAI 请求返回 Images 形状（{"created", "data"}），
        Gemini 请求返回 generateContent 形状（{"candidates"}），判断顺序 data → candidates → status。
        """
        query_base = self.task_query_base_url or self._site_root()
        query_url = f"{query_base}/v1/tasks/{task_id}"
        headers = {"Authorization": f"Bearer {self.api_key}"}
        logger.info(f"  开始轮询异步任务: {query_url} (间隔 {self.poll_interval}s, 超时 {self.poll_timeout}s)")

        started = time.time()
        while time.time() - started < self.poll_timeout:
            resp = requests.get(query_url, headers=headers, timeout=30)
            if resp.status_code != 200:
                raise Exception(f"异步任务查询失败 (HTTP {resp.status_code}): {resp.text[:200]}")

            result = resp.json()

            # 完成形态（OpenAI 协议回译）：直接带 data，可能不含 status 字段
            if result.get("data"):
                image_data = self._extract_image_from_item(result["data"][0])
                logger.info(f"✅ 异步任务完成: task_id={task_id}")
                return image_data

            # 完成形态（Gemini 协议回译）：candidates[].content.parts[].text 即图片 URL/data URI
            if result.get("candidates"):
                image_data = self._extract_image_from_gemini(result)
                logger.info(f"✅ 异步任务完成: task_id={task_id}")
                return image_data

            status = (result.get("status") or "").lower()
            if status in ("failed", "error", "expired", "cancelled", "canceled"):
                error = result.get("error")
                err_msg = error.get("message") if isinstance(error, dict) else error
                raise Exception(
                    f"异步绘图任务失败: {err_msg or str(result)[:300]}\n"
                    f"task_id: {task_id}"
                )

            # queued / in_progress / processing / 其他 → 继续轮询
            time.sleep(self.poll_interval)

        raise Exception(
            f"异步绘图任务轮询超时（{self.poll_timeout}s）\n"
            f"task_id: {task_id}\n"
            "可能原因：\n"
            "1. 服务端排队拥挤，可稍后重试\n"
            "2. 可在服务商配置中调大 poll_timeout"
        )

    def _extract_image_from_gemini(self, result: dict) -> bytes:
        """从 Gemini generateContent 形状响应提取图片（parts[].text 为图片 URL 或 data URI）"""
        candidates = result.get("candidates") or []
        if candidates:
            parts = (candidates[0].get("content") or {}).get("parts") or []
            for part in parts:
                text = part.get("text") or ""
                text = text.strip()
                if text.startswith("data:"):
                    b64_string = text.split(',', 1)[1]
                    image_data = base64.b64decode(b64_string)
                    logger.info(f"✅ Gemini 图片提取成功(data URI): {len(image_data)} bytes")
                    return image_data
                if text.startswith("http://") or text.startswith("https://"):
                    return self._download_image(text)
                # inline_data 形态（部分网关直接回内联数据）
                inline = part.get("inline_data") or part.get("inlineData")
                if inline and inline.get("data"):
                    image_data = base64.b64decode(inline["data"])
                    logger.info(f"✅ Gemini 图片提取成功(inline_data): {len(image_data)} bytes")
                    return image_data
        raise Exception(
            f"无法从 Gemini 响应中提取图片数据。\n"
            f"API响应片段: {str(result)[:500]}"
        )

    def _extract_image_from_item(self, item: dict) -> bytes:
        """从 data 数组单项提取图片二进制：兼容 b64_json 与 url（含 data URI）"""
        if item.get("b64_json"):
            b64_data_uri = item["b64_json"]
            if b64_data_uri.startswith('data:'):
                b64_string = b64_data_uri.split(',', 1)[1]
            else:
                b64_string = b64_data_uri
            image_data = base64.b64decode(b64_string)
            logger.info(f"✅ Image API 图片生成成功: {len(image_data)} bytes")
            return image_data

        if item.get("url"):
            image_url = item["url"]
            if image_url.startswith('data:'):
                b64_string = image_url.split(',', 1)[1]
                image_data = base64.b64decode(b64_string)
                logger.info(f"✅ Image API 图片生成成功(data URI): {len(image_data)} bytes")
                return image_data

            # 返回 url 的服务商：立即下载，URL 通常限时有效
            logger.info(f"  返回为图片 URL，正在下载: {image_url[:100]}")
            img_response = requests.get(image_url, timeout=120)
            if img_response.status_code != 200:
                raise Exception(f"图片下载失败 (HTTP {img_response.status_code}): {image_url[:150]}")
            image_data = img_response.content
            logger.info(f"✅ Image API 图片下载成功: {len(image_data)} bytes")
            return image_data

        raise Exception(
            f"图片数据提取失败：data 项中未找到 b64_json 或 url。\n"
            f"数据项: {str(item)[:300]}"
        )

    def _generate_via_gemini_api(
        self,
        prompt: str,
        aspect_ratio: str,
        model: str,
        reference_image: Optional[bytes] = None,
        reference_images: Optional[List[bytes]] = None
    ) -> bytes:
        """
        通过 Gemini generateContent 协议生成图片（Nano Banana 系列图像模型）

        端点：{base_url}/v1beta/models/{model}:generateContent
        文生图与参考图编辑走同一接口：参考图作为 inline_data 加入 parts。
        异步任务制（async_poll）时带 async=true，提交返回 task_id 后进轮询；
        轮询完成响应为 generateContent 形状（candidates），由 _extract_image_from_gemini 解析。
        """
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        parts = [{"text": prompt}]

        # 参考图：inline_data 传纯 base64（不带 data URI 前缀），统一压成 png
        all_reference_images = []
        if reference_images and len(reference_images) > 0:
            all_reference_images.extend(reference_images)
        if reference_image and reference_image not in all_reference_images:
            all_reference_images.append(reference_image)

        if all_reference_images:
            logger.debug(f"  添加 {len(all_reference_images)} 张参考图片 (inline_data)")
            for idx, img_data in enumerate(all_reference_images):
                compressed_img = compress_image(img_data, max_size_kb=200)
                logger.debug(f"  参考图 {idx}: {len(img_data)} -> {len(compressed_img)} bytes")
                base64_image = base64.b64encode(compressed_img).decode('utf-8')
                parts.append({
                    "inline_data": {
                        "mime_type": "image/png",
                        "data": base64_image
                    }
                })

            ref_count = len(all_reference_images)
            parts[0]["text"] = f"""参考提供的 {ref_count} 张图片的风格（色彩、光影、构图、氛围），生成一张新图片。

新图片内容：{prompt}

要求：
1. 保持相似的色调和氛围
2. 使用相似的光影处理
3. 保持一致的画面质感
4. 如果参考图中有人物或产品，可以适当融入"""

        payload = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "imageConfig": {
                    "aspectRatio": aspect_ratio,
                    "imageSize": self.image_size
                }
            }
        }
        if self.async_poll:
            payload["async"] = True

        api_url = f"{self.base_url}/v1beta/models/{model}:generateContent"
        logger.info(f"Gemini generateContent 生成图片: {api_url}, model={model}, async_poll={self.async_poll}")
        response = requests.post(api_url, headers=headers, json=payload, timeout=300)

        if response.status_code != 200:
            error_detail = response.text[:500]
            logger.error(f"Gemini API 请求失败: status={response.status_code}, error={error_detail}")
            raise Exception(
                f"Gemini API 请求失败 (状态码: {response.status_code})\n"
                f"错误详情: {error_detail}\n"
                f"请求地址: {api_url}\n"
                "可能原因：\n"
                "1. API密钥无效或已过期\n"
                "2. 模型名称与渠道不匹配（Gemini 图像模型须选 generateContent 接口）\n"
                "3. API服务端错误"
            )

        result = response.json()

        # 提交阶段直接失败：status=failed 立即抛错，不进轮询
        if result.get("status") == "failed" and not result.get("candidates"):
            error = result.get("error")
            err_msg = error.get("message") if isinstance(error, dict) else error
            raise Exception(f"绘图任务提交失败: {err_msg or str(result)[:300]}")

        # 异步任务制：提交响应只带 task_id（即使未显式开启 async_poll 也兜底识别）
        if not result.get("candidates") and result.get("task_id"):
            logger.info(f"  服务商返回异步任务: task_id={result['task_id']}")
            return self._poll_async_task(result["task_id"])

        # 同步返回：candidates 形状直接解析
        if result.get("candidates"):
            return self._extract_image_from_gemini(result)

        raise Exception(
            f"无法从 Gemini 响应中提取图片数据。\n"
            f"API响应片段: {str(result)[:500]}"
        )

    def _generate_via_chat_api(
        self,
        prompt: str,
        aspect_ratio: str,
        model: str,
        reference_image: Optional[bytes] = None,
        reference_images: Optional[List[bytes]] = None
    ) -> bytes:
        """通过 /v1/chat/completions 端点生成图片（如即梦 API）"""
        import re

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        # 构建用户消息内容
        user_content: Any = prompt

        # 收集所有参考图片
        all_reference_images = []
        if reference_images and len(reference_images) > 0:
            all_reference_images.extend(reference_images)
        if reference_image and reference_image not in all_reference_images:
            all_reference_images.append(reference_image)

        # 如果有参考图片，构建多模态消息
        if all_reference_images:
            logger.debug(f"  添加 {len(all_reference_images)} 张参考图片到 chat 消息")
            content_parts = [{"type": "text", "text": prompt}]

            for idx, img_data in enumerate(all_reference_images):
                compressed_img = compress_image(img_data, max_size_kb=200)
                logger.debug(f"  参考图 {idx}: {len(img_data)} -> {len(compressed_img)} bytes")
                base64_image = base64.b64encode(compressed_img).decode('utf-8')
                content_parts.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:image/png;base64,{base64_image}"}
                })

            user_content = content_parts

        payload = {
            "model": model,
            "messages": [{"role": "user", "content": user_content}],
            "max_tokens": 4096,
            "temperature": 1.0
        }

        api_url = f"{self.base_url}{self.endpoint_type}"
        logger.info(f"Chat API 生成图片: {api_url}, model={model}")

        response = requests.post(api_url, headers=headers, json=payload, timeout=300)

        if response.status_code != 200:
            error_detail = response.text[:500]
            status_code = response.status_code

            if status_code == 401:
                raise Exception(
                    "❌ API Key 认证失败\n\n"
                    "【可能原因】\n"
                    "1. API Key 无效或已过期\n"
                    "2. API Key 格式错误\n\n"
                    "【解决方案】\n"
                    "在系统设置页面检查 API Key 是否正确"
                )
            elif status_code == 429:
                raise Exception(
                    "⏳ API 配额或速率限制\n\n"
                    "【解决方案】\n"
                    "1. 稍后再试\n"
                    "2. 检查 API 配额使用情况"
                )
            else:
                raise Exception(
                    f"❌ Chat API 请求失败 (状态码: {status_code})\n\n"
                    f"【错误详情】\n{error_detail[:300]}\n\n"
                    f"【请求地址】{api_url}\n"
                    f"【模型】{model}"
                )

        result = response.json()
        logger.debug(f"Chat API 响应: {str(result)[:500]}")

        # 解析响应
        if "choices" in result and len(result["choices"]) > 0:
            choice = result["choices"][0]
            if "message" in choice and "content" in choice["message"]:
                content = choice["message"]["content"]

                if isinstance(content, str):
                    # Markdown 图片链接: ![xxx](url)
                    pattern = r'!\[.*?\]\((https?://[^\s\)]+)\)'
                    urls = re.findall(pattern, content)
                    if urls:
                        logger.info(f"从 Markdown 提取到 {len(urls)} 张图片，下载第一张...")
                        return self._download_image(urls[0])

                    # Markdown 图片 Base64: ![xxx](data:image/...)
                    base64_pattern = r'!\[.*?\]\((data:image\/[^;]+;base64,[^\s\)]+)\)'
                    base64_urls = re.findall(base64_pattern, content)
                    if base64_urls:
                        logger.info("从 Markdown 提取到 Base64 图片数据")
                        base64_data = base64_urls[0].split(",")[1]
                        return base64.b64decode(base64_data)

                    # 纯 Base64 data URL
                    if content.startswith("data:image"):
                        logger.info("检测到 Base64 图片数据")
                        base64_data = content.split(",")[1]
                        return base64.b64decode(base64_data)

                    # 纯 URL
                    if content.startswith("http://") or content.startswith("https://"):
                        logger.info("检测到图片 URL")
                        return self._download_image(content.strip())

        raise Exception(
            "❌ 无法从 Chat API 响应中提取图片数据\n\n"
            f"【响应内容】\n{str(result)[:500]}\n\n"
            "【可能原因】\n"
            "1. 该模型不支持图片生成\n"
            "2. 响应格式与预期不符\n"
            "3. 提示词被安全过滤\n\n"
            "【解决方案】\n"
            "1. 确认模型名称正确\n"
            "2. 修改提示词后重试"
        )

    def _download_image(self, url: str) -> bytes:
        """下载图片并返回二进制数据"""
        logger.info(f"下载图片: {url[:100]}...")
        try:
            response = requests.get(url, timeout=60)
            if response.status_code == 200:
                logger.info(f"✅ 图片下载成功: {len(response.content)} bytes")
                return response.content
            else:
                raise Exception(f"下载图片失败: HTTP {response.status_code}")
        except requests.exceptions.Timeout:
            raise Exception("❌ 下载图片超时，请重试")
        except Exception as e:
            raise Exception(f"❌ 下载图片失败: {str(e)}")
