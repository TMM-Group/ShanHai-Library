"""Local page recognition adapters. Inputs are rendered pages, never library paths."""
import base64
import contextlib
import html
import http.client
import io
import json
import os
from pathlib import Path
import queue
import re
import secrets
import subprocess
import threading
import unicodedata
from zipfile import BadZipFile, ZipFile

PORTS = {"mineru": 8003, "dtocr": 8080, "paddle": 8081}
LABELS = {"local": "RapidOCR", "mineru": "MinerU", "dtocr": "DT-OCR", "paddle": "PaddleOCR-VL"}
TIMEOUT = 180
MAX_RESPONSE = 16 * 1024 * 1024
MAX_PAGE_TEXT = 500000


class EngineError(ValueError):
    """Safe to display locally. Never include response bodies, paths or tokens."""


def settings(engine, port):
    if not isinstance(engine, str) or engine not in LABELS:
        raise EngineError("未知的解析引擎。")
    if engine == "local" or (type(port) is int and port == 0):
        return 0
    if type(port) is not int or not 1024 <= port <= 65535 or port in (18765, 18766):
        raise EngineError("请填写 1024–65535 范围内的解析服务端口。")
    return port


def render(page):
    length = max(page.get_size())
    if not 0 < length < 100000:
        raise EngineError("页面尺寸异常。")
    stream = io.BytesIO()
    with contextlib.closing(page.render(scale=min(3.0, 2048 / length))) as bitmap:
        bitmap.to_pil().save(stream, format="PNG")
    return stream.getvalue()


def sample():
    from PIL import Image, ImageDraw, ImageFont
    sample = Image.new("RGB", (980, 400), "white")
    draw = ImageDraw.Draw(sample)
    draw.text((80, 95), "ShanHai Library", fill="black", font=ImageFont.load_default(size=54))
    draw.text((80, 205), "VASP cutoff energy 520 eV", fill="black", font=ImageFont.load_default(size=44))
    stream = io.BytesIO()
    sample.save(stream, format="PNG")
    return stream.getvalue()


def multipart(png, fields):
    sep = ("ShanHai-" + secrets.token_hex(16)).encode("ascii")
    body = b""
    for key, value in fields.items():
        body += b"--" + sep + b'\r\nContent-Disposition: form-data; name="' + key.encode() + b'"\r\n\r\n' + value.encode() + b"\r\n"
    body += b"--" + sep + b'\r\nContent-Disposition: form-data; name="file"; filename="page.png"\r\nContent-Type: image/png\r\n\r\n'
    return body + png + b"\r\n--" + sep + b"--\r\n", "multipart/form-data; boundary=" + sep.decode()


def request(engine, port, png):
    settings(engine, port)
    if engine == "paddle":
        path = "/layout-parsing"
        data = json.dumps(dict(file=base64.b64encode(png).decode(), fileType=1,
                               visualize=False, returnMarkdownImages=False)).encode()
        mime = "application/json"
    elif engine == "dtocr":
        path = "/parse"
        data, mime = multipart(png, {})
    elif engine == "mineru":
        path = "/v1/file_parse"
        data, mime = multipart(png, dict(ocr_mode="ocr", output_formats="default", wait_timeout="160"))
    else:
        raise EngineError("引擎配置无效。")
    # Fixed loopback target. http.client ignores system proxies and never follows redirects.
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=4)
    try:
        conn.connect()
        conn.sock.settimeout(TIMEOUT)
        conn.request("POST", path, data, {"Content-Type": mime, "Connection": "close"})
        with conn.getresponse() as response:
            if response.status == 202:
                raise EngineError("服务尚未完成解析，请稍后重试或减少处理页数。")
            if response.status != 200:
                raise EngineError(f"本机服务响应 HTTP {response.status}，请检查服务类型和端口。")
            raw = response.read(MAX_RESPONSE + 1)
            if len(raw) > MAX_RESPONSE:
                raise EngineError("单页返回内容过大。")
            return unpack(engine, raw)
    except TimeoutError:
        raise EngineError("本机模型响应超时，已保留原索引。") from None
    except (OSError, http.client.HTTPException):
        raise EngineError(f"无法连接 {LABELS[engine]}，请检查本机端口 {port} 及服务状态。") from None
    finally:
        conn.close()


def unpack(engine, raw):
    try:
        if engine == "mineru":
            # Read just the Markdown in memory. Never extract archive members.
            with ZipFile(io.BytesIO(raw)) as z:
                matches = [i for i in z.infolist() if i.filename.rsplit("/", 1)[-1] == "markdown.md"]
                if len(matches) != 1 or matches[0].file_size > 2 * MAX_PAGE_TEXT:
                    raise ValueError()
                return z.read(matches[0]).decode("utf-8-sig")
        data = json.loads(raw)
        if engine == "dtocr":
            page, = data["pages"]
            lines = []
            for b in page["blocks"]:
                val = b.get("content")
                if not isinstance(val, str) or not val.strip():
                    continue
                if b.get("type") in ("formula", "equation", "display_formula"):
                    val = "$$" + val.strip("$") + "$$"
                if b.get("type") == "table" and "<table" not in val.lower():
                    val = "<table>" + val + "</table>"
                lines.append(val)
            return "\n".join(lines)
        if engine == "paddle" and data.get("errorCode", 0) == 0:
            item, = data["result"]["layoutParsingResults"]
            text = item["markdown"]["text"]
            if isinstance(text, str):
                return text
        raise ValueError()
    except (BadZipFile, ValueError, TypeError, IndexError, KeyError, AttributeError, RuntimeError, OverflowError):
        raise EngineError("返回格式不符合引擎的单页协议，请核对版本与端口。") from None


TABLE = re.compile(r"<table\b[^>]*>.*?</table\s*>|(?:^[ \t]*\|[^\n]*\|[ \t]*(?:\n|$)){2,}", re.I | re.S | re.M)
MATH = re.compile(r"\$\$(.+?)\$\$|\\\[(.+?)\\\]|\\\((.+?)\\\)|(?<!\\)\$([^$\n]{1,2000})\$", re.S)


def plain(s):
    s = re.sub(r"!\[[^\]]*\]\([^)\n]*\)|<img\b[^>]*>", " ", s, flags=re.I)
    s = re.sub(r"</?(?:table|tbody|thead|tr|td|th|p|div|br|span)\b[^>]*>", " ", s, flags=re.I)
    s = re.sub(r"</?(?:sub|sup|i|b|em|strong)>", "", s, flags=re.I)
    s = re.sub(r"<(?:[fulxe]cel|nl|row|cell)>", " ", s, flags=re.I)
    # Inline TeX delimiters may surround just the chemical subscript (BaTiO\(3\)).
    s = re.sub(r"\\[()\[\]]", "", s)
    s = re.sub(r"\\[,;!]", " ", s)
    s = re.sub(r"\\(?:mathrm|mathbf|mathit|textrm|text|ce|operatorname)\s*\{([^{}]+)\}", r"\1", s)
    s = re.sub(r"_\s*\{\s*([+\-0-9.]+)\s*\}", r"\1", s)
    s = re.sub(r"_\s*(?=\d)", "", s)
    s = re.sub(r"\^\s*\{\s*([+\-0-9.]+)\s*\}", r"^\1", s)
    s = re.sub(r"\\tag\s*\{[^\n{}]*\}", " ", s)
    s = re.sub(r"\\(?:left|right)\b", "", s).replace(r"\times", " × ").replace(r"\pm", " ± ")
    s = re.sub(r"\\(?:mathrm|mathbf|text|ce)\b|[{}$]", "", s)
    s = re.sub(r"(?m)^[ \t]*#+\s*", "", s)
    return unicodedata.normalize("NFKC", html.unescape(s)).strip()


def sections(markdown):
    if not isinstance(markdown, str) or len(markdown) > MAX_PAGE_TEXT:
        raise EngineError("解析结果尺寸不正确。")
    tables = "\n".join(plain(m[0]) for m in TABLE.finditer(markdown))
    maths = "\n".join(plain(m[0]) for m in MATH.finditer(markdown)
                      if not (m.start() and markdown[m.start()-1].isalpha() and
                              re.fullmatch(r"\d+", plain(m[0]))))
    return plain(markdown), tables, maths


def mineru_exe(data):
    # The interpreter is configured by the local operator, never by the browser.
    home = Path(os.environ.get("SHANHAI_MINERU_HOME") or Path(__file__).resolve().parents[1] / "data" / "engines")
    return home / "mineru" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


@contextlib.contextmanager
def session(data, engine, port, cancelled=None):
    port = settings(engine, port)
    if port:
        yield lambda png: request(engine, port, png)
        return
    if engine == "local":
        import numpy as np
        from PIL import Image
        from rapidocr_onnxruntime import RapidOCR
        model = RapidOCR(use_angle_cls=False, intra_op_num_threads=1, inter_op_num_threads=1)
        def read(png):
            with Image.open(io.BytesIO(png)) as image:
                rows, _ = model(np.asarray(image.convert("RGB"))[:, :, ::-1].copy())
            return "\n".join(r[1] for r in rows or [])
        yield read
        return

    if engine in ("dtocr", "paddle"):
        with worker_process(data, "layout", cancelled) as layout, worker_process(data, engine, cancelled) as read:
            yield lambda png: read(png, layout(png))
    else:
        with worker_process(data, engine, cancelled) as read:
            yield read


@contextlib.contextmanager
def worker_process(data, engine, cancelled):
    exe = mineru_exe(data)
    if engine in ("dtocr", "paddle"):
        exe = exe.parents[2] / "vision" / exe.relative_to(exe.parents[1])
    if not exe.is_file():
        raise EngineError("缺少离线推理环境。可改用本机 HTTP 服务。")
    home = exe.parents[2] / "mineru-models"
    env = {k: v for k, v in os.environ.items()
           if k.upper() in ("USERNAME", "USER", "SYSTEMROOT", "WINDIR", "PATH", "USERPROFILE", "LOCALAPPDATA", "APPDATA",
                            "TEMP", "TMP", "PROGRAMDATA", "COMSPEC", "PATHEXT", "NUMBER_OF_PROCESSORS")}
    env.update(MINERU_HOME=str(home), MINERU_MODEL_SOURCE="local", MINERU_MODEL_SMALL_BACKEND="onnx",
               MINERU_MODEL_ONNX_DEVICE="cpu", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
               HF_HUB_DISABLE_TELEMETRY="1", OMP_NUM_THREADS="4")
    worker = Path(__file__).with_name("mineru_worker.py")
    proc = subprocess.Popen([str(exe), "-I", "-B", "-X", "utf8", str(worker), engine], cwd=worker.parent, env=env,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    replies = queue.Queue()
    def collect():
        try:
            for line in proc.stdout:
                if line.startswith(b"SHANHAI "):
                    replies.put(json.loads(line[8:]))
        finally:
            replies.put(None)
    reader = threading.Thread(target=collect, daemon=True)
    reader.start()
    def parse(png, boxes=None):
        def write():
            try:
                proc.stdin.write(base64.b64encode(png)+b" "+json.dumps(boxes).encode()+b"\n")
                proc.stdin.flush()
            except (OSError, ValueError):
                replies.put(None)
        sender = threading.Thread(target=write, daemon=True)
        sender.start()
        for _ in range(900 if engine in ("dtocr", "paddle") else TIMEOUT):
            if cancelled and cancelled.is_set():
                proc.kill()
                raise EngineError("任务已停止。")
            try:
                result = replies.get(timeout=1)
            except queue.Empty:
                continue
            if not result or "value" not in result:
                raise EngineError("本机模型未完成解析，请检查权重、内存和运行环境。")
            return result["value"]
        proc.kill()
        raise EngineError("单页识别超时，已保留原索引。")
    try:
        yield parse
    finally:
        with contextlib.suppress(OSError):
            proc.stdin.close()
        try:
            proc.wait(timeout=4)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        reader.join(timeout=2)
        proc.stdout.close()
