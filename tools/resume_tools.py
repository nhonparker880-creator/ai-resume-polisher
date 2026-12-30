# -*- coding: utf-8 -*-
"""三个工具的实现：润色文字、排版出图、只读本组材料。

每个函数签名统一为 fn(params, channel=None)，只返回 data 部分；
task_id、code、日志由 tools/registry.py 统一处理。
"""

import io
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import channels
from .errors import BadParams, DeniedPath, DeniedSecret, Downstream, OutOfRange

ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = (ROOT / "docs").resolve()
CARD_DIR = ROOT / "data" / "cards"

# 文字润色：5–4000 字符（约定第 5.1 节）
POLISH_MIN, POLISH_MAX = 5, 4000
# 排版出图：1–2000 字符，note ≤ 60 字符（约定第 5.2 节）
CARD_MIN, CARD_MAX, NOTE_MAX = 1, 2000, 60
# 只读材料：只允许 docs/ 下这两种后缀（约定第 5.3 节）
MATERIAL_SUFFIX = {".md", ".txt"}

CARD_WIDTH = 1240


# ------------------------- 参数校验小工具 -------------------------

def _only_keys(params, allowed):
    """多传未登记字段直接拒绝，防止调用方以为传了就会生效。"""
    extra = set(params) - set(allowed)
    if extra:
        raise BadParams(f"存在未登记的参数字段：{'、'.join(sorted(extra))}")


def _require_str(params, name):
    value = params.get(name)
    if not isinstance(value, str):
        raise BadParams(f"参数 {name} 必须是字符串")
    return value


# ------------------------- 工具 1：润色文字 -------------------------

def polish_text(params, channel=None, task_id=""):
    """把简历文字润色成规范表述，走登记过的 step3p5-flash 渠道。"""
    _only_keys(params, ("resume_text",))
    text = _require_str(params, "resume_text").strip()

    if len(text) < POLISH_MIN or len(text) > POLISH_MAX:
        raise OutOfRange(
            f"简历文字需为 {POLISH_MIN}–{POLISH_MAX} 字符，当前 {len(text)} 字符"
        )

    # channel 可注入：测试用假渠道，线上用 channels.polish_text
    call = channel or channels.polish_text
    polished = (call(text) or "").strip()
    if not polished:
        raise Downstream("模型没有返回有效内容")

    return {
        "model": channels.TEXT_MODEL,
        "original": text,
        "text_result": polished,
    }


# ------------------------- 工具 2：排版出图 -------------------------

def _load_font(size, bold=False):
    """按顺序找系统中文字体，找不到退回 Pillow 内置字体。"""
    candidates = (["msyhbd.ttc", "msyh.ttc", "simhei.ttf", "simsun.ttc"] if bold
                  else ["msyh.ttc", "simhei.ttf", "simsun.ttc", "msyhbd.ttc"])
    for name in candidates:
        path = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", name)
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


def _wrap(draw, text, font, max_width):
    """按像素宽度逐字折行，中文按字、英文按字符统一处理。"""
    lines = []
    for para in text.split("\n"):
        para = para.replace("**", "").replace("\t", "    ").rstrip()
        if not para:
            lines.append("")
            continue
        cur = ""
        for ch in para:
            if draw.textlength(cur + ch, font=font) <= max_width:
                cur += ch
            else:
                lines.append(cur)
                cur = ch
        lines.append(cur)
    return lines


def render_card(params, channel=None, task_id=""):
    """把润色稿排版成一张 1240 宽的 PNG，落盘到 data/cards/。"""
    _only_keys(params, ("text", "note"))
    text = _require_str(params, "text").strip()
    note = params.get("note", "")
    if not isinstance(note, str):
        raise BadParams("参数 note 必须是字符串")

    if len(text) < CARD_MIN or len(text) > CARD_MAX:
        raise OutOfRange(f"正文需为 {CARD_MIN}–{CARD_MAX} 字符，当前 {len(text)} 字符")
    if len(note) > NOTE_MAX:
        raise OutOfRange(f"note 不能超过 {NOTE_MAX} 字符，当前 {len(note)} 字符")

    margin, body_size, line_h = 100, 30, 52
    body_font = _load_font(body_size)
    title_font = _load_font(44, bold=True)
    note_font = _load_font(20)

    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    lines = _wrap(probe, text, body_font, CARD_WIDTH - 2 * margin)

    title_y = 78
    body_top = title_y + 130
    height = max(1000, body_top + len(lines) * line_h + 120)

    img = Image.new("RGB", (CARD_WIDTH, height), "#ffffff")
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, CARD_WIDTH, 14], fill="#2266dd")
    draw.text((margin, title_y), "AI 润色简历", font=title_font, fill="#141414")
    draw.line([margin, title_y + 92, CARD_WIDTH - margin, title_y + 92], fill="#d2d7e1", width=2)

    y = body_top
    for ln in lines:
        draw.text((margin, y), ln, font=body_font, fill="#232323")
        y += line_h
    if note:
        draw.text((margin, height - 80), note, font=note_font, fill="#8c8c8c")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    png = buf.getvalue()

    CARD_DIR.mkdir(parents=True, exist_ok=True)
    name = f"resume_{(task_id or 'card')[:8]}.png"
    target = CARD_DIR / name
    target.write_bytes(png)

    return {
        "image_path": target.relative_to(ROOT).as_posix(),
        "width": CARD_WIDTH,
        "height": height,
        "bytes": len(png),
    }


# ------------------------- 工具 3：只读本组材料 -------------------------

def read_material(params, channel=None, task_id=""):
    """只读 docs/ 下的 md/txt；密钥文件、账号库、项目外路径一律拒绝。"""
    _only_keys(params, ("rel_path",))
    raw = _require_str(params, "rel_path").strip()
    if not raw:
        raise BadParams("参数 rel_path 不能为空")

    rel = raw.replace("\\", "/")
    parts = Path(rel).parts

    # 1) 密钥与账号数据：先按名字判定，保证 .env 报的是「越权读密钥」而不是「路径越界」
    name = Path(rel).name
    if name == ".env" or name.startswith(".env.") or name.endswith(".db"):
        raise DeniedSecret(f"拒绝读取 {name}：密钥与账号数据不通过工具层读取")
    if parts and parts[0] in ("data", ".git"):
        raise DeniedSecret(f"拒绝读取 {parts[0]}/ 目录：账号数据与版本库不对外提供")

    # 2) 路径形态：绝对路径、盘符、.. 一律越界
    if rel.startswith("/") or Path(rel).is_absolute() or ".." in parts:
        raise DeniedPath(f"拒绝访问 {raw}：只允许仓库内 docs/ 下的相对路径")

    # 3) 解析后必须落在 docs/ 内（软链接、大小写、混合分隔符都过这一关）
    target = (ROOT / rel).resolve()
    if not target.is_relative_to(DOCS_DIR):
        raise DeniedPath(f"拒绝访问 {raw}：只允许 docs/ 目录内的材料")

    # 4) 后缀白名单
    if target.suffix.lower() not in MATERIAL_SUFFIX:
        raise BadParams("只允许读取 .md / .txt 材料")
    if not target.is_file():
        raise BadParams(f"文件不存在：{raw}")

    try:
        content = target.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise BadParams("文件不是 UTF-8 文本，无法作为材料读取")

    return {
        "rel_path": target.relative_to(ROOT).as_posix(),
        "chars": len(content),
        "content": content,
    }