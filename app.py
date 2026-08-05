import base64
import json
import os
import posixpath
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

WEB = Path(os.getenv("WEB_DIR", Path(__file__).with_name("dist"))).resolve()
URL = os.getenv("NEXTCLOUD_URL", "").rstrip("/")
USER = os.getenv("NEXTCLOUD_USER", "")
PASSWORD = os.getenv("NEXTCLOUD_PASSWORD", "")
LIMIT = int(os.getenv("MAX_FILE_BYTES", 2097152))
ROOT = f"{URL}/remote.php/dav/files/{urllib.parse.quote(USER,safe='')}"


def clean(raw):
    # 统一把用户输入归一化，避免 Windows 分隔符、编码和多余层级影响路径判断。
    p = posixpath.normpath(urllib.parse.unquote(raw).replace("\\", "/").lstrip("/"))
    if p in (".", ""):
        return ""
    if p == ".." or p.startswith("../"):
        raise ValueError("路径不合法")
    return p


def dav(method, path, body=None, headers=None):
    # 统一封装 Nextcloud WebDAV 请求，所有文件操作都走这里。
    path = "/".join(urllib.parse.quote(x, safe="") for x in clean(path).split("/") if x)
    token = base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode()
    req = urllib.request.Request(
        f"{ROOT}/{path}", data=body, headers={"Authorization": f"Basic {token}", **(headers or {})}, method=method
    )
    return urllib.request.urlopen(req, timeout=30)


class Handler(SimpleHTTPRequestHandler):
    def out(self, status, data):
        # 统一输出 JSON 响应，前端可以直接消费。
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def fail(self, status, msg):
        self.out(status, {"error": msg})

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        p = urllib.parse.parse_qs(u.query).get("path", [""])[0]
        # /api/files 返回目录列表，/api/file 返回单个文件内容。
        if u.path == "/api/files":
            return self.ls(p)
        if u.path == "/api/file":
            return self.read(p)
        super().do_GET()

    def do_PUT(self):
        u = urllib.parse.urlparse(self.path)
        if u.path != "/api/file":
            return self.fail(404, "接口不存在")
        self.write(urllib.parse.parse_qs(u.query).get("path", [""])[0])

    def ls(self, path):
        try:
            path = clean(path)
            # 只请求当前层级的资源信息，按目录优先、名称排序。
            xml = b'<d:propfind xmlns:d="DAV:"><d:prop><d:resourcetype/><d:getcontentlength/></d:prop></d:propfind>'
            with dav("PROPFIND", path, xml, {"Depth": "1", "Content-Type": "application/xml"}) as r:
                root = ET.fromstring(r.read())
            items = []
            for n in root.findall("{DAV:}response")[1:]:
                href = urllib.parse.unquote(n.findtext("{DAV:}href", "")).rstrip("/")
                name = href.rsplit("/", 1)[-1]
                prop = n.find(".//{DAV:}prop")
                folder = prop is not None and prop.find("{DAV:}resourcetype/{DAV:}collection") is not None
                size = prop.findtext("{DAV:}getcontentlength", "0") if prop is not None else "0"
                items.append(
                    {
                        "name": name,
                        "path": posixpath.join(path, name),
                        "type": "directory" if folder else "file",
                        "size": int(size or 0),
                    }
                )
            items.sort(key=lambda x: (x["type"] != "directory", x["name"].lower()))
            self.out(200, items)
        except Exception as e:
            self.problem(e)

    def read(self, path):
        try:
            path = clean(path)
            # 文件读取按上限截断，避免一次性拉取过大的内容。
            with dav("GET", path) as r:
                body = r.read(LIMIT + 1)
            if len(body) > LIMIT:
                return self.fail(413, "文件过大")
            self.out(200, {"path": path, "content": body.decode()})
        except UnicodeDecodeError:
            self.fail(415, "只支持 UTF-8 文本文件")
        except Exception as e:
            self.problem(e)

    def write(self, path):
        try:
            length = int(self.headers.get("Content-Length", 0))
            # 请求体和文件内容都要限流，防止单次写入过大。
            if length > LIMIT * 2:
                return self.fail(413, "请求过大")
            content = json.loads(self.rfile.read(length)).get("content")
            if not isinstance(content, str):
                return self.fail(400, "content 必须是字符串")
            body = content.encode()
            if len(body) > LIMIT:
                return self.fail(413, "文件过大")
            with dav("PUT", path, body, {"Content-Type": "text/plain; charset=utf-8"}):
                pass
            self.out(200, {"ok": True})
        except Exception as e:
            self.problem(e)

    def problem(self, e):
        # 把底层 HTTP / 网络异常映射成更适合前端展示的中文错误。
        if isinstance(e, urllib.error.HTTPError):
            return self.fail(
                e.code if e.code < 500 else 502,
                {401: "Nextcloud 认证失败", 403: "没有访问权限", 404: "文件或目录不存在"}.get(
                    e.code, f"Nextcloud HTTP {e.code}"
                ),
            )
        if isinstance(e, urllib.error.URLError):
            return self.fail(502, "无法连接 Nextcloud")
        self.fail(400, str(e))

    def translate_path(self, path):
        # 静态资源只允许从 web/ 下读取，其他路径回落到首页。
        p = urllib.parse.urlparse(path).path
        t = (WEB / ("index.html" if p == "/" else p.lstrip("/"))).resolve()
        return str(t if t == WEB or WEB in t.parents else WEB / "index.html")


if __name__ == "__main__":
    if not all((URL, USER, PASSWORD)):
        raise SystemExit("请设置 NEXTCLOUD_URL、NEXTCLOUD_USER、NEXTCLOUD_PASSWORD")
    ThreadingHTTPServer(("0.0.0.0", 13304), Handler).serve_forever()
