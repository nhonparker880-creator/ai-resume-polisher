# -*- coding: utf-8 -*-
"""
AI 简历润色工具 —— Flask 后端（含注册/登录/会话权限）

功能：
1. 首页介绍页 → 登录后才能进入简历润色页面
2. 注册 / 登录 / 退出，账号密码存 SQLite，密码用 werkzeug 哈希后入库
3. Flask-Session 保存登录状态，不点退出就一直有效，关掉浏览器需重新登录
4. 简历润色接口：纯文字走 step3p5-flash，带图片走 Qwen3VL-8B 识别+润色
   接口返回固定唯一 id，后端同时生成一份可下载的简历图片

启动： python homeworkAIjianli.py
"""

import base64
import datetime
import io
import os
import sqlite3
import uuid
from functools import wraps
from urllib.parse import urlparse

from dotenv import load_dotenv
from flask import (Flask, jsonify, redirect, render_template, request, session,
                   url_for)
from flask_session import Session
from openai import OpenAI
from PIL import Image, ImageDraw, ImageFont
from werkzeug.security import check_password_hash, generate_password_hash

from tools import call_tool

# ======================= 一、基础配置 =======================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# 密钥、接口地址、会话密钥全部从 .env 读取，代码里不出现任何明文密钥
load_dotenv(os.path.join(BASE_DIR, ".env"))

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY") or ""
if not app.config["SECRET_KEY"]:
    raise RuntimeError("缺少 SECRET_KEY，请在 .env 中配置后重启")

# 单次请求体上限 16MB，防止超大文件把内存打满
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024

DATA_DIR = os.path.join(BASE_DIR, "data")
SESSION_DIR = os.path.join(DATA_DIR, "sessions")
DB_PATH = os.path.join(DATA_DIR, "app.db")
os.makedirs(SESSION_DIR, exist_ok=True)

# Flask-Session：会话数据存在服务端文件里，浏览器只拿到签名后的 session id
app.config.update(
    SESSION_TYPE="filesystem",
    SESSION_FILE_DIR=SESSION_DIR,
    SESSION_PERMANENT=False,          # 默认不永久登录：关掉浏览器即失效
    SESSION_USE_SIGNER=True,          # 对 session id 签名，防止被伪造
    SESSION_COOKIE_HTTPONLY=True,     # 前端 JS 读不到 cookie
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=datetime.timedelta(hours=12),
)
Session(app)

# 校内大模型客户端：渠道调用统一收口在 tools/channels.py，这里不再直接发起模型请求
client = OpenAI(
    api_key=os.getenv("API_KEY"),
    base_url=os.getenv("BASE_URL"),
    timeout=90,
)

# 模型分工：纯文本用纯文本模型，带图片时用视觉模型
MODEL_TEXT = "step3p5-flash"
MODEL_VISION = "Qwen3VL-8B"

MAX_IMAGE_BYTES = 10 * 1024 * 1024
# 只做格式识别，用于拼正确的 data URL，不改图、不压缩、不加滤镜
MIME_BY_FORMAT = {
    "PNG": "image/png",
    "JPEG": "image/jpeg",
    "WEBP": "image/webp",
    "BMP": "image/bmp",
    "GIF": "image/gif",
    "TIFF": "image/tiff",
}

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


# ======================= 二、数据库（只存账号） =======================

def get_db():
    """每次请求新建一条连接，用完即关，避免跨线程复用。"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """建表：id 自增、username 唯一、password_hash 哈希密码、create_time 创建时间。"""
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                username      TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                create_time   TEXT NOT NULL
            )
            """
        )


init_db()


# ======================= 三、权限装饰器 =======================

def login_required_api(view):
    """接口用：没有登录会话就直接返回 JSON 错误，不跳转（前端据此跳登录页）。"""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return jsonify({
                "id": "",
                "code": 401,
                "msg": "登录状态已失效，请重新登录",
                "redirect": "/login",
            }), 401
        return view(*args, **kwargs)
    return wrapper


def login_required_page(view):
    """页面用：没有登录会话就跳转登录页，并记住原本要去的地址。"""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapper


def safe_next(target):
    """只允许站内相对路径，避免开放重定向（跳到外部恶意站点）。"""
    if not target:
        return None
    parsed = urlparse(target)
    if parsed.scheme or parsed.netloc:
        return None
    if not target.startswith("/") or target.startswith("//"):
        return None
    return target


# ======================= 四、页面路由 =======================

@app.route("/")
def index():
    """首页：文字介绍 + 进入按钮，不依赖图片装饰。"""
    return render_template(
        "index.html",
        username=session.get("username"),
    )


@app.route("/register", methods=["GET", "POST"])
def register():
    """注册：账号为空/密码为空/账号重复分别给提示，成功后跳登录页。"""
    if request.method == "GET":
        return render_template("register.html")

    username = (request.form.get("username") or "").strip()
    password = (request.form.get("password") or "").strip()

    # 空值与长度校验
    if not username:
        return render_template("register.html", error="账号不能为空", username=username), 400
    if not password:
        return render_template("register.html", error="密码不能为空", username=username), 400
    if len(username) < 2 or len(username) > 20:
        return render_template("register.html", error="账号长度需为 2-20 个字符", username=username), 400
    if len(password) < 6:
        return render_template("register.html", error="密码至少 6 位", username=username), 400

    try:
        with get_db() as conn:
            conn.execute(
                "INSERT INTO users (username, password_hash, create_time) VALUES (?, ?, ?)",
                (
                    username,
                    generate_password_hash(password),  # 明文密码不落库
                    datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                ),
            )
    except sqlite3.IntegrityError:
        # username 建了 UNIQUE 约束，重复插入会触发这里
        return render_template("register.html", error="该账号已被注册，请换一个", username=username), 409

    return redirect(url_for("login", registered="1"))


@app.route("/login", methods=["GET", "POST"])
def login():
    """登录：查库比对哈希，成功写 session，失败提示"账号或密码错误"。"""
    next_url = safe_next(request.values.get("next"))

    if request.method == "GET":
        return render_template(
            "login.html",
            next_url=next_url or "",
            registered=request.args.get("registered") == "1",
        )

    username = (request.form.get("username") or "").strip()
    password = (request.form.get("password") or "").strip()

    if not username or not password:
        return render_template("login.html", error="账号和密码都不能为空", username=username, next_url=next_url or ""), 400

    with get_db() as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()

    if row is None or not check_password_hash(row["password_hash"], password):
        # 账号不存在和密码错误给同一句提示，不泄露账号是否存在
        return render_template("login.html", error="账号或密码错误", username=username, next_url=next_url or ""), 401

    session.clear()
    session["user_id"] = row["id"]
    session["username"] = row["username"]
    return redirect(next_url or url_for("resume_page"))


@app.route("/logout")
def logout():
    """退出登录：清空 session，回到登录页。"""
    session.clear()
    return redirect(url_for("login"))


@app.route("/resume")
@login_required_page
def resume_page():
    """简历上传与对比页面，必须登录后访问。"""
    return render_template("resume.html", username=session.get("username"))


# ======================= 五、简历润色接口 =======================

def inspect_image(file_storage):
    """校验图片并返回原始字节 + 正确的 MIME，不缩放、不压缩、不加滤镜。"""
    raw = file_storage.read()
    if not raw:
        raise ValueError("上传的图片是空文件，请重新选择")
    if len(raw) > MAX_IMAGE_BYTES:
        raise ValueError("图片超过 10MB，请换一张小一点的图片")
    try:
        with Image.open(io.BytesIO(raw)) as im:
            fmt = im.format
            im.verify()
    except Exception:
        raise ValueError("无法解析这个文件，请上传 JPG / PNG / BMP / WEBP 格式的简历图片")
    return raw, MIME_BY_FORMAT.get(fmt or "", "image/jpeg")


def split_sections(raw):
    """把视觉模型返回的【识别原文】【润色简历】两段拆开。"""
    if "【识别原文】" in raw and "【润色简历】" in raw:
        before, _, after = raw.partition("【润色简历】")
        return before.replace("【识别原文】", "").strip(), after.strip()
    return "", raw.strip()


def load_font(size, bold=False):
    """按顺序尝试系统中文字体，找不到就退回 Pillow 内置字体。"""
    candidates = (["msyhbd.ttc", "msyh.ttc", "simhei.ttf", "simsun.ttc"] if bold
                  else ["msyh.ttc", "simhei.ttf", "simsun.ttc", "msyhbd.ttc"])
    for name in candidates:
        path = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", name)
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def wrap_text(draw, text, font, max_width):
    """按像素宽度对中文逐字折行。"""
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


def render_resume_image(text, note=""):
    """把润色结果排版成一张简历 PNG。

    校内接口目前没有生图模型，所以图片成果由后端排版生成；
    如果以后开放生图能力，把这里换成调用生图接口即可，前端不用改。
    """
    width, margin, body_size, line_h = 1240, 100, 30, 52
    body_font = load_font(body_size)
    title_font = load_font(44, bold=True)
    note_font = load_font(20)

    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    lines = wrap_text(probe, text, body_font, width - 2 * margin)

    title_y = 78
    body_top = title_y + 130
    height = max(1000, body_top + len(lines) * line_h + 120)

    img = Image.new("RGB", (width, height), "#ffffff")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, width, 14], fill="#2266dd")
    d.text((margin, title_y), "AI 润色简历", font=title_font, fill="#141414")
    d.line([margin, title_y + 92, width - margin, title_y + 92], fill="#d2d7e1", width=2)

    y = body_top
    for ln in lines:
        d.text((margin, y), ln, font=body_font, fill="#232323")
        y += line_h
    if note:
        d.text((margin, height - 80), note, font=note_font, fill="#8c8c8c")

    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


def json_error(task_id, code, msg):
    """统一的非成功返回结构，字段名与成功返回保持一致。"""
    return jsonify({
        "id": task_id,
        "code": code,
        "msg": msg,
        "input_type": "",
        "original": "",
        "text_result": "",
        "image_result": "",
    }), code


@app.route("/api/resume/upload", methods=["POST"])
@login_required_api
def api_resume_upload():
    """提交简历（文字 / 图片 / 图文），返回带唯一 id 的 JSON。"""
    task_id = str(uuid.uuid4())

    resume_text = (request.form.get("resume_text") or "").strip()
    img_file = request.files.get("resume_image")
    has_image = img_file is not None and (img_file.filename or "") != ""

    # 后端二次空输入校验，防止绕过前端直接提交
    if not resume_text and not has_image:
        return json_error(task_id, 400, "未输入任何内容，请填写简历文字或者上传简历图片")

    img_bytes, img_mime = b"", ""
    if has_image:
        try:
            img_bytes, img_mime = inspect_image(img_file)
        except ValueError as e:
            return json_error(task_id, 400, str(e))

    # 按输入类型选择模型并组装消息
    if img_bytes:
        b64 = base64.b64encode(img_bytes).decode("utf-8")
        parts = []
        if resume_text:
            parts.append({"type": "text", "text": f"用户补充的简历文字：\n{resume_text}"})
        parts.append({"type": "image_url", "image_url": {"url": f"data:{img_mime};base64,{b64}"}})
        messages = [
            {"role": "system", "content": IMAGE_SYSTEM_PROMPT},
            {"role": "user", "content": parts},
        ]
        model = MODEL_VISION
    else:
        messages = [
            {"role": "system", "content": TEXT_SYSTEM_PROMPT},
            {"role": "user", "content": f"下面是需要润色的简历内容：\n{resume_text}"},
        ]
        model = MODEL_TEXT

    # 调用校内模型，异常统一转成友好提示，不把原生报错抛给前端
    try:
        # 两个渠道都走 tools/channels.py 收口，接口层不直接持有模型客户端
        from tools import channels
        if img_bytes:
            raw = channels.polish_image(parts)
        else:
            # 文字润色走登记工具 resume.polish_text，由工具层统一收口日志与错误类型
            env = call_tool("resume.polish_text", {"resume_text": resume_text}, caller="web")
            if env["status"] != "ok":
                app.logger.warning("文字润色工具返回 %s %s", env["error_type"], env["msg"])
                return json_error(task_id, 502, "AI服务暂时不可用，请稍后再试")
            raw = env["data"].get("text_result", "")
    except Exception as e:
        app.logger.exception("调用模型失败: %s", e)
        return json_error(task_id, 502, "AI服务暂时不可用，请稍后再试")

    if not raw:
        return json_error(task_id, 500, "模型没有返回有效内容，请重试或换一张更清晰的图片")

    recognized, polished = split_sections(raw) if img_bytes else ("", raw)
    if not polished:
        return json_error(task_id, 500, "模型没有返回有效润色结果，请重试")

    # 原始简历：图片场景优先用模型识别出的原文，其次用用户手填文字
    if img_bytes:
        original = recognized or resume_text
    else:
        original = resume_text

    input_type = "text+image" if (img_bytes and resume_text) else ("image" if img_bytes else "text")

    # 图片成果：后端排版生成，失败不影响文字结果返回
    image_data_url = ""
    try:
        note = "AI 简历润色工具生成 · " + datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        png = render_resume_image(polished, note)
        image_data_url = "data:image/png;base64," + base64.b64encode(png).decode("utf-8")
    except Exception as e:
        app.logger.exception("生成简历图片失败: %s", e)

    msg = "图片简历识别并润色成功" if img_bytes else "简历润色成功"
    return jsonify({
        "id": task_id,
        "code": 200,
        "msg": msg,
        "input_type": input_type,
        "model": model,
        "original": original,
        "text_result": polished,
        "image_result": image_data_url,
    })


@app.errorhandler(413)
def too_large(_e):
    """请求体超限时的友好提示。"""
    return json_error("", 413, "上传内容超过 16MB，请换一张小一点的图片")


@app.route("/api/material", methods=["GET"])
@login_required_api
def api_read_material():
    """只读本组材料：通过登记工具 files.read_material 读取 docs/ 下的 md/txt。

    入参 query：rel_path（相对仓库根）。越权路径、密钥文件、非白名单后缀由工具层拒绝。
    """
    rel_path = (request.args.get("rel_path") or "").strip()
    if not rel_path:
        return json_error(str(uuid.uuid4()), 400, "缺少材料路径 rel_path")
    env = call_tool("files.read_material", {"rel_path": rel_path}, caller="web")
    if env["status"] == "ok":
        return jsonify({
            "id": env["task_id"],
            "code": 200,
            "msg": env["msg"],
            "rel_path": env["data"]["rel_path"],
            "chars": env["data"]["chars"],
            "content": env["data"]["content"],
        })
    # json_error 内部已带上 HTTP 状态码，这里不能再包一层元组，否则 Flask 会报 TypeError
    return json_error(env["task_id"], env["code"], env["msg"])


if __name__ == "__main__":
    # 开发阶段开启 debug，正式部署请换成生产服务器
    app.run(host="127.0.0.1", port=5000, debug=True)
