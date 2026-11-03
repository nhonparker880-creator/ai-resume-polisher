from flask import Flask, render_template, request, jsonify
from openai import OpenAI
import base64
app = Flask(__name__)#创建一个flask(服务器)，通过@app联系在一起，所以下面是@app.route

@app.route('/')#将下面函数绑定到’/‘根路径上，也就是入口，进入地址就返还html
def index():
    return render_template("index.html")#返还html


# 图片上传 + AI处理接口
@app.route("/upload_image", methods=["POST"])  #当用户上传图片后，浏览器发送POST触发下面函数
def upload_image():
    # 1.接收前端上传的图片
    if "img_file" not in request.files:#如果前端没有通过formData.append("img_file", file)传输img_file文件夹
        return jsonify({"result": "没有收到图片！"})
    img = request.files["img_file"]#简化img_file的名称
    if img.filename == "":#如果上传文件夹为空就返还下面内容
        return jsonify({"result": "文件为空"})

    # 2. 把图片二进制，转发给AI接口（这里填你的AI端口地址）
    ai_url = "http://这里填你的AI地址:端口/ocr_and_polish"#链接学校AI

    # 把图片传给AI，和AI约好的file表单字段名
    files = {"file": (img.filename, img.stream, img.content_type)}#图片原本文件名，图片二进制内容，文件类型
    resp = requests.post(ai_url, files=files)#发给AI

    # 3.拿到AI返回的润色结果
    ai_data = resp.json()#json转换成PYTHON字典
    polish_text = ai_data.get("result", "AI返回失败")#从AI返回的字典里拿key叫result的值，也就是润色好的简历文字，如果AI返回的数据里没有result，就用默认文字：AI返回失败

    return jsonify({"result": polish_text})#返还给网页

if __name__ == "__main__":
    app.run(debug=True)