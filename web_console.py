import os
import socket
import struct
from flask import Flask, request, render_template_string

app = Flask(__name__)

# 获取在 HF Space 网页端 Secrets 中设置的安全密码
ADMIN_PASS = os.environ.get("WEB_PASSWORD", "admin123") 
# RCON 本地密码（内部通信使用，与 server.properties 里保持一致）
RCON_PASS = "local_rcon_secret"

# ==========================================
# 🚀 纯原生 Socket 实现的轻量级 RCON 客户端
# 彻底避免了多线程调用 Python signal 产生的崩溃错误
# ==========================================
def rcon_command(ip, port, password, command):
    try:
        # 建立普通的 TCP Socket 连接
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(5)
        s.connect((ip, port))
        
        # Helper：按照 RCON 协议标准打包二进制数据
        def make_packet(req_id, req_type, payload):
            payload_bytes = payload.encode('utf-8') + b'\x00'
            # RCON 长度字段 = ID(4字节) + Type(4字节) + Payload 长度 + 1字节额外填充
            length = 4 + 4 + len(payload_bytes) + 1
            # 格式化打包成 Little-Endian (小端序) 格式
            return struct.pack('<iii', length, req_id, req_type) + payload_bytes + b'\x00'

        # 1. 发送 RCON 登录请求 (ID=1, Type=3 为登录包)
        s.sendall(make_packet(1, 3, password))
        
        # 读取登录响应头 (前 12 字节，包含 Length, ID, Type)
        header = s.recv(12)
        if len(header) < 12:
            return "RCON Error: 登录时游戏服务器没有响应。"
        length, resp_id, resp_type = struct.unpack('<iii', header)
        s.recv(length - 8) # 吞掉登录响应的剩余字节（Payload）
        
        # 如果服务器返回的 ID 是 -1，说明密码被拒绝了
        if resp_id == -1:
            return "RCON Error: 登录失败，RCON 密码配置错误！"

        # 2. 发送 RCON 指令请求 (ID=2, Type=2 为执行指令包)
        s.sendall(make_packet(2, 2, command))
        
        # 读取指令响应头 (前 12 字节)
        header = s.recv(12)
        if len(header) < 12:
            return "RCON Error: 执行指令时服务器没有响应。"
        length, resp_id, resp_type = struct.unpack('<iii', header)
        
        # 循环读取服务器返回的指令执行结果
        response_bytes = b''
        remaining = length - 8
        while remaining > 0:
            chunk = s.recv(min(remaining, 4096))
            if not chunk:
                break
            response_bytes += chunk
            remaining -= len(chunk)
            
        s.close()
        # 转换为字符串并去掉末尾的空字节
        return response_bytes.decode('utf-8', errors='ignore').rstrip('\x00')
    except Exception as e:
        return f"❌ 无法连接到服务器，可能服务器尚未完全启动？\n错误详情: {e}"

# 极简的原生 HTML 界面
HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <title>MC Server Console</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
</head>
<body style="font-family: monospace; padding: 20px;">
    <h2>Minecraft 网页控制台</h2>
    <form method="POST" action="/">
        <label>管理员密码：</label><br>
        <input type="password" name="pwd" required><br><br>
        <label>执行指令 (不用加 /)：</label><br>
        <input type="text" name="cmd" placeholder="例如: say Hello World" required style="width: 300px;"><br><br>
        <button type="submit" style="padding: 5px 15px;">发送指令</button>
    </form>
    <hr>
    <h3>执行结果：</h3>
    <div style="background: #1e1e1e; color: #00ff00; padding: 15px; border-radius: 5px; white-space: pre-wrap; min-height: 50px;">
        {{ result }}
    </div>
</body>
</html>
"""

@app.route("/", methods=["GET", "POST"])
def index():
    result = "等待输入指令..."
    if request.method == "POST":
        pwd = request.form.get("pwd")
        cmd = request.form.get("cmd")
        
        if pwd != ADMIN_PASS:
            result = "❌ 密码错误！无权执行。"
        else:
            # 调用我们自己手写的安全 Socket 客户端！
            result = rcon_command("127.0.0.1", 25575, RCON_PASS, cmd)
                
    return render_template_string(HTML_TEMPLATE, result=result)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=7860)