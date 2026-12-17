import logging

from flask import jsonify, request

from src.web.services.conversation_loader import load_conversation_and_messages


logger = logging.getLogger(__name__)


def get_chat_examples():
    """获取包含某个热词的聊天记录示例（2-4条）"""
    try:
        word = request.args.get('word', '').strip()
        filename = request.args.get('file', '')
        qq = request.args.get('qq', '')

        limit = max(1, min(request.args.get('limit', 4, type=int), 50))
        offset = max(0, request.args.get('offset', 0, type=int))

        if not word or not filename:
            return jsonify({'success': False, 'error': '缺少必要参数'}), 400

        try:
            _, messages, _ = load_conversation_and_messages(filename)
        except FileNotFoundError:
            return jsonify({'success': False, 'error': '文件不存在'}), 404
        except ValueError as e:
            return jsonify({'success': False, 'error': str(e)}), 400

        examples = []
        matched = 0
        has_more = False
        for msg in messages:
            if qq and msg['qq'] != qq:
                continue
            content = msg['content'].strip()
            if word not in content:
                continue
            matched += 1
            if matched <= offset:
                continue
            # 只有下一条也匹配时，才显示“更多示例”。
            if len(examples) == limit:
                has_more = True
                break
            examples.append({
                'timestamp': msg['time'],
                'sender': msg['sender'],
                'qq': msg['qq'],
                'content': content,
            })

        return jsonify({
            'success': True,
            'word': word,
            'examples': examples,
            'offset': offset,
            'limit': limit,
            'next_offset': offset + len(examples),
            'has_more': has_more,
        })
    except Exception as e:
        logger.error(f"Error getting chat examples: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
