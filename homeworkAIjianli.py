from flask import Flask, render_template, request, jsonify

app = Flask(__name__)

@app.route('/')
def index():
    return render_template("index.html")

# =====新增的简历接口=====
@app.route("/polish_resume", methods=["POST"])
def polish_resume():
    data = request.get_json()
    resume_text = data.get("resume_text", "")
    ai_result = f"【AI润色结果】\n{resume_text}\n建议：增加量化成果，突出你的Python技术能力。"
    return jsonify({"result": ai_result})

if __name__ == "__main__":
    app.run(debug=True)