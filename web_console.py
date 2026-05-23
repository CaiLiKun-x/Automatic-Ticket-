import json
import os
import subprocess
import threading
from pathlib import Path

from flask import Flask, jsonify, render_template, request

import tools


ROOT_DIR = Path(__file__).resolve().parent
CONFIG_PATH = ROOT_DIR / "config.json"
EXAMPLE_CONFIG_PATH = ROOT_DIR / "config.example.json"
LOG_PATH = ROOT_DIR / "run.log"

app = Flask(__name__)
process_lock = threading.Lock()
run_process = None
login_process = None


def load_json_file(path):
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def example_config():
    data = load_json_file(EXAMPLE_CONFIG_PATH)
    driver_path = data.get("driver_path")
    if driver_path == "selenium_manager":
        data["driver_path"] = ""
        driver_path = ""
    if driver_path and not os.path.exists(driver_path):
        data["driver_path"] = ""
        driver_path = ""
    if not driver_path:
        default_driver = tools.detect_default_driver_path()
        if default_driver:
            data["driver_path"] = default_driver
    return data


def load_effective_config():
    config = example_config()
    config.update(load_json_file(CONFIG_PATH))
    driver_path = config.get("driver_path")
    if driver_path == "selenium_manager":
        config["driver_path"] = ""
        driver_path = ""
    if driver_path and not os.path.exists(driver_path):
        config["driver_path"] = ""
        driver_path = ""
    if not driver_path:
        default_driver = tools.detect_default_driver_path()
        if default_driver:
            config["driver_path"] = default_driver
    return config


def normalize_config(payload):
    viewer_value = payload.get("viewer", [])
    if isinstance(viewer_value, str):
        viewer = [name.strip() for name in viewer_value.replace(",", "\n").splitlines() if name.strip()]
    else:
        viewer = [str(name).strip() for name in viewer_value if str(name).strip()]

    def parse_int(name, default=0):
        value = payload.get(name, default)
        if value in ("", None):
            return default
        if isinstance(value, (int, float)):
            return int(float(value))
        text = str(value).strip().replace(",", "")
        return int(float(text))

    driver_path = str(payload.get("driver_path", "")).strip()
    if driver_path in ("selenium_manager", "Selenium Manager (自动管理)"):
        driver_path = ""
    if driver_path and not os.path.exists(driver_path):
        driver_path = ""
    if not driver_path:
        default_driver = tools.detect_default_driver_path()
        if default_driver:
            driver_path = default_driver

    return {
        "item_query": str(payload.get("item_query", "")).strip(),
        "login_id": str(payload.get("login_id", "")).strip(),
        "login_password": str(payload.get("login_password", "")).strip(),
        "item_id": parse_int("item_id"),
        "viewer": viewer,
        "buy_nums": parse_int("buy_nums"),
        "ticket_price": parse_int("ticket_price"),
        "driver_path": driver_path,
    }


def save_config(config):
    with CONFIG_PATH.open("w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def process_env():
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    return env


def tail_log(path, limit=12000):
    if not path.exists():
        return ""
    text = path.read_text(encoding="utf-8", errors="replace")
    return text[-limit:]


def build_script_command(mode, config):
    python_bin = ROOT_DIR / ".venv" / "bin" / "python"
    executable = str(python_bin if python_bin.exists() else "python3")
    command = [executable, str(ROOT_DIR / "Automatic_ticket_purchase.py"), "--config", str(CONFIG_PATH)]
    if mode:
        command.extend(["--mode", mode])
    if config.get("driver_path"):
        command.extend(["--driver-path", config["driver_path"]])
    return command


def build_login_command(mode, config):
    python_bin = ROOT_DIR / ".venv" / "bin" / "python"
    executable = str(python_bin if python_bin.exists() else "python3")
    command = [
        executable,
        str(ROOT_DIR / "Automatic_ticket_purchase.py"),
        "--config",
        str(CONFIG_PATH),
        "--login-only",
        "--mode",
        mode,
    ]
    if config.get("driver_path"):
        command.extend(["--driver-path", config["driver_path"]])
    return command


def current_process_status():
    global run_process
    with process_lock:
        proc = run_process
        if proc is None:
            return {"running": False, "pid": None, "returncode": None, "output": tail_log(LOG_PATH)}
        returncode = proc.poll()
        running = returncode is None
        if not running:
            run_process = None
        return {
            "running": running,
            "pid": proc.pid,
            "returncode": returncode,
            "output": tail_log(LOG_PATH),
        }


def current_login_status():
    global login_process
    with process_lock:
        proc = login_process
        if proc is None:
            return {
                "running": False,
                "pid": None,
                "returncode": None,
                "output": tail_log(LOG_PATH),
                "cookies_valid": tools.has_valid_cookies(),
            }
        returncode = proc.poll()
        running = returncode is None
        if not running:
            login_process = None
        return {
            "running": running,
            "pid": proc.pid,
            "returncode": returncode,
            "output": tail_log(LOG_PATH),
            "cookies_valid": tools.has_valid_cookies(),
        }


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/state")
def api_state():
    config = load_effective_config()
    state = current_process_status()
    login_state = current_login_status()
    driver_path = config.get("driver_path")
    if driver_path == "selenium_manager":
        display_driver_path = "Selenium Manager (自动管理)"
    else:
        display_driver_path = driver_path or "未检测到"

    return jsonify(
        {
            "config": config,
            "status": state,
            "login": login_state,
            "system": {
                "browser_candidates": tools.detect_browser_binaries(),
                "node_path": tools.detect_node_runtime(),
                "default_driver_path": display_driver_path,
            },
        }
    )


@app.post("/api/config")
def api_save_config():
    try:
        payload = request.get_json(force=True) or {}
        config = normalize_config(payload)
        save_config(config)
        return jsonify({"ok": True, "config": config, "path": str(CONFIG_PATH)})
    except Exception as exc:
        return jsonify({"ok": False, "message": str(exc)}), 400


@app.post("/api/ticket/resolve")
def api_ticket_resolve():
    payload = request.get_json(force=True) or {}
    try:
        item_query = payload.get("item_query") or payload.get("item_id")
        ticket_data = tools.fetch_ticket_options(item_query)
        return jsonify({"ok": True, "ticket": ticket_data})
    except Exception as exc:
        return jsonify({"ok": False, "message": str(exc)}), 400


@app.get("/api/customers")
def api_customers():
    try:
        cookies = tools.load_cookies()
        customers = tools.fetch_customer_list(cookies)
        return jsonify({"ok": True, "customers": customers})
    except Exception as exc:
        return jsonify({"ok": False, "message": str(exc)}), 400


@app.post("/api/doctor")
def api_doctor():
    try:
        payload = request.get_json(force=True) or {}
        config = normalize_config(payload) if payload else load_effective_config()
        save_config(config)
        report = tools.run_doctor(config=config, driver_path=config.get("driver_path"))
        return jsonify(
            {
                "ok": all(item["ok"] for item in report),
                "report": report,
                "output": "\n".join(
                    "[{}] {} {}".format("OK" if item["ok"] else "FAIL", item["name"], item["detail"]) for item in report
                ),
            }
        )
    except Exception as exc:
        return jsonify({"ok": False, "message": str(exc)}), 400


@app.post("/api/run/start")
def api_run_start():
    global run_process
    try:
        payload = request.get_json(force=True) or {}
        config = normalize_config(payload)
        mode = str(payload.get("mode", "account")).strip() or "account"
        save_config(config)
    except Exception as exc:
        return jsonify({"ok": False, "message": str(exc)}), 400

    with process_lock:
        if run_process is not None and run_process.poll() is None:
            return jsonify({"ok": False, "message": "已有脚本正在运行"}), 409

        if LOG_PATH.exists():
            LOG_PATH.unlink()

        log_handle = LOG_PATH.open("w", encoding="utf-8")
        run_process = subprocess.Popen(
            build_script_command(mode, config),
            cwd=str(ROOT_DIR),
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            text=True,
            env=process_env(),
        )

    return jsonify({"ok": True, "pid": run_process.pid, "command": build_script_command(mode, config)})


@app.get("/api/run/status")
def api_run_status():
    return jsonify(current_process_status())


@app.post("/api/run/stop")
def api_run_stop():
    global run_process
    with process_lock:
        if run_process is None or run_process.poll() is not None:
            run_process = None
            return jsonify({"ok": True, "message": "当前没有运行中的脚本"})
        run_process.terminate()
        return jsonify({"ok": True, "message": "已发送停止信号"})


@app.post("/api/login/qr/start")
def api_login_qr_start():
    global login_process
    payload = request.get_json(force=True) or {}
    config = normalize_config(payload)
    save_config(config)

    with process_lock:
        if login_process is not None and login_process.poll() is None:
            return jsonify({"ok": False, "message": "扫码登录流程已经在运行"}), 409

        if LOG_PATH.exists():
            LOG_PATH.unlink()

        log_handle = LOG_PATH.open("w", encoding="utf-8")
        login_process = subprocess.Popen(
            build_login_command("qr", config),
            cwd=str(ROOT_DIR),
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            text=True,
            env=process_env(),
        )

    return jsonify({"ok": True, "pid": login_process.pid, "command": build_login_command("qr", config)})


@app.get("/api/login/status")
def api_login_status():
    return jsonify(current_login_status())


@app.post("/api/login/stop")
def api_login_stop():
    global login_process
    with process_lock:
        if login_process is None or login_process.poll() is not None:
            login_process = None
            return jsonify({"ok": True, "message": "当前没有运行中的扫码登录流程"})
        login_process.terminate()
        return jsonify({"ok": True, "message": "已发送停止信号"})


@app.post("/api/login/clear")
def api_login_clear():
    cookie_path = ROOT_DIR / "cookies.pkl"
    if cookie_path.exists():
        cookie_path.unlink()
    return jsonify({"ok": True, "message": "已清除本地 cookies"})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5050, debug=False)
