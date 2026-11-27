# -*- coding: utf-8 -*-
"""
固件配置工具
============================================================
用途：改 WiFi 名称、密码、服务器 IP，自动同步到固件源码
用法：双击运行（或在命令行 python 配置工具.py）
============================================================
"""
import os
import sys
import re

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

HERE = os.path.dirname(os.path.abspath(__file__))
MAIN = os.path.join(HERE, "01_固件源码", "main.cpp")

STR_KEYS = ["WIFI_SSID", "WIFI_PASS", "SERVER_URL"]
NUM_KEYS = ["NODE_ID", "GATEWAY_ID"]


def safe_input(prompt):
    """安全输入：捕获 EOF，去掉所有空白字符"""
    try:
        v = input(prompt)
        # 去掉所有空白和 BOM，防止管道输入的 \r 被当成有效值
        v = v.replace('\r', '').replace('\n', '').replace('\ufeff', '')
        return v.strip()
    except EOFError:
        return ''


def read_config(src):
    """读取当前配置"""
    cfg = {}
    for key in STR_KEYS:
        pat = '#define\\s+' + key + '\\s+"([^"]*)"'
        m = re.search(pat, src)
        if m:
            v = m.group(1).replace('\ufeff', '').strip()
            cfg[key] = v
    for key in NUM_KEYS:
        pat = '#define\\s+' + key + '\\s+(\\d+)'
        m = re.search(pat, src)
        if m:
            cfg[key] = m.group(1).strip()
    return cfg


def replace_str(src, key, value):
    """替换字符串配置"""
    value = value.replace('\ufeff', '').strip()
    if not value:
        return src
    pat = '(#define\\s+' + key + '\\s+)"[^"]*"'
    return re.sub(pat, lambda m: m.group(1) + '"' + value + '"', src, count=1)


def replace_num(src, key, value):
    """替换数字配置"""
    if not value:
        return src
    pat = '(#define\\s+' + key + '\\s+)\\d+'
    return re.sub(pat, lambda m: m.group(1) + str(value), src, count=1)


def main():
    print("=" * 62)
    print("  项目三固件配置工具")
    print("=" * 62)
    print()

    if not os.path.exists(MAIN):
        print("[错误] 找不到固件源码：")
        print("       " + MAIN)
        print()
        print("请确认本文件放在「项目三_温湿度监测网络_完整交付」")
        print("文件夹根目录下，且 01_固件源码/main.cpp 存在。")
        safe_input("\n按回车退出...")
        return

    src = open(MAIN, encoding="utf-8").read()
    cfg = read_config(src)

    print("当前配置：")
    print("  WiFi 名称 : " + cfg.get("WIFI_SSID", "?"))
    print("  WiFi 密码 : " + cfg.get("WIFI_PASS", "?"))
    print("  服务器地址: " + cfg.get("SERVER_URL", "?"))
    print("  节点编号  : " + cfg.get("NODE_ID", "?"))
    print("  网关编号  : " + cfg.get("GATEWAY_ID", "?"))
    print()

    print("=" * 62)
    print("  注意事项：")
    print("  · WiFi 必须是 2.4GHz（ESP32-C3 不支持 5GHz）")
    print("  · 服务器 IP 要填电脑的局域网地址")
    print("    可先双击「查本机IP.bat」查看")
    print("  · 直接按回车 = 不修改该项")
    print("=" * 62)
    print()

    # WiFi 名称
    cur_ssid = cfg.get("WIFI_SSID", "")
    v = safe_input("WiFi 名称 [" + cur_ssid + "]: ")
    if v:
        src = replace_str(src, "WIFI_SSID", v)
        print("  → 已改为: " + v)
    else:
        print("  → 保持不变")

    # WiFi 密码
    cur_pass = cfg.get("WIFI_PASS", "")
    v = safe_input("WiFi 密码 [" + cur_pass + "]: ")
    if v:
        src = replace_str(src, "WIFI_PASS", v)
        print("  → 已改为: " + v)
    else:
        print("  → 保持不变")

    # 服务器 IP
    cur_url = cfg.get("SERVER_URL", "")
    m = re.search(r'http://([\\d.]+):(\\d+)', cur_url)
    cur_ip = m.group(1) if m else ""
    cur_port = m.group(2) if m else "8000"

    v = safe_input("服务器 IP [" + cur_ip + "]: ")
    if v:
        new_url = "http://" + v + ":" + cur_port + "/api/env"
        src = replace_str(src, "SERVER_URL", new_url)
        print("  → 已改为: " + new_url)
    else:
        print("  → 保持不变")

    with open(MAIN, "w", encoding="utf-8") as f:
        f.write(src)

    print()
    print("=" * 62)
    print("  已保存！当前配置：")
    cfg2 = read_config(src)
    labels = {
        "WIFI_SSID": "WiFi 名称",
        "WIFI_PASS": "WiFi 密码",
        "SERVER_URL": "服务器地址",
        "NODE_ID": "节点编号",
        "GATEWAY_ID": "网关编号",
    }
    for k in STR_KEYS + NUM_KEYS:
        if k in cfg2 and cfg2[k]:
            print("    " + labels.get(k, k) + " : " + cfg2[k])
    print("=" * 62)
    print()
    print("下一步：双击「编译烧录.bat」重新烧录固件")
    print()
    safe_input("按回车退出...")


if __name__ == "__main__":
    main()
