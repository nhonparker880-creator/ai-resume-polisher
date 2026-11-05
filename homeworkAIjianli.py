# from flask import Flask, render_template, request, jsonify
# from openai import OpenAI
# import base64
# app = Flask(__name__)#创建一个flask(服务器)，通过@app联系在一起，所以下面是@app.route
#
# @app.route('/')#将下面函数绑定到’/‘根路径上，也就是入口，进入地址就运行函数返还html
# def index():
#     return render_template("index.html")#返还html
#
#
# # 图片上传 + AI处理接口
# @app.route("/upload_image", methods=["POST"])  #当用户上传图片后，浏览器发送POST触发下面函数
# def upload_image():
#     # 1.接收前端上传的图片
#     if "img_file" not in request.files:#如果前端没有通过formData.append("img_file", file)传输img_file文件夹
#         return jsonify({"result": "没有收到图片！"})
#     img = request.files["img_file"]#简化img_file的名称
#     if img.filename == "":#如果上传文件夹为空就返还下面内容
#         return jsonify({"result": "文件为空"})
#
#     # 2. 把图片二进制，转发给AI接口（这里填你的AI端口地址）
#     ai_url = "http://这里填你的AI地址:端口/ocr_and_polish"#链接学校AI
#
#     # 把图片传给AI，和AI约好的file表单字段名
#     files = {"file": (img.filename, img.stream, img.content_type)}#图片原本文件名，图片二进制内容，文件类型
#     resp = requests.post(ai_url, files=files)#发给AI
#
#     # 3.拿到AI返回的润色结果
#     ai_data = resp.json()#json转换成PYTHON字典
#     polish_text = ai_data.get("result", "AI返回失败")#从AI返回的字典里拿key叫result的值，也就是润色好的简历文字，如果AI返回的数据里没有result，就用默认文字：AI返回失败
#
#     return jsonify({"result": polish_text})#返还给网页
#
# if __name__ == "__main__":
#     app.run(debug=True)#创建虚拟的IP和端口



from flask import Flask, render_template, request, jsonify
from openai import OpenAI
import base64
from dotenv import load_dotenv
import os
import uuid

# 加载.env环境变量（密钥、接口地址）
load_dotenv()
app = Flask(__name__)

# 初始化校内AI客户端
client = OpenAI(
    api_key=os.getenv("API_KEY"),
    base_url=os.getenv("BASE_URL")
)

# 首页路由
@app.route('/')
def index():
    return render_template("index.html")

# 简历润色POST接口
@app.route('/polish_resume', methods=["POST"])
def polish_resume():
    # 生成唯一任务ID
    task_id = str(uuid.uuid4())
    resume_text = request.form.get("resume_text", "").strip()
    img_file = request.files.get("resume_image")

    # 空输入校验：文字为空，并且没有上传图片
    if resume_text == "" and (img_file is None or img_file.filename == ""):
        return jsonify({
            "id": task_id,
            "code": 400,
            "msg": "未输入任何内容，请填写简历文字或者上传简历图片",
            "original": "",
            "text_result": "",
            "image_result": ""
        })

    # 组装传给AI的消息
    messages = [
        {
            "role": "system",
            "content": "你是专业简历润色助手，对用户提供的简历进行优化润色，语言精炼，突出个人优势。如果用户上传图片简历，优先识别图片里面文字进行简历优化。"
        }
    ]
    user_content = []
    if resume_text != "":
        user_content.append({
            "type": "text",
            "text": f"下面是需要润色的简历内容：{resume_text}"
        })
    # 如果上传图片，转base64
    img_base64 = ""
    if img_file and img_file.filename != "":
        img_bytes = img_file.read()
        img_base64 = base64.b64encode(img_bytes).decode("utf-8")
        user_content.append({
            "type": "image_url",
            "image_url": {"url": f"data:image/jpeg;base64,{img_base64}"}
        })

    messages.append({"role": "user", "content": user_content})

    #调用校内模型
    resp = client.chat.completions.create(
        model="Qwen3VL-8B",
        messages=messages
    )
    polish_text_result = resp.choices[0].message.content

    # 判断分支
    if resume_text != "" and (img_file is None or img_file.filename == ""):
        #纯文字输入场景：只返回文字结果，图片结果为空
        return jsonify({
            "id": task_id,
            "code": 200,
            "msg": "简历润色成功",
            "original": resume_text,
            "text_result": polish_text_result,
            "image_result": ""
        })
    else:
        #上传图片场景：文字+图片区块，image_result这里预留，如果你模型支持生成图片，可以在这里填入返回图片base64
        return jsonify({
            "id": task_id,
            "code": 200,
            "msg": "图片简历识别润色成功",
            "original": "【上传图片输入】",
            "text_result": polish_text_result,
            "image_result": "" # 模型支持生成图片时，在此填入图片base64字符串
        })


if __name__ == "__main__":
    app.run(debug=True)

