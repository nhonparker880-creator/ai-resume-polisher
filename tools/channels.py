# -*- coding: utf-8 -*-
"""AIGC 生成渠道：本组立项登记的两个模型。

- 纯文字：step3p5-flash
- 带图片：Qwen3VL-8B（本工具层暂只封装文字渠道，视觉渠道待第 6 次接入）

地址与密钥只从仓库根的 .env 读取，和 homeworkAIjianli.py 用同一套配置；
密钥不打印、不进日志、不出现在任何返回字段里。
"""

import os
from pathlib import Path

from dotenv import load_dotenv

from .errors import Downstream

ROOT = Path(__file__).resolve().parent.parent

TEXT_MODEL = "step3p5-flash"
VISION_MODEL = "Qwen3VL-8B"

TEXT_SYSTEM_PROMPT = (
    "你是专业简历润色助手。对用户提供的简历文字进行优化润色，语言精炼，突出个人优势，"
    "保留原有事实信息，不得编造经历。直接输出润色后的简历正文，不要加解释性说明。"
)

IMAGE_SYSTEM_PROMPT = (
    "你是专业简历识别与润色助手。先逐字识别用户图片里的简历文字，再对其进行润色优化，"
    "语言精炼，突出个人优势，保留原有事实信息，不得编造经历。\n"
    "必须严格按下面格式输出，不要添加任何额外说明：\n"
    "【识别原文】\n<从图片中识别出的原始文字>\n"
    "【润色简历】\n<润色后的简历正文>"
)


def _client():
    """惰性创建模型客户端；缺配置时直接按下游不可用处理。"""
    load_dotenv(ROOT / ".env")
    base_url = os.getenv("BASE_URL")
    api_key = os.getenv("API_KEY")
    if not base_url or not api_key:
        raise Downstream("模型渠道未配置，请联系管理员检查 .env")
    from openai import OpenAI
    return OpenAI(api_key=api_key, base_url=base_url, timeout=20)


def polish_text(text):
    """调用登记过的文字渠道，返回润色稿；任何异常都收敛成 E_DOWNSTREAM。"""
    try:
        resp = _client().chat.completions.create(
            model=TEXT_MODEL,
            messages=[
                {"role": "system", "content": TEXT_SYSTEM_PROMPT},
                {"role": "user", "content": f"下面是需要润色的简历内容：\n{text}"},
            ],
        )
        content = (resp.choices[0].message.content or "").strip() if resp.choices else ""
    except Downstream:
        raise
    except Exception as e:  # 超时、连不上、下游 5xx 都走这里
        raise Downstream(f"模型渠道不可用：{type(e).__name__}")

    if not content:
        raise Downstream("模型没有返回有效内容")
    return content


def polish_image(parts):
    """调用登记过的视觉渠道：parts 为多模态消息段，返回模型原始文本。

    parts 形如 [{"type": "text", "text": ...}, {"type": "image_url", "image_url": {...}}]，
    由接口层组装；本函数只负责把请求送到校内视觉模型并收敛异常。
    """
    messages = [
        {"role": "system", "content": IMAGE_SYSTEM_PROMPT},
        {"role": "user", "content": parts},
    ]
    try:
        resp = _client().chat.completions.create(
            model=VISION_MODEL,
            messages=messages,
        )
        content = (resp.choices[0].message.content or "").strip() if resp.choices else ""
    except Downstream:
        raise
    except Exception as e:
        raise Downstream(f"模型渠道不可用：{type(e).__name__}")

    if not content:
        raise Downstream("模型没有返回有效内容")
    return content