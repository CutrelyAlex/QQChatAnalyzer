import json
import logging
from datetime import datetime
from pathlib import Path
from time import perf_counter

from flask import Blueprint, jsonify, request

from src.config import Config
from src.services.ai_context import positive_int, prepare_ai_summary_context
from src.repositories.conversation_repository import get_conversation


logger = logging.getLogger(__name__)
bp = Blueprint("ai", __name__)
OK_CHECK_PROMPT = "只回复OK"


@bp.get("/api/ai/status")
def ai_status():
    return jsonify(
        success=True, available=bool(Config.OPENAI_API_KEY), model=Config.OPENAI_MODEL,
        defaults=dict(max_tokens=Config.DEFAULT_OUTPUT_TOKENS, context_budget=Config.DEFAULT_CONTEXT_BUDGET,
                      reasoning_effort=Config.OPENAI_REASONING_EFFORT,
                      model_context_window=Config.OPENAI_MODEL_CONTEXT_WINDOW,
                      prompt_reserve_tokens=Config.AI_PROMPT_RESERVE_TOKENS),
    )


@bp.post("/api/ai/verify")
def verify_ai_api():
    """以与总结请求相同的模型配置发送最小连通性验证。"""
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify(success=False, connected=False, error="请求参数无效"), 400
    try:
        max_tokens = positive_int(
            data.get("max_tokens"), default=Config.DEFAULT_OUTPUT_TOKENS, name="输出上限"
        )
        context_budget = positive_int(
            data.get("context_budget"), default=Config.DEFAULT_CONTEXT_BUDGET, name="聊天样本预算"
        )
    except ValueError as exc:
        return jsonify(success=False, connected=False, error=str(exc)), 400
    if (max_tokens + context_budget + Config.AI_PROMPT_RESERVE_TOKENS
            > Config.OPENAI_MODEL_CONTEXT_WINDOW):
        return jsonify(
            success=False,
            connected=False,
            error="聊天样本预算、提示词预留与输出上限超过模型上下文窗口",
        ), 400
    if not Config.OPENAI_API_KEY:
        return jsonify(success=False, connected=False,
                       error="AI服务未配置，请设置 OPENAI_API_KEY 环境变量"), 503

    from src.ai_summarizer import AISummarizer

    summarizer = AISummarizer(
        model=Config.OPENAI_MODEL,
        max_tokens=max_tokens,
        api_key=Config.OPENAI_API_KEY,
        base_url=Config.OPENAI_API_BASE,
        context_budget=context_budget,
        timeout=Config.OPENAI_REQUEST_TIMEOUT,
        reasoning_effort=Config.OPENAI_REASONING_EFFORT,
    )
    if not summarizer.is_available():
        return jsonify(success=False, connected=False,
                       error="AI客户端未能初始化，请检查依赖和服务配置"), 503

    started = perf_counter()
    try:
        stream = summarizer.client.chat.completions.create(
            model=summarizer.model,
            messages=[
                {"role": "system", "content": OK_CHECK_PROMPT},
                {"role": "user", "content": OK_CHECK_PROMPT},
            ],
            **summarizer.completion_options(),
            stream=True,
        )
        reply_parts = []
        for chunk in stream:
            if chunk.choices and chunk.choices[0].delta.content:
                reply_parts.append(chunk.choices[0].delta.content)
        reply = "".join(reply_parts).strip()
        return jsonify(
            success=True,
            connected=True,
            ok=reply == "OK",
            reply=reply[:200],
            model=summarizer.model,
            reasoning_effort=summarizer.reasoning_effort,
            elapsed_ms=round((perf_counter() - started) * 1000),
        )
    except Exception as exc:
        status_code = getattr(exc, "status_code", None)
        logger.warning(
            "AI API verification failed (%s, HTTP %s)",
            type(exc).__name__,
            status_code or "unknown",
        )
        detail = f"（HTTP {status_code}）" if status_code else ""
        return jsonify(
            success=False,
            connected=False,
            error=f"API请求失败 {type(exc).__name__}{detail}",
        ), 502


@bp.post("/api/ai/token-estimate")
def token_estimate():
    from src.services.token_estimator import estimate_messages

    data = request.get_json()
    if not isinstance(data, dict):
        raise ValueError("请提供文件名和预算")
    messages = get_conversation(data.get("filename")).messages
    estimate, strategy = estimate_messages(messages, data.get("max_tokens", Config.DEFAULT_CONTEXT_BUDGET))
    return jsonify(success=True, estimate=estimate, pruning_strategy=strategy)


@bp.post("/api/ai/summary")
def generate_summary():
    """生成AI总结 - 支持从缓存数据或实时分析"""
    try:
        data = request.get_json() or {}

        export_prompt_only = bool(data.get('export_prompt_only') or data.get('exportPromptOnly'))

        ctx = prepare_ai_summary_context(data)

        from src.ai_summarizer import AISummarizer

        summarizer = AISummarizer(
            model=Config.OPENAI_MODEL,
            max_tokens=ctx['max_tokens'],
            api_key=Config.OPENAI_API_KEY,
            base_url=Config.OPENAI_API_BASE,
            context_budget=ctx['context_budget'],
            timeout=int(Config.OPENAI_REQUEST_TIMEOUT),
            reasoning_effort=Config.OPENAI_REASONING_EFFORT,
        )

        prompts = summarizer.build_prompts(
            summary_type=ctx['summary_type'],
            stats=ctx['stats'],
            group_stats=ctx['group_stats'],
            network_stats=ctx['network_stats'],
            messages=ctx['messages'],
            qq=ctx['qq'],
            chat_sample=ctx['chat_sample'],
        )

        # 仅导出 prompt：用于 e2e 流程验证（不触发外部请求，不依赖 OPENAI_API_KEY）
        if export_prompt_only:
            export_dir = Path('exports') / 'ai_prompts'
            export_dir.mkdir(parents=True, exist_ok=True)

            ts = datetime.now().strftime('%Y%m%d_%H%M%S')
            safe_name = str(ctx.get('filename') or 'unknown').replace('\\', '_').replace('/', '_').replace(':', '_')
            out_path = export_dir / f"ai_prompt_{prompts.get('normalized_type','summary')}_{safe_name}_{ts}.json"

            payload = {
                'exported_at': datetime.now().isoformat(),
                'filename': ctx.get('filename'),
                'summary_type': prompts.get('normalized_type') or ctx.get('summary_type'),
                'model': summarizer.model,
                'reasoning_effort': summarizer.reasoning_effort,
                'max_tokens': ctx.get('max_tokens'),
                'context_budget': ctx.get('context_budget'),
                'messages': [
                    {"role": "system", "content": prompts.get('system_prompt', '')},
                    {"role": "user", "content": prompts.get('user_prompt', '')},
                ],
            }

            with open(out_path, 'w', encoding='utf-8') as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)

            return jsonify({
                'success': True,
                'export_prompt_only': True,
                'export_path': str(out_path).replace('\\', '/'),
                'normalized_type': payload['summary_type'],
                'model': payload['model'],
            })

        # 非导出模式：需要真实 OpenAI 调用
        if not Config.OPENAI_API_KEY or (not summarizer.is_available()):
            return jsonify({'success': False, 'error': 'AI服务未配置，请设置 OPENAI_API_KEY 环境变量'}), 503

        logger.info(
            f"Generating {prompts['normalized_type']} AI summary for {ctx.get('filename')} "
            f"(max_tokens={ctx['max_tokens']}, context_budget={ctx['context_budget']}, "
            f"reasoning_effort={summarizer.reasoning_effort})"
        )

        response = summarizer.client.chat.completions.create(
            model=summarizer.model,
            messages=[
                {"role": "system", "content": prompts['system_prompt']},
                {"role": "user", "content": prompts['user_prompt']},
            ],
            **summarizer.completion_options(),
        )

        summary = response.choices[0].message.content if response.choices else ''
        tokens_used = response.usage.total_tokens if getattr(response, 'usage', None) else 0

        return jsonify({
            'success': True,
            'summary': summary or '',
            'tokens_used': tokens_used,
            'model': summarizer.model,
            'reasoning_effort': summarizer.reasoning_effort,
            'error': ''
        })

    except ValueError as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'success': False, 'error': str(e)}), 404
    except PermissionError as e:
        return jsonify({'success': False, 'error': str(e)}), 403
    except Exception as e:
        logger.error(f"Error generating summary: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

@bp.post("/api/ai/summary/stream")
def generate_summary_stream():
    """流式生成AI总结 - 支持从缓存数据或实时分析"""
    from flask import Response, stream_with_context

    try:
        data = request.get_json() or {}
        if not Config.OPENAI_API_KEY:
            return jsonify({'success': False, 'error': 'AI服务未配置'}), 503

        ctx = prepare_ai_summary_context(data)
        from src.ai_summarizer import AISummarizer

        summarizer = AISummarizer(
            model=Config.OPENAI_MODEL,
            max_tokens=ctx['max_tokens'],
            api_key=Config.OPENAI_API_KEY,
            base_url=Config.OPENAI_API_BASE,
            context_budget=ctx['context_budget'],
            timeout=int(Config.OPENAI_REQUEST_TIMEOUT),
            reasoning_effort=Config.OPENAI_REASONING_EFFORT,
        )

        if not summarizer.is_available():
            return jsonify({'success': False, 'error': 'AI服务未配置'}), 503

        prompts = summarizer.build_prompts(
            summary_type=ctx['summary_type'],
            stats=ctx['stats'],
            group_stats=ctx['group_stats'],
            network_stats=ctx['network_stats'],
            messages=ctx['messages'],
            qq=ctx['qq'],
            chat_sample=ctx['chat_sample'],
        )

        def generate():
            try:
                yield f"data: {json.dumps({'type': 'start', 'model': summarizer.model, 'reasoning_effort': summarizer.reasoning_effort})}\n\n"

                stream = summarizer.client.chat.completions.create(
                    model=summarizer.model,
                    messages=[
                        {"role": "system", "content": prompts['system_prompt']},
                        {"role": "user", "content": prompts['user_prompt']},
                    ],
                    **summarizer.completion_options(),
                    stream=True,
                )

                total_content = ""
                for chunk in stream:
                    if chunk.choices and chunk.choices[0].delta.content:
                        content = chunk.choices[0].delta.content
                        total_content += content
                        yield f"data: {json.dumps({'type': 'content', 'content': content})}\n\n"

                yield f"data: {json.dumps({'type': 'done', 'total_length': len(total_content)})}\n\n"
            except Exception as e:
                logger.error(f"Stream error: {e}")
                yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"

        return Response(
            stream_with_context(generate()),
            mimetype='text/event-stream',
            headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'},
        )

    except ValueError as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'success': False, 'error': str(e)}), 404
    except PermissionError as e:
        return jsonify({'success': False, 'error': str(e)}), 403
    except Exception as e:
        logger.error(f"Error in stream setup: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
