"""
图片生成相关 API 路由

包含功能：
- 批量生成图片（SSE 流式返回）
- 获取图片
- 重试/重新生成单张图片
- 批量重试失败图片
- 获取任务状态
"""

import os
import json
import base64
import logging
from flask import Blueprint, request, jsonify, Response, send_file, stream_with_context
from backend.services.image import get_image_service, ImageService
from backend.services import billing
from .utils import log_request, log_error
from flask_jwt_extended import jwt_required, get_jwt_identity
from backend.models import User

logger = logging.getLogger(__name__)


def _get_custom_image_provider(user) -> dict | None:
    """用户级自定义图片服务商配置（模型工厂）：非空且含 api_key 才生效"""
    cfg = user.custom_image_provider
    if isinstance(cfg, dict) and cfg.get('api_key'):
        return cfg
    return None


def _pick_image_service(user):
    """按用户配置选择图片服务：有自定义模型服务商则按其完整配置构造（免费），否则用平台单例"""
    custom = _get_custom_image_provider(user)
    if custom:
        return ImageService(config_override=custom)
    return get_image_service()


def create_image_blueprint():
    """创建图片路由蓝图（工厂函数，支持多次调用）"""
    image_bp = Blueprint('image', __name__)

    # ==================== 图片生成 ====================

    @image_bp.route('/generate', methods=['POST'])
    @jwt_required()
    def generate_images():
        """
        批量生成图片（SSE 流式返回）

        计费：使用平台 Key 且未订阅时按 0.4 元/张预扣费，生成结束后按失败张数退款
        """
        try:
            user_id = int(get_jwt_identity())
            user = User.query.get(user_id)
            if not user:
                return jsonify({"success": False, "error": "User not found"}), 404

            data = request.get_json()
            pages = data.get('pages')
            task_id = data.get('task_id')
            full_outline = data.get('full_outline', '')
            user_topic = data.get('user_topic', '')
            user_images = _parse_base64_images(data.get('user_images', []))

            if not pages:
                return jsonify({"success": False, "error": "Pages required"}), 400

            # 计费/额度：自定义模型服务商免费；订阅免费但有每日限额；平台 Key 按量预扣，未完成退款
            image_count = len(pages)
            custom_provider = _get_custom_image_provider(user)
            charge_needed = False
            subscribed_consumed = False

            if custom_provider:
                logger.info(f"User {user.username} using custom image provider: model={custom_provider.get('model')}")
            elif billing.is_subscribed(user):
                ok, err = billing.check_subscription_daily_quota(user, image_count)
                if not ok:
                    return jsonify({"success": False, "error": err}), 402
                billing.consume_subscription_quota(user.id, image_count)
                subscribed_consumed = True
            else:
                charge_needed = True
                ok, err, _ = billing.charge_for_images(
                    user.id, image_count, f"Generate {image_count} images (Task {task_id})"
                )
                if not ok:
                    return jsonify({"success": False, "error": err}), 402

            log_request('/generate', {
                'pages_count': len(pages),
                'task_id': task_id,
                'user_id': user.id
            })

            logger.info(f"🖼️  开始图片生成任务: {task_id}, 共 {len(pages)} 页")

            if custom_provider:
                image_service = ImageService(config_override=custom_provider)
            else:
                image_service = get_image_service()

            def generate():
                """SSE 事件生成器（流结束后按未完成张数退款：失败页 + 刷新中断未尝试的页）"""
                succeeded_count = 0
                try:
                    for event in image_service.generate_images(
                        pages, task_id, full_outline,
                        user_images=user_images if user_images else None,
                        user_topic=user_topic
                    ):
                        event_type = event["event"]
                        event_data = event["data"]

                        if event_type == 'complete':
                            succeeded_count += 1

                        yield f"event: {event_type}\n"
                        yield f"data: {json.dumps(event_data, ensure_ascii=False)}\n\n"
                finally:
                    # 流结束（含客户端中途断开刷新）时，按「预扣 - 已完成」退款
                    not_completed = image_count - succeeded_count
                    logger.info(
                        f"SSE 流结束: task={task_id} ok={succeeded_count}/{image_count} "
                        f"refund={not_completed} charge_needed={charge_needed} subscribed={subscribed_consumed}"
                    )
                    if not_completed > 0:
                        try:
                            if charge_needed:
                                billing.refund_images(
                                    user.id, not_completed,
                                    f"Refund {not_completed} incomplete images (Task {task_id})"
                                )
                            elif subscribed_consumed:
                                billing.refund_subscription_quota(user.id, not_completed)
                        except Exception:
                            logger.exception("退款执行失败")

            return Response(
                stream_with_context(generate()),
                mimetype='text/event-stream',
                headers={
                    'Cache-Control': 'no-cache',
                    'X-Accel-Buffering': 'no',
                }
            )

        except Exception as e:
            log_error('/generate', e)
            error_msg = str(e)
            return jsonify({
                "success": False,
                "error": f"图片生成异常: {error_msg}"
            }), 500

    # ==================== 图片获取 ====================

    @image_bp.route('/images/<task_id>/<filename>', methods=['GET'])
    def get_image(task_id, filename):
        """
        获取图片文件

        路径参数：
        - task_id: 任务 ID
        - filename: 文件名

        查询参数：
        - thumbnail: 是否返回缩略图（默认 true）

        返回：
        - 成功：图片文件
        - 失败：JSON 错误信息
        """
        try:
            logger.debug(f"获取图片: {task_id}/{filename}")

            # 检查是否请求缩略图
            thumbnail = request.args.get('thumbnail', 'true').lower() == 'true'

            # 构建 history 目录路径
            history_root = os.path.join(
                os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
                "history"
            )

            if thumbnail:
                # 尝试返回缩略图
                thumb_filename = f"thumb_{filename}"
                thumb_filepath = os.path.join(history_root, task_id, thumb_filename)

                if os.path.exists(thumb_filepath):
                    return send_file(thumb_filepath, mimetype='image/png')

            # 返回原图
            filepath = os.path.join(history_root, task_id, filename)

            if not os.path.exists(filepath):
                return jsonify({
                    "success": False,
                    "error": f"图片不存在：{task_id}/{filename}"
                }), 404

            return send_file(filepath, mimetype='image/png')

        except Exception as e:
            log_error('/images', e)
            error_msg = str(e)
            return jsonify({
                "success": False,
                "error": f"获取图片失败: {error_msg}"
            }), 500

    # ==================== 重试和重新生成 ====================

    @image_bp.route('/retry', methods=['POST'])
    @jwt_required()
    def retry_single_image():
        """
        重试生成单张失败的图片

        计费：使用平台 Key 且未订阅时扣 0.4 元/张，失败自动退款

        请求体：
        - task_id: 任务 ID（必填）
        - page: 页面信息（必填）
        - use_reference: 是否使用参考图（默认 true）

        返回：
        - success: 是否成功
        - image_url: 新图片 URL
        """
        try:
            user_id = int(get_jwt_identity())
            user = User.query.get(user_id)
            if not user:
                return jsonify({"success": False, "error": "User not found"}), 404

            data = request.get_json()
            task_id = data.get('task_id')
            page = data.get('page')
            use_reference = data.get('use_reference', True)

            log_request('/retry', {
                'task_id': task_id,
                'page_index': page.get('index') if page else None,
                'user_id': user.id
            })

            if not task_id or not page:
                logger.warning("重试请求缺少必要参数")
                return jsonify({
                    "success": False,
                    "error": "参数错误：task_id 和 page 不能为空。\n请提供任务ID和页面信息。"
                }), 400

            # 计费/额度：自定义模型服务商免费；订阅免费但有每日限额；平台 Key 按量扣费，失败退款
            charge_needed = False
            custom_provider = _get_custom_image_provider(user)
            if custom_provider:
                pass
            elif billing.is_subscribed(user):
                ok, err = billing.check_subscription_daily_quota(user, 1)
                if not ok:
                    return jsonify({"success": False, "error": err}), 402
                billing.consume_subscription_quota(user.id, 1)
            else:
                charge_needed = True
                ok, err, _ = billing.charge_for_images(
                    user.id, 1, f"Retry image (Task {task_id}, page {page.get('index')})"
                )
                if not ok:
                    return jsonify({"success": False, "error": err}), 402

            logger.info(f"🔄 重试生成图片: task={task_id}, page={page.get('index')}")
            image_service = _pick_image_service(user)
            result = image_service.retry_single_image(task_id, page, use_reference)

            if result["success"]:
                logger.info(f"✅ 图片重试成功: {result.get('image_url')}")
            else:
                logger.error(f"❌ 图片重试失败: {result.get('error')}")
                if charge_needed:
                    billing.refund_images(user.id, 1, f"Refund failed retry (Task {task_id}, page {page.get('index')})")

            return jsonify(result), 200 if result["success"] else 500

        except Exception as e:
            log_error('/retry', e)
            error_msg = str(e)
            return jsonify({
                "success": False,
                "error": f"重试图片生成失败。\n错误详情: {error_msg}"
            }), 500

    @image_bp.route('/retry-failed', methods=['POST'])
    @jwt_required()
    def retry_failed_images():
        """
        批量重试失败的图片（SSE 流式返回）

        计费：使用平台 Key 且未订阅时按 0.4 元/张预扣费，结束后按失败张数退款

        请求体：
        - task_id: 任务 ID（必填）
        - pages: 要重试的页面列表（必填）

        返回：
        SSE 事件流
        """
        try:
            user_id = int(get_jwt_identity())
            user = User.query.get(user_id)
            if not user:
                return jsonify({"success": False, "error": "User not found"}), 404

            data = request.get_json()
            task_id = data.get('task_id')
            pages = data.get('pages')

            log_request('/retry-failed', {
                'task_id': task_id,
                'pages_count': len(pages) if pages else 0,
                'user_id': user.id
            })

            if not task_id or not pages:
                logger.warning("批量重试请求缺少必要参数")
                return jsonify({
                    "success": False,
                    "error": "参数错误：task_id 和 pages 不能为空。\n请提供任务ID和要重试的页面列表。"
                }), 400

            # 计费/额度：自定义模型服务商免费；订阅免费但有每日限额；平台 Key 按量预扣，未完成退款
            charge_needed = False
            subscribed_consumed = False
            if _get_custom_image_provider(user):
                pass
            elif billing.is_subscribed(user):
                ok, err = billing.check_subscription_daily_quota(user, len(pages))
                if not ok:
                    return jsonify({"success": False, "error": err}), 402
                billing.consume_subscription_quota(user.id, len(pages))
                subscribed_consumed = True
            else:
                charge_needed = True
                ok, err, _ = billing.charge_for_images(
                    user.id, len(pages), f"Retry {len(pages)} failed images (Task {task_id})"
                )
                if not ok:
                    return jsonify({"success": False, "error": err}), 402

            charged_count = len(pages)
            logger.info(f"🔄 批量重试失败图片: task={task_id}, 共 {charged_count} 页")
            image_service = _pick_image_service(user)

            def generate():
                """SSE 事件生成器（流结束后按未完成张数退款，含中断未尝试的页）"""
                succeeded_count = 0
                try:
                    for event in image_service.retry_failed_images(task_id, pages):
                        event_type = event["event"]
                        event_data = event["data"]

                        if event_type == 'complete':
                            succeeded_count += 1

                        yield f"event: {event_type}\n"
                        yield f"data: {json.dumps(event_data, ensure_ascii=False)}\n\n"
                finally:
                    not_completed = charged_count - succeeded_count
                    if not_completed > 0:
                        try:
                            if charge_needed:
                                billing.refund_images(
                                    user.id, not_completed,
                                    f"Refund {not_completed} incomplete retries (Task {task_id})"
                                )
                            elif subscribed_consumed:
                                billing.refund_subscription_quota(user.id, not_completed)
                        except Exception:
                            logger.exception("退款执行失败")

            return Response(
                stream_with_context(generate()),
                mimetype='text/event-stream',
                headers={
                    'Cache-Control': 'no-cache',
                    'X-Accel-Buffering': 'no',
                }
            )

        except Exception as e:
            log_error('/retry-failed', e)
            error_msg = str(e)
            return jsonify({
                "success": False,
                "error": f"批量重试失败。\n错误详情: {error_msg}"
            }), 500

    @image_bp.route('/regenerate', methods=['POST'])
    @jwt_required()
    def regenerate_image():
        """
        重新生成图片（即使成功的也可以重新生成）

        计费：使用平台 Key 且未订阅时扣 0.4 元/张，失败自动退款

        请求体：
        - task_id: 任务 ID（必填）
        - page: 页面信息（必填）
        - use_reference: 是否使用参考图（默认 true）
        - full_outline: 完整大纲文本（用于上下文）
        - user_topic: 用户原始输入主题

        返回：
        - success: 是否成功
        - image_url: 新图片 URL
        """
        try:
            user_id = int(get_jwt_identity())
            user = User.query.get(user_id)
            if not user:
                return jsonify({"success": False, "error": "User not found"}), 404

            data = request.get_json()
            task_id = data.get('task_id')
            page = data.get('page')
            use_reference = data.get('use_reference', True)
            full_outline = data.get('full_outline', '')
            user_topic = data.get('user_topic', '')

            log_request('/regenerate', {
                'task_id': task_id,
                'page_index': page.get('index') if page else None,
                'user_id': user.id
            })

            if not task_id or not page:
                logger.warning("重新生成请求缺少必要参数")
                return jsonify({
                    "success": False,
                    "error": "参数错误：task_id 和 page 不能为空。\n请提供任务ID和页面信息。"
                }), 400

            # 计费/额度：自定义模型服务商免费；订阅免费但有每日限额；平台 Key 按量扣费，失败退款
            charge_needed = False
            if _get_custom_image_provider(user):
                pass
            elif billing.is_subscribed(user):
                ok, err = billing.check_subscription_daily_quota(user, 1)
                if not ok:
                    return jsonify({"success": False, "error": err}), 402
                billing.consume_subscription_quota(user.id, 1)
            else:
                charge_needed = True
                ok, err, _ = billing.charge_for_images(
                    user.id, 1, f"Regenerate image (Task {task_id}, page {page.get('index')})"
                )
                if not ok:
                    return jsonify({"success": False, "error": err}), 402

            logger.info(f"🔄 重新生成图片: task={task_id}, page={page.get('index')}")
            image_service = _pick_image_service(user)
            result = image_service.regenerate_image(
                task_id, page, use_reference,
                full_outline=full_outline,
                user_topic=user_topic
            )

            if result["success"]:
                logger.info(f"✅ 图片重新生成成功: {result.get('image_url')}")
            else:
                logger.error(f"❌ 图片重新生成失败: {result.get('error')}")
                if charge_needed:
                    billing.refund_images(user.id, 1, f"Refund failed regeneration (Task {task_id}, page {page.get('index')})")

            return jsonify(result), 200 if result["success"] else 500

        except Exception as e:
            log_error('/regenerate', e)
            error_msg = str(e)
            return jsonify({
                "success": False,
                "error": f"重新生成图片失败。\n错误详情: {error_msg}"
            }), 500

    # ==================== 任务状态 ====================

    @image_bp.route('/task/<task_id>', methods=['GET'])
    def get_task_state(task_id):
        """
        获取任务状态

        路径参数：
        - task_id: 任务 ID

        返回：
        - success: 是否成功
        - state: 任务状态
          - generated: 已生成的图片
          - failed: 失败的图片
          - has_cover: 是否有封面图
        """
        try:
            image_service = get_image_service()
            state = image_service.get_task_state(task_id)

            if state is None:
                return jsonify({
                    "success": False,
                    "error": f"任务不存在：{task_id}\n可能原因：\n1. 任务ID错误\n2. 任务已过期或被清理\n3. 服务重启导致状态丢失"
                }), 404

            # 不返回封面图片数据（太大）
            safe_state = {
                "generated": state.get("generated", {}),
                "failed": state.get("failed", {}),
                "has_cover": state.get("cover_image") is not None
            }

            return jsonify({
                "success": True,
                "state": safe_state
            }), 200

        except Exception as e:
            error_msg = str(e)
            return jsonify({
                "success": False,
                "error": f"获取任务状态失败。\n错误详情: {error_msg}"
            }), 500

    # ==================== 健康检查 ====================

    @image_bp.route('/health', methods=['GET'])
    def health_check():
        """
        健康检查接口

        返回：
        - success: 服务是否正常
        - message: 状态消息
        """
        return jsonify({
            "success": True,
            "message": "服务正常运行"
        }), 200

    return image_bp


# ==================== 辅助函数 ====================

def _parse_base64_images(images_base64: list) -> list:
    """
    解析 base64 编码的图片列表

    Args:
        images_base64: base64 编码的图片字符串列表

    Returns:
        list: 解码后的图片二进制数据列表
    """
    if not images_base64:
        return []

    images = []
    for img_b64 in images_base64:
        # 移除可能的 data URL 前缀（如 data:image/png;base64,）
        if ',' in img_b64:
            img_b64 = img_b64.split(',')[1]
        images.append(base64.b64decode(img_b64))

    return images
