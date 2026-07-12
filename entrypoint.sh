#!/bin/bash

# 1. 创建 data 目录并从 Bucket 增量同步整个数据文件夹到本地
mkdir -p ./data
echo "正在从 Bucket 恢复整服数据（地图、配置、插件等）..."
python3 -c "
import os
from huggingface_hub import sync_bucket
try:
    sync_bucket('hf://buckets/zhoucantd/nahnahnah/data', './data')
    print('整服数据恢复成功！')
except Exception as e:
    print('没有找到已有数据，将作为全新服务器初始化。')
"

# 2. 如果根目录下没有 server.jar，自动下载
if [ ! -f "server.jar" ]; then
    echo "下载服务端核心..."
    # 保持放在根目录下，不需要跟着一起同步到 Bucket 浪费空间和流量
    wget -q -O server.jar "https://api.purpurmc.org/v2/purpur/1.21.1/2329/download"
fi

# # 3. 后台启动备份脚本 (在根目录下运行，CWD为 /mcserver，此时它的 ./data 路径正好对应刚才创建的 data)
# python3 backup.py &

# 【核心修改】将工作目录切到 data 目录下运行服务器，这样所有游戏世界、插件、配置都会在这里生成
cd data

# 4. 强制配置并开通 data 目录下的服务器设置
touch server.properties
sed -i '/enable-rcon/d' server.properties
sed -i '/rcon.port/d' server.properties
sed -i '/rcon.password/d' server.properties
echo "enable-rcon=true" >> server.properties
echo "rcon.port=25575" >> server.properties
echo "rcon.password=local_rcon_secret" >> server.properties
echo "network-compression-threshold=256" >> server.properties
echo "simulation-distance=4" >> server.properties
echo "view-distance=7" >> server.properties
echo "enforce-whitelist=true" >> server.properties
echo "enforce-secure-profile=false" >> server.properties
echo "motd=nah" >> server.properties
echo "white-list=true" >> server.properties
echo "eula=true" > eula.txt

# 5. 启动 Playit (将 playit.toml 放在当前目录即 data 目录下，管道路径放在父目录)
mkdir -p ../playit_sock
echo "启动 Playit 守护进程..."
../playitd --socket-path=../playit_sock/playit.sock --secret-path=./playit.toml &

sleep 2

echo "启动 Playit 客户端..."
../playit --socket-path=../playit_sock/playit.sock &

# 6. 启动网页控制台 (在父目录中运行，依然监听 7860 端口并连接本地 RCON)
python3 ../web_console.py &

# 7. 运行 Minecraft 服务器
echo "启动 Minecraft 服务器..."
java -Xms10240M -Xmx10240M --add-modules=jdk.incubator.vector -XX:+UseG1GC -XX:+ParallelRefProcEnabled -XX:MaxGCPauseMillis=200 -XX:+UnlockExperimentalVMOptions -XX:+DisableExplicitGC -XX:+AlwaysPreTouch -XX:G1HeapWastePercent=5 -XX:G1MixedGCCountTarget=4 -XX:InitiatingHeapOccupancyPercent=15 -XX:G1MixedGCLiveThresholdPercent=90 -XX:G1RSetUpdatingPauseTimePercent=5 -XX:SurvivorRatio=32 -XX:+PerfDisableSharedMem -XX:MaxTenuringThreshold=1 -Dusing.aikars.flags=https://mcflags.emc.gs -Daikars.new.flags=true -XX:G1NewSizePercent=30 -XX:G1MaxNewSizePercent=40 -XX:G1HeapRegionSize=8M -XX:G1ReservePercent=20 -jar ../server.jar nogui