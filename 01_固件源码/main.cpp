/*
 * ============================================================
 *  项目三 · 校园温湿度监测网络
 *  节点 / 网关 合并代码（用宏切换角色）
 * ============================================================
 *  平台：ESP32-C3 SuperMini
 *
 *  【编译方式】
 *    节点版：把 ROLE_GATEWAY 设为 0
 *    网关版：把 ROLE_GATEWAY 设为 1
 *
 *  【接线】（两块板完全一样）
 *    LoRa SCK   → GPIO10
 *    LoRa MISO  → GPIO6
 *    LoRa MOSI  → GPIO7
 *    LoRa NSS   → GPIO5
 *    LoRa REST  → GPIO4
 *    LoRa DIO0  → GPIO2      （网关用中断，节不用）
 *    LoRa VCC   → 3.3V
 *    LoRa GND   → GND
 *    天线        → 焊在 ANT 孔
 *
 *    DHT22 VCC  → 3.3V
 *    DHT22 DATA → GPIO3      （需 10kΩ 上拉）
 *    DHT22 GND  → GND
 *
 *  【数据格式】
 *    一包 12 字节：
 *      [0]      'T'      帧头
 *      [1]      'H'      帧头
 *      [2]      nodeId   节点编号
 *      [3]      seq      序号低字节
 *      [4]      seq      序号高字节
 *      [5..8]   temp     float（小端）
 *      [9..12]  humi     float（小端）
 *    （实际 13 字节，见代码）
 * ============================================================
 */

// ==================== ★ 角色（由编译参数决定）====================
// 平台用一个 platformio.ini 配两个环境：
//   pio run -e node     → 节点版
//   pio run -e gateway  → 网关版
//
// 编译时会定义 ROLE_GATEWAY 或 ROLE_NODE 之一
#if defined(ROLE_GATEWAY)
  #define IS_GATEWAY 1
#else
  #define IS_GATEWAY 0
#endif
// ============================================================

#include <Arduino.h>
#include <SPI.h>
#include <DHT.h>
#include <LoRa.h>

#if IS_GATEWAY
#include <WiFi.h>
#include <HTTPClient.h>
#endif

// ==================== 硬件配置 ====================
#define PIN_LORA_SCK    10
#define PIN_LORA_MISO   6
#define PIN_LORA_MOSI   7
#define PIN_LORA_NSS    5
#define PIN_LORA_RST    4
#define PIN_LORA_DIO0   -1      // 不用中断（GPIO2 是 Strapping，接了会不稳定）

#define PIN_DHT         3
#define DHT_TYPE        DHT22

#define PIN_LED         1       // 网关状态灯
#define PIN_BUZZER      0       // 可选

// ==================== LoRa 参数 ====================
#define LORA_FREQ       433E6
#define LORA_SF         9
#define LORA_BW         125E3
#define LORA_CR         5        // 4/5
#define LORA_SYNC       0x12
#define LORA_TXPOWER    10       // dBm

// ==================== 节点配置 ====================
#define NODE_ID         1        // 节点编号（1/2/3...）
#define SEND_PERIOD_MS  10000    // 发送周期 10 秒（测试用，实际 5 分钟）

// ==================== 网关配置 ====================
#define WIFI_SSID       "zk"
#define WIFI_PASS       "12345678"
#define SERVER_URL      "http://10.208.191.182:8000/api/env"

#define GATEWAY_ID      99       // 网关自己的节点编号

// ==================== 数据包 ====================
#define PKT_MAGIC1      'T'
#define PKT_MAGIC2      'H'
#define PKT_LEN         13

struct __attribute__((packed)) EnvPacket {
    uint8_t  magic1;        // 'T'
    uint8_t  magic2;        // 'H'
    uint8_t  nodeId;
    uint16_t seq;
    float    temp;
    float    humi;
};

// ==================== 全局 ====================
DHT g_dht(PIN_DHT, DHT_TYPE);

bool     g_loraOK = false;
bool     g_dhtOK = false;
uint16_t g_seq = 0;

#if IS_GATEWAY
bool     g_wifiOK = false;
uint32_t g_gatewaySeq = 0;
#endif

// ==================== 工具 ====================
void beep(int ms) {
    digitalWrite(PIN_BUZZER, HIGH);
    delay(ms);
    digitalWrite(PIN_BUZZER, LOW);
}

void ledOn()  { digitalWrite(PIN_LED, HIGH); }
void ledOff() { digitalWrite(PIN_LED, LOW); }

// 读 DHT22（带重试）
bool readDHT(float* t, float* h) {
    for (int i = 0; i < 3; i++) {
        *t = g_dht.readTemperature();
        *h = g_dht.readHumidity();
        if (!isnan(*t) && !isnan(*h)) return true;
        delay(1000);
    }
    return false;
}

// ==================== LoRa 初始化 ====================
bool initLoRa() {
    Serial.println(F("[LoRa] 初始化..."));

    // 先用裸 SPI 读版本寄存器，确认接线对不对
    SPI.begin(PIN_LORA_SCK, PIN_LORA_MISO, PIN_LORA_MOSI, -1);
    pinMode(PIN_LORA_NSS, OUTPUT);
    pinMode(PIN_LORA_RST, OUTPUT);
    digitalWrite(PIN_LORA_NSS, HIGH);
    digitalWrite(PIN_LORA_RST, HIGH);
    delay(50);

    // 硬复位
    digitalWrite(PIN_LORA_RST, LOW);
    delay(10);
    digitalWrite(PIN_LORA_RST, HIGH);
    delay(100);

    // 读 RegVersion (0x42)
    digitalWrite(PIN_LORA_NSS, LOW);
    delayMicroseconds(10);
    SPI.transfer(0x42 & 0x7F);
    byte ver = SPI.transfer(0x00);
    digitalWrite(PIN_LORA_NSS, HIGH);
    delayMicroseconds(10);

    Serial.printf("[LoRa] 版本寄存器 = 0x%02X\n", ver);

    if (ver == 0x00) {
        Serial.println(F("[LoRa] ❌ 0x00 —— SPI 没通"));
        Serial.println(F("        检查 3.3V / MISO(GPIO6) / NSS(GPIO5)"));
        return false;
    }
    if (ver == 0xFF) {
        Serial.println(F("[LoRa] ❌ 0xFF —— MISO 悬空"));
        Serial.println(F("        检查 MISO 杜邦线"));
        return false;
    }

    // ★ 不要 SPI.end()！LoRa 库会复用同一个 SPI 总线
    //   我们只是用裸 SPI 验证了接线，之后交给库接管
    pinMode(PIN_LORA_NSS, OUTPUT);
    digitalWrite(PIN_LORA_NSS, HIGH);
    delay(20);

    LoRa.setPins(PIN_LORA_NSS, PIN_LORA_RST, PIN_LORA_DIO0);

    if (!LoRa.begin(LORA_FREQ)) {
        Serial.println(F("[LoRa] ❌ begin 失败"));
        return false;
    }

    LoRa.setTxPower(LORA_TXPOWER);
    LoRa.setSpreadingFactor(LORA_SF);
    LoRa.setSignalBandwidth(LORA_BW);
    LoRa.setCodingRate4(LORA_CR);
    LoRa.setSyncWord(LORA_SYNC);

    Serial.printf("[LoRa] ✅ 频率 %.0f MHz\n", LORA_FREQ / 1E6);
    Serial.printf("[LoRa]    SF%d / %.0f kHz / CR4/%d / 同步字 0x%02X\n",
                  LORA_SF, LORA_BW / 1E3, LORA_CR, LORA_SYNC);
    Serial.printf("[LoRa]    发射功率 %d dBm\n", LORA_TXPOWER);

    return true;
}

// ==================== setup ====================
void setup() {
    Serial.begin(115200);
    delay(1800);

    Serial.println();
    Serial.println(F("################################################"));
#if IS_GATEWAY
    Serial.println(F("#  项目三 · 网关（含传感器）"));
#else
    Serial.println(F("#  项目三 · 温湿度节点"));
#endif
    Serial.println(F("#  ESP32-C3 + XL1278 LoRa + DHT22"));
    Serial.println(F("################################################"));
    Serial.printf("芯片: %s  核心: %d  %d MHz\n",
                  ESP.getChipModel(), ESP.getChipCores(), getCpuFrequencyMhz());
    Serial.printf("节点编号: %d\n",
#if IS_GATEWAY
                  GATEWAY_ID
#else
                  NODE_ID
#endif
                  );
    Serial.println();

    pinMode(PIN_LED, OUTPUT);
    pinMode(PIN_BUZZER, OUTPUT);
    digitalWrite(PIN_LED, LOW);
    digitalWrite(PIN_BUZZER, LOW);

    // ---------- DHT22 ----------
    Serial.println(F("[1/3] DHT22 初始化..."));
    g_dht.begin();
    delay(2000);

    float t, h;
    if (readDHT(&t, &h)) {
        g_dhtOK = true;
        Serial.printf("[1/3] ✅ DHT22 OK  %.1f°C / %.1f%%\n", t, h);
    } else {
        g_dhtOK = false;
        Serial.println(F("[1/3] ❌ DHT22 读不到"));
        Serial.println(F("      检查：10kΩ 上拉电阻、GPIO3 接线"));
    }

    // ---------- LoRa ----------
    Serial.println(F("[2/3] LoRa 初始化..."));
    g_loraOK = initLoRa();

    // ---------- 角色特有 ----------
#if IS_GATEWAY
    Serial.println(F("[3/3] WiFi 连接..."));
    WiFi.mode(WIFI_STA);
    WiFi.begin(WIFI_SSID, WIFI_PASS);

    for (int i = 0; i < 30 && WiFi.status() != WL_CONNECTED; i++) {
        delay(500);
        Serial.print(".");
    }
    Serial.println();

    if (WiFi.status() == WL_CONNECTED) {
        g_wifiOK = true;
        Serial.printf("[3/3] ✅ WiFi OK  IP=%s  RSSI=%d\n",
                      WiFi.localIP().toString().c_str(), WiFi.RSSI());
    } else {
        g_wifiOK = false;
        Serial.println(F("[3/3] ❌ WiFi 连不上（离线工作）"));
    }
#else
    Serial.println(F("[3/3] 节点模式（无 WiFi）"));
#endif

    // ---------- 汇总 ----------
    Serial.println();
    Serial.println(F("================================================"));
    Serial.printf("  DHT22 : %s\n", g_dhtOK ? "OK" : "FAIL");
    Serial.printf("  LoRa  : %s\n", g_loraOK ? "OK" : "FAIL");
#if IS_GATEWAY
    Serial.printf("  WiFi  : %s\n", g_wifiOK ? "OK" : "FAIL");
#endif
    Serial.println(F("================================================"));
#if IS_GATEWAY
    Serial.println(F("  模式: 收节点数据 + 自己采集 + WiFi 上传"));
#else
    Serial.println(F("  模式: 采集温湿度 + LoRa 发送"));
#endif
    Serial.println();

    if (g_loraOK && g_dhtOK) {
        beep(80); delay(60); beep(80);
        ledOn();
        delay(200);
        ledOff();
    } else {
        beep(500);
    }
}

// ==================== 节点：发送 ====================
#if !IS_GATEWAY
void nodeLoop() {
    static uint32_t lastSend = 0;
    static uint32_t lastBeat = 0;

    // 心跳
    if (millis() - lastBeat > 5000) {
        lastBeat = millis();
        Serial.printf("[心跳] seq=%u  heap=%u\n", g_seq, ESP.getFreeHeap());
    }

    // 定时发送
    if (millis() - lastSend > SEND_PERIOD_MS) {
        lastSend = millis();

        Serial.printf("[发送] === 开始 seq=%u ===\n", g_seq + 1);
        Serial.flush();

        float t, h;
        Serial.println(F("[发送] 读 DHT22..."));
        Serial.flush();
        if (!readDHT(&t, &h)) {
            Serial.println(F("[发送] ❌ 读 DHT22 失败"));
            Serial.flush();
            return;
        }
        Serial.printf("[发送] DHT22 OK  T=%.1f H=%.1f\n", t, h);
        Serial.flush();

        EnvPacket pkt;
        pkt.magic1 = PKT_MAGIC1;
        pkt.magic2 = PKT_MAGIC2;
        pkt.nodeId = NODE_ID;
        pkt.seq = ++g_seq;
        pkt.temp = t;
        pkt.humi = h;

        if (!g_loraOK) {
            Serial.printf("[发送] LoRa 不可用，跳过 seq=%u\n", pkt.seq);
            return;
        }

        Serial.println(F("[发送] LoRa.beginPacket..."));
        Serial.flush();
        LoRa.beginPacket();
        Serial.println(F("[发送] LoRa.write..."));
        Serial.flush();
        LoRa.write((uint8_t*)&pkt, sizeof(pkt));
        Serial.println(F("[发送] LoRa.endPacket（可能阻塞）..."));
        Serial.flush();
        int result = LoRa.endPacket(true);   // true = 异步，不等发送完成
        Serial.printf("[发送] endPacket 返回 %d\n", result);
        Serial.flush();

        if (result == 1) {
            ledOn();
            Serial.printf("[发送] ✅ seq=%u  T=%.1f°C  H=%.1f%%  包长=%d\n",
                          pkt.seq, t, h, (int)sizeof(pkt));
            delay(50);
            ledOff();
        } else {
            Serial.printf("[发送] ❌ seq=%u 发送失败\n", pkt.seq);
        }
    }
}
#endif

// ==================== 网关：接收 + 采集 + 上传 ====================
#if IS_GATEWAY
// 上传到服务器
bool uploadEnv(uint8_t nodeId, uint16_t seq, float temp, float humi, int16_t rssi) {
    if (!g_wifiOK) return false;

    HTTPClient http;
    http.begin(SERVER_URL);
    http.addHeader("Content-Type", "application/json");
    http.setTimeout(5000);

    char body[256];
    snprintf(body, sizeof(body),
             "{\"nodeId\":%u,\"seq\":%u,\"temp\":%.2f,\"humi\":%.2f,\"rssi\":%d}",
             nodeId, seq, temp, humi, rssi);

    int code = http.POST((uint8_t*)body, strlen(body));
    http.end();

    if (code == 200 || code == 201 || code == 409) {
        Serial.printf("[上传] ✅ HTTP %d  node=%u seq=%u\n", code, nodeId, seq);
        return true;
    } else {
        Serial.printf("[上传] ❌ HTTP %d\n", code);
        return false;
    }
}

void gatewayLoop() {
    static uint32_t lastBeat = 0;
    static uint32_t lastOwnRead = 0;
    static uint32_t rxCount = 0;
    static uint32_t uploadCount = 0;

    // ---------- 心跳 ----------
    if (millis() - lastBeat > 10000) {
        lastBeat = millis();
        Serial.printf("[心跳] 收到=%lu 上传=%lu WiFi=%d heap=%u\n",
                      (unsigned long)rxCount, (unsigned long)uploadCount,
                      g_wifiOK, ESP.getFreeHeap());
    }

    // ---------- 接收节点数据 ----------
    int packetSize = LoRa.parsePacket();
    if (packetSize > 0) {
        if (packetSize == PKT_LEN) {
            EnvPacket pkt;
            LoRa.readBytes((uint8_t*)&pkt, sizeof(pkt));

            if (pkt.magic1 == PKT_MAGIC1 && pkt.magic2 == PKT_MAGIC2) {
                int rssi = LoRa.packetRssi();
                float snr = LoRa.packetSnr();
                rxCount++;

                ledOn();

                Serial.println();
                Serial.println(F("========== 收到节点数据 =========="));
                Serial.printf("  节点   : %u\n", pkt.nodeId);
                Serial.printf("  序号   : %u\n", pkt.seq);
                Serial.printf("  温度   : %.1f °C\n", pkt.temp);
                Serial.printf("  湿度   : %.1f %%\n", pkt.humi);
                Serial.printf("  信号   : %d dBm  (SNR %.1f)\n", rssi, snr);
                Serial.println(F("=================================="));

                if (uploadEnv(pkt.nodeId, pkt.seq, pkt.temp, pkt.humi, rssi)) {
                    uploadCount++;
                }
                Serial.println();

                delay(30);
                ledOff();
            } else {
                Serial.printf("[接收] ❌ 帧头错误 0x%02X 0x%02X\n",
                              pkt.magic1, pkt.magic2);
            }
        } else {
            Serial.printf("[接收] ⚠️ 包长不对 %d（应为 %d）\n",
                          packetSize, PKT_LEN);
            while (LoRa.available()) LoRa.read();
        }
    }

    // ---------- 自己采集并上传 ----------
    if (millis() - lastOwnRead > SEND_PERIOD_MS) {
        lastOwnRead = millis();

        float t, h;
        if (readDHT(&t, &h)) {
            g_gatewaySeq++;
            Serial.printf("[自采] 网关本体 T=%.1f°C  H=%.1f%%\n", t, h);
            if (uploadEnv(GATEWAY_ID, g_gatewaySeq, t, h, 0)) {
                uploadCount++;
            }
        } else {
            Serial.println(F("[自采] ❌ 读 DHT22 失败"));
        }
    }

    // ---------- WiFi 重连 ----------
    static uint32_t lastChk = 0;
    if (millis() - lastChk > 30000) {
        lastChk = millis();
        bool now = (WiFi.status() == WL_CONNECTED);
        if (now != g_wifiOK) {
            g_wifiOK = now;
            Serial.println(now ? F("[WiFi] 已重连") : F("[WiFi] 断开，重试..."));
        }
        if (!now) WiFi.reconnect();
    }
}
#endif

// ==================== loop ====================
void loop() {
    if (!g_loraOK) {
        static uint32_t lastErr = 0;
        if (millis() - lastErr > 5000) {
            lastErr = millis();
            Serial.println(F("[错误] LoRa 未初始化，无法工作"));
        }
        delay(100);
        return;
    }

#if IS_GATEWAY
    gatewayLoop();
#else
    nodeLoop();
#endif

    delay(10);
}
