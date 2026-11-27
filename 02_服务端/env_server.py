# -*- coding: utf-8 -*-
"""
项目三 · 校园温湿度监测网络 · PC 服务端
============================================================
功能：
  1. 接收网关上传的温湿度数据（POST /api/env）
  2. 存入 SQLite（按 nodeId + seq 去重）
  3. 三个网页：
     - /            实时看板（各测点当前值 + 卡片）
     - /records     数据流水
     - /chart       历史曲线

启动：
  python env_server.py
  浏览器打开 http://localhost:8000
============================================================
"""

import os
import sys
import json
import sqlite3
import time
from datetime import datetime
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse

PORT = 8000
DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "env.db")

# 节点信息（nodeId → 位置名）
NODES = {
    1: {"name": "机房", "desc": "1 号节点"},
    99: {"name": "网关本体", "desc": "网关自带传感器"},
}


def init_db():
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS env_data (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            node_id     INTEGER NOT NULL,
            seq         INTEGER NOT NULL,
            temp        REAL,
            humi        REAL,
            rssi        INTEGER,
            created_at  TEXT NOT NULL,
            UNIQUE(node_id, seq)
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_node ON env_data(node_id)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_time ON env_data(created_at)")
    conn.commit()
    conn.close()
    print(f"[DB] {DB_FILE}")


def insert_data(node_id, seq, temp, humi, rssi):
    """插入数据，按 nodeId+seq 去重"""
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()

    cur.execute("SELECT 1 FROM env_data WHERE node_id=? AND seq=?",
                (node_id, seq))
    if cur.fetchone():
        conn.close()
        return False, "duplicate"

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        cur.execute(
            "INSERT INTO env_data (node_id, seq, temp, humi, rssi, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (node_id, seq, temp, humi, rssi, now))
        conn.commit()
        conn.close()
        print(f"[NEW] node={node_id} seq={seq} T={temp:.1f} H={humi:.1f} @ {now}")
        return True, "ok"
    except sqlite3.IntegrityError:
        conn.close()
        return False, "duplicate"


def get_latest():
    """各节点最新数据"""
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    cur.execute("""
        SELECT node_id, seq, temp, humi, rssi, created_at
        FROM env_data
        WHERE id IN (
            SELECT MAX(id) FROM env_data GROUP BY node_id
        )
        ORDER BY node_id
    """)
    rows = cur.fetchall()
    conn.close()

    result = []
    for r in rows:
        info = NODES.get(r[0], {"name": f"节点{r[0]}", "desc": ""})
        result.append({
            "node_id": r[0],
            "name": info["name"],
            "desc": info["desc"],
            "seq": r[1],
            "temp": r[2],
            "humi": r[3],
            "rssi": r[4],
            "time": r[5],
        })
    return result


def get_records(limit=100):
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    cur.execute("""
        SELECT node_id, seq, temp, humi, rssi, created_at
        FROM env_data ORDER BY id DESC LIMIT ?
    """, (limit,))
    rows = cur.fetchall()
    conn.close()
    return [{
        "node_id": r[0], "seq": r[1], "temp": r[2],
        "humi": r[3], "rssi": r[4], "time": r[5],
    } for r in rows]


def get_stats():
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()

    cur.execute("SELECT COUNT(*) FROM env_data")
    total = cur.fetchone()[0]

    cur.execute("""
        SELECT node_id, COUNT(*), AVG(temp), AVG(humi),
               MIN(temp), MAX(temp), MIN(humi), MAX(humi)
        FROM env_data GROUP BY node_id
    """)
    by_node = []
    for r in cur.fetchall():
        info = NODES.get(r[0], {"name": f"节点{r[0]}"})
        by_node.append({
            "node_id": r[0], "name": info["name"], "count": r[1],
            "avg_temp": r[2], "avg_humi": r[3],
            "min_temp": r[4], "max_temp": r[5],
            "min_humi": r[6], "max_humi": r[7],
        })

    conn.close()
    return {"total": total, "by_node": by_node}


BASE_CSS = """
<style>
* { margin:0; padding:0; box-sizing:border-box; }
body {
    font-family: -apple-system, "Microsoft YaHei", sans-serif;
    background: #0f172a; color: #e2e8f0;
    padding: 20px; line-height: 1.6;
}
.container { max-width: 1150px; margin: 0 auto; }
h1 {
    font-size: 26px; margin-bottom: 6px;
    background: linear-gradient(135deg, #34d399, #22d3ee);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
}
.subtitle { color: #64748b; font-size: 13px; margin-bottom: 24px; }
nav { margin-bottom: 24px; display: flex; gap: 10px; }
nav a {
    padding: 9px 18px; background: #1e293b; color: #cbd5e1;
    text-decoration: none; border-radius: 8px; font-size: 14px;
    transition: all .2s;
}
nav a:hover { background: #334155; }
nav a.active {
    background: linear-gradient(135deg, #059669, #0891b2);
    color: #fff; font-weight: 600;
}
.cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 16px; }
.card {
    background: #1e293b; border-radius: 14px; padding: 22px;
    border: 1px solid #334155;
}
.card .loc { font-size: 18px; font-weight: 600; margin-bottom: 4px; }
.card .meta { font-size: 12px; color: #64748b; margin-bottom: 16px; }
.big {
    font-size: 40px; font-weight: 700; line-height: 1.1;
    background: linear-gradient(135deg, #34d399, #22d3ee);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
}
.unit { font-size: 16px; color: #64748b; }
.row { display: flex; gap: 24px; margin-top: 12px; }
.item { flex: 1; }
.item .v { font-size: 22px; font-weight: 600; color: #cbd5e1; }
.item .k { font-size: 11px; color: #64748b; }
table { width: 100%; border-collapse: collapse; margin-top: 16px; }
th {
    text-align: left; padding: 12px; font-size: 12px;
    color: #94a3b8; text-transform: uppercase;
    border-bottom: 2px solid #334155;
}
td { padding: 11px; border-bottom: 1px solid #1e293b; font-size: 14px; }
tr:hover td { background: #1e293b; }
.badge {
    padding: 3px 10px; border-radius: 6px;
    font-size: 12px; font-weight: 600; background: #164e63; color: #22d3ee;
}
.empty { text-align: center; padding: 60px 20px; color: #475569; }
.stat-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px,1fr)); gap: 16px; margin-bottom: 24px; }
.stat-box {
    background: #1e293b; border-radius: 12px; padding: 20px;
    border: 1px solid #334155; text-align: center;
}
.stat-box .v {
    font-size: 34px; font-weight: 700;
    background: linear-gradient(135deg, #34d399, #22d3ee);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
}
.stat-box .l { font-size: 13px; color: #64748b; margin-top: 4px; }
</style>
"""


def page_html(title, active, content):
    nav_items = [("/", "实时看板"), ("/records", "数据流水"), ("/stats", "统计")]
    nav = ""
    for href, label in nav_items:
        cls = "active" if href == active else ""
        nav += f'<a href="{href}" class="{cls}">{label}</a>'

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="10">
<title>{title} - 温湿度监测</title>
{BASE_CSS}
</head>
<body>
<div class="container">
    <h1>校园温湿度监测网络</h1>
    <div class="subtitle">ESP32-C3 + LoRa SX1278 · 每 10 秒自动刷新</div>
    <nav>{nav}</nav>
    {content}
</div>
</body>
</html>"""


def page_dashboard():
    latest = get_latest()

    if not latest:
        content = '<div class="empty">还没有数据<br><br>请启动节点，等待 LoRa 上传</div>'
        return page_html("实时看板", "/", content)

    cards = ""
    for d in latest:
        rssi_txt = f"{d['rssi']} dBm" if d['rssi'] else "—"
        cards += f"""
        <div class="card">
            <div class="loc">{d['name']}</div>
            <div class="meta">{d['desc']} · 序号 {d['seq']}</div>
            <div class="big">{d['temp']:.1f}<span class="unit"> °C</span></div>
            <div class="row">
                <div class="item">
                    <div class="v">{d['humi']:.1f}<span class="unit"> %</span></div>
                    <div class="k">湿度</div>
                </div>
                <div class="item">
                    <div class="v">{rssi_txt}</div>
                    <div class="k">信号</div>
                </div>
            </div>
            <div class="meta" style="margin-top:14px;margin-bottom:0">更新于 {d['time']}</div>
        </div>"""

    content = f'<div class="cards">{cards}</div>'
    return page_html("实时看板", "/", content)


def page_records():
    records = get_records(200)
    if not records:
        return page_html("数据流水", "/records",
                         '<div class="empty">暂无数据</div>')

    rows = ""
    for r in records:
        info = NODES.get(r['node_id'], {"name": f"节点{r['node_id']}"})
        rssi_txt = f"{r['rssi']}" if r['rssi'] else "—"
        rows += f"""
        <tr>
            <td><span class="badge">{info['name']}</span></td>
            <td>{r['seq']}</td>
            <td>{r['temp']:.1f} °C</td>
            <td>{r['humi']:.1f} %</td>
            <td>{rssi_txt}</td>
            <td>{r['time']}</td>
        </tr>"""

    content = f"""
    <table>
        <thead><tr><th>测点</th><th>序号</th><th>温度</th><th>湿度</th><th>RSSI</th><th>时间</th></tr></thead>
        <tbody>{rows}</tbody>
    </table>
    <div class="subtitle" style="margin-top:16px">最近 {len(records)} 条</div>
    """
    return page_html("数据流水", "/records", content)


def page_stats():
    s = get_stats()
    rows = ""
    for n in s['by_node']:
        rows += f"""
        <tr>
            <td><span class="badge">{n['name']}</span></td>
            <td>{n['count']}</td>
            <td>{n['avg_temp']:.1f}</td>
            <td>{n['min_temp']:.1f} ~ {n['max_temp']:.1f}</td>
            <td>{n['avg_humi']:.1f}</td>
            <td>{n['min_humi']:.1f} ~ {n['max_humi']:.1f}</td>
        </tr>"""

    content = f"""
    <div class="stat-grid">
        <div class="stat-box"><div class="v">{s['total']}</div><div class="l">总数据条数</div></div>
        <div class="stat-box"><div class="v">{len(s['by_node'])}</div><div class="l">在线测点</div></div>
    </div>
    <table>
        <thead><tr><th>测点</th><th>数据量</th><th>平均温度</th><th>温度范围</th><th>平均湿度</th><th>湿度范围</th></tr></thead>
        <tbody>{rows if rows else '<tr><td colspan="6" class="empty">暂无数据</td></tr>'}</tbody>
    </table>
    """
    return page_html("统计", "/stats", content)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype="text/html; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            self._send(200, page_dashboard())
        elif path == "/records":
            self._send(200, page_records())
        elif path == "/stats":
            self._send(200, page_stats())
        elif path == "/api/latest":
            self._send(200, json.dumps(get_latest(), ensure_ascii=False),
                       "application/json; charset=utf-8")
        elif path == "/api/records":
            self._send(200, json.dumps(get_records(200), ensure_ascii=False),
                       "application/json; charset=utf-8")
        else:
            self._send(404, "<h1>404</h1>")

    def do_POST(self):
        path = urlparse(self.path).path
        if path != "/api/env":
            self._send(404, json.dumps({"error": "not found"}),
                       "application/json; charset=utf-8")
            return

        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8")
            data = json.loads(body)

            node_id = int(data.get("nodeId", 0))
            seq = int(data.get("seq", 0))
            temp = float(data.get("temp", 0))
            humi = float(data.get("humi", 0))
            rssi = int(data.get("rssi", 0))

            if not node_id:
                self._send(400, json.dumps({"error": "missing nodeId"}),
                           "application/json; charset=utf-8")
                return

            is_new, msg = insert_data(node_id, seq, temp, humi, rssi)
            code = 201 if is_new else 409
            self._send(code, json.dumps({"status": msg}, ensure_ascii=False),
                       "application/json; charset=utf-8")

        except Exception as e:
            print(f"[ERR] {e}")
            self._send(500, json.dumps({"error": str(e)}),
                       "application/json; charset=utf-8")


def get_local_ip():
    import socket
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def main():
    print("=" * 60)
    print("  项目三 · 温湿度监测网络 · PC 服务端")
    print("=" * 60)
    print()

    init_db()

    ip = get_local_ip()
    print()
    print("=" * 60)
    print(f"  本机访问:   http://localhost:{PORT}")
    print(f"  局域网访问: http://{ip}:{PORT}")
    print()
    print(f"  ESP32 上报: http://{ip}:{PORT}/api/env")
    print("=" * 60)
    print()
    print("按 Ctrl+C 停止")
    print()

    server = HTTPServer(("0.0.0.0", PORT), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[停止]")
        server.shutdown()


if __name__ == "__main__":
    main()
