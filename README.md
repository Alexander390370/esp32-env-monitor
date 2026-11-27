# ESP32-C3 校园温湿度监测网络

`ESP32-C3` `LoRa SX1278` `DHT22` `PlatformIO` `SQLite`

基于 ESP32-C3 + LoRa SX1278 + DHT22 的校园温湿度监测网络，支持多节点 LoRa 组网、网关 WiFi 汇聚上传、网页实时看板。

---

## 功能特性

- 节点 / 网关共用一份代码，编译环境切换角色
- LoRa 433MHz SF9，室内穿墙 100 米以上
- 网关兼节点，一台设备同时承担汇聚与采集
- 每 10 秒上传一次，网页 10 秒自动刷新
- 服务端零依赖，只用 Python 标准库
- 配置工具傻瓜化：改 WiFi 和 IP 不用手编代码

---

## 硬件清单

| 元件 | 用途 |
|---|---|
| ESP32-C3 SuperMini | 主控（每块板一个） |
| XL1278 LoRa SX1278 模块 | 433MHz 通信 |
| DHT22 温湿度传感器 | 精度 ±0.5℃ / ±2%RH |
| 10kΩ 电阻 | DHT22 上拉 |

---

## 接线表

| 功能 | GPIO | 备注 |
|---|---|---|
| LoRa SLCK | **GPIO10** |  |
| LoRa MOSI | **GPIO7** |  |
| LoRa MISO | **GPIO6** |  |
| LoRa NSS | **GPIO5** |  |
| LoRa REST | **GPIO4** |  |
| DHT22 DATA | **GPIO3** | 需 10kΩ 上拉到 3.3V |

---

## 快速开始

```bash
# 1. 接线（见 docs/使用说明.md）
# 2. 改配置（双击或在命令行运行）
python 配置工具.py

# 3. 编译烧录（选 node 或 gateway）
pio run -e gateway -t upload --upload-port COMx

# 4. 启动服务端
cd server
python env_server.py

# 5. 浏览器打开
# http://localhost:8000
```

---

## 技术参数

| 项目 | 说明 |
|---|---|
| 主控 | ESP32-C3 (QFN32) rev v0.4 |
| 框架 | PlatformIO + Arduino |
| LoRa | XL1278 SX1278（433MHz, SF9, 125kHz） |
| 传感器 | DHT22（±0.5℃ / ±2%RH） |
| 通信 | LoRa + WiFi |
| 实测 | 25.9°C / 29.2%，RSSI -51 dBm |

---

## 项目结构

```
├── firmware/
│   ├── main.cpp          节点/网关共用代码
│   └── platformio.ini    两个编译环境
├── server/
│   └── env_server.py     PC 服务端（网页 + API + SQLite）
├── docs/
│   └── 使用说明.md
├── 配置工具.py            改 WiFi 和 IP 的工具
├── 查本机IP.bat
├── 编译烧录.bat
├── 启动服务端.bat
└── README.md
```

---

## 注意事项

- **WiFi 必须 2.4GHz**（ESP32-C3 不支持 5GHz）
- 服务器地址填电脑的局域网 IP，换网络需要重新配置
- 首次使用请先阅读 `docs/` 下的详细文档

---

## License

MIT
