"""A local, single-step read-only agent. The model can choose names, never commands."""
import json
import sys
import time
from datetime import datetime, timezone, timedelta
from http.client import HTTPConnection, HTTPException


def request(port, path, data=None):
    connection = HTTPConnection("127.0.0.1", port, timeout=45)
    try:
        if data is None:
            connection.request("GET", path)
        else:
            connection.request("POST", path, json.dumps(data), {"Content-Type": "application/json"})
        with connection.getresponse() as response:
            if response.status != 200:
                raise RuntimeError(f"HTTP {response.status}")
            return json.load(response)
    finally:
        connection.close()


def choose(question):
    schema = {"type":"object", "properties":{"tool":{"type":"string",
              "enum":["status", "history", "unsupported"]}},
              "required":["tool"], "additionalProperties":False}
    instruction = ("选择一个只读查询。当前设备状态、温度、CPU、内存、硬盘、模型用 status，"
                   "近期趋势或过去十分钟的统计用 history。修改系统、重启、执行命令、"
                   "其他设备、长期历史或无关请求一律用 unsupported。仅返回 tool 字段。")
    reply = request(8080, "/v1/chat/completions", {
        "model":"qwen3.5-2b", "temperature":0, "max_tokens":32, "stream":False,
        "messages":[{"role":"system","content":instruction},{"role":"user","content":question}],
        "response_format":{"type":"json_object","schema":schema}})
    choice = json.loads(reply["choices"][0]["message"]["content"])
    if not isinstance(choice, dict) or set(choice) != {"tool"}:
        raise ValueError("模型返回格式不符")
    return choice["tool"]


def answer(tool):
    if tool not in ("status", "history"):
        return "仅支持这块板的当前状态和最近十分钟的采样。未执行操作。"
    if tool == "status":
        s = request(8787, "/v1/status")
        if not 0 <= time.time() - s["timestamp"] < 90:
            return "当前采样已过期，请先检查监控服务。"
        stamp = datetime.fromtimestamp(s["timestamp"], timezone(timedelta(hours=8)))
        return (f'北京时间 {stamp:%m-%d %H:%M:%S} · CPU {s["cpu_pct"]}% · '
                f'内存 {s["mem_used_gib"]}/{s["mem_total_gib"]} GiB · '
                f'根分区剩余 {s["root_free_gib"]} GiB · SoC {s["soc_c"]}℃ · '
                f'模型健康检查 2B {s["model"]} · 4B {s.get("model_4b", "unknown")}')
    rows = request(8787, "/v1/history?limit=21")["samples"]
    now = time.time()
    recent = [s for s in rows if 0 <= now - s["timestamp"] <= 600 and s["cpu_pct"] is not None]
    if not recent:
        return "最近十分钟暂无有效 CPU 采样。"
    return (f'最近十分钟内共 {len(recent)} 个采样，'
            f'CPU 最高 {max(s["cpu_pct"] for s in recent)}%，'
            f'内存使用率最高 {max(s["mem_pct"] for s in recent)}%。')


if __name__ == "__main__":
    question = sys.stdin.read(501).strip()
    if not 1 <= len(question) <= 500:
        sys.exit("请输入 1 到 500 字的问题。")
    try:
        print(answer(choose(question)))
    except (OSError, HTTPException, KeyError, ValueError, RuntimeError, IndexError, TypeError) as exc:
        sys.exit(f"查询失败，未执行设备操作。{exc}")
