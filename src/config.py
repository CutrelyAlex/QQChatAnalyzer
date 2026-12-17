"""
配置管理模块 - 读取和验证环境变量
"""

import os
from dotenv import load_dotenv

# 加载 .env 文件
load_dotenv()


class Config:
    """应用配置类"""
    
    # Flask配置
    DEBUG = os.getenv('FLASK_DEBUG', 'False').lower() == 'true'
    HOST = os.getenv('FLASK_HOST', '127.0.0.1')
    PORT = int(os.getenv('FLASK_PORT', 5000))
    
    # AI配置 - OpenAI兼容API
    OPENAI_API_KEY = os.getenv('OPENAI_API_KEY', '')
    OPENAI_API_BASE = os.getenv('OPENAI_API_BASE', 'https://api.deepseek.com')
    OPENAI_MODEL = os.getenv('OPENAI_MODEL', 'deepseek-flash')
    OPENAI_REQUEST_TIMEOUT = int(os.getenv('OPENAI_REQUEST_TIMEOUT', 420))
    OPENAI_REASONING_EFFORT = os.getenv('OPENAI_REASONING_EFFORT', 'high').strip().lower()
    OPENAI_MODEL_CONTEXT_WINDOW = int(os.getenv('OPENAI_MODEL_CONTEXT_WINDOW', 1_000_000))
    
    # 数据处理配置
    MAX_FILE_SIZE_MB = int(os.getenv('MAX_FILE_SIZE_MB', 500))
    # 毫秒时间戳默认按本机时区展示，也可使用导出文件中的 UTC 时间。
    JSON_TIMESTAMP_MODE = os.getenv("CIYUN_JSON_TIMESTAMP_MODE", "utc_to_local").strip().lower()

    # AI总结配置
    DEFAULT_CONTEXT_BUDGET = int(os.getenv('DEFAULT_CONTEXT_BUDGET', 512_000))
    DEFAULT_OUTPUT_TOKENS = int(os.getenv('DEFAULT_OUTPUT_TOKENS', 65_536))
    AI_PROMPT_RESERVE_TOKENS = 5_000
    
    @classmethod
    def validate_config(cls):
        """验证配置的有效性"""
        issues = []
        
        # 检查AI API配置
        if not cls.OPENAI_API_KEY:
            issues.append("OPENAI_API_KEY 未配置，AI功能将不可用")
        
        if not cls.OPENAI_API_BASE:
            issues.append("OPENAI_API_BASE 未配置")
        
        if cls.OPENAI_REQUEST_TIMEOUT < 10:
            issues.append("OPENAI_REQUEST_TIMEOUT 过短 (<10s)，可能导致API请求超时")
        
        if cls.MAX_FILE_SIZE_MB < 1:
            issues.append("MAX_FILE_SIZE_MB 配置无效")
        
        if cls.DEFAULT_CONTEXT_BUDGET < 1000:
            issues.append("DEFAULT_CONTEXT_BUDGET 过小，可能导致聊天样本过短")

        if cls.DEFAULT_OUTPUT_TOKENS < 256:
            issues.append("DEFAULT_OUTPUT_TOKENS 过小，可能影响AI总结效果")

        if cls.OPENAI_MODEL_CONTEXT_WINDOW < 1000:
            issues.append("OPENAI_MODEL_CONTEXT_WINDOW 配置无效")

        if (cls.DEFAULT_CONTEXT_BUDGET + cls.AI_PROMPT_RESERVE_TOKENS + cls.DEFAULT_OUTPUT_TOKENS
                > cls.OPENAI_MODEL_CONTEXT_WINDOW):
            issues.append("聊天样本预算与输出上限超过模型上下文窗口")

        if not cls.OPENAI_REASONING_EFFORT:
            issues.append("OPENAI_REASONING_EFFORT 不能为空")
        
        return issues
    
    @classmethod
    def print_config_status(cls):
        """打印配置状态"""
        print("\n" + "="*50)
        print("应用配置状态")
        print("="*50)
        print(f"Flask: {cls.HOST}:{cls.PORT} (DEBUG={cls.DEBUG})")
        print(f"OpenAI API: {cls.OPENAI_API_BASE}")
        print(f"模型: {cls.OPENAI_MODEL}")
        print(f"API超时: {cls.OPENAI_REQUEST_TIMEOUT}s")
        print(f"推理强度: {cls.OPENAI_REASONING_EFFORT}")
        print(f"模型上下文窗口: {cls.OPENAI_MODEL_CONTEXT_WINDOW} tokens")
        print(f"最大文件: {cls.MAX_FILE_SIZE_MB}MB")
        print(f"聊天样本预算: {cls.DEFAULT_CONTEXT_BUDGET} tokens")
        print(f"提示词预留: {cls.AI_PROMPT_RESERVE_TOKENS} tokens")
        print(f"输出长度: {cls.DEFAULT_OUTPUT_TOKENS} tokens")
        print(f"JSON 时间戳模式: {cls.JSON_TIMESTAMP_MODE}")
        
        # 验证并显示问题
        issues = cls.validate_config()
        if issues:
            print("\n配置问题:")
            for issue in issues:
                print(f"   {issue}")
        else:
            print("\n配置全部有效")
        
        print("="*50 + "\n")


if __name__ == '__main__':
    Config.print_config_status()
