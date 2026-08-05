# Nextcloud WebDAV Markdown 编辑器

通过 Nextcloud WebDAV 浏览目录, 打开 UTF-8 文本文件并在线保存. Markdown 文件使用 ByteMD 编辑, 支持实时预览, GFM, 代码高亮和可持久化的编辑区暗色主题; 其他文本文件仍使用纯文本编辑器. 凭据只由后端使用, 不会发送到浏览器.

## 架构

项目采用 "浏览器单页前端 + Python 同源 API 代理 + Nextcloud WebDAV" 的三层结构. 后端同时提供前端静态产物和 JSON API, 因此浏览器不需要直接跨域访问 Nextcloud.

```mermaid
flowchart LR
 S[Python HTTP 服务] -->|HTML / JS / CSS| A
 A -->|GET /api/files<br>GET /api/file<br>PUT /api/file| S
 S -->|PROPFIND / GET / PUT<br>Basic Auth| N[Nextcloud WebDAV]
 B[Node + Vite 构建阶段] -->|dist/ 静态产物| S

 subgraph Browser[前端]
 A[app.js 状态与交互]
 F[文件浏览器]
 M[ByteMD Markdown 编辑器]
 T[纯文本编辑器]
 A --> F
 A --> M
 A --> T
 end
```

### 组件职责

| 组件           | 实现                          | 职责                                                                  |
| -------------- | ----------------------------- | --------------------------------------------------------------------- |
| 页面结构       | `web/index.html`              | 定义顶部操作区, 目录列表, ByteMD 容器和纯文本编辑器                   |
| 前端状态与交互 | `web/app.js`                  | 调用后端 API, 管理当前目录, 文件内容, 未保存状态, 快捷键和主题选择    |
| Markdown 编辑  | ByteMD + GFM + Highlight.js   | 编辑 Markdown, 生成实时预览, 支持 GFM 语法和代码高亮                  |
| 样式与主题     | `web/style.css`               | 页面布局, 响应式显示, ByteMD 亮/暗色覆盖和纯文本编辑器配色            |
| HTTP 与 API 层 | `app.py` 中的 `Handler`       | 提供 `dist/` 静态文件, 路由 API, 将后端异常转换为 JSON 错误           |
| WebDAV 适配层  | `app.py` 中的 `dav()`         | 规范化并编码路径, 在服务端注入 Nextcloud Basic Auth, 发出 WebDAV 请求 |
| 容器编排       | `Dockerfile` + `compose.yaml` | 构建前端, 生成最终 Python 运行镜像, 注入配置并映射本机端口            |

### 请求与数据流

1. 浏览目录: 前端请求 `GET /api/files?path=...`, 后端向 Nextcloud 发送深度为 1 的 `PROPFIND`, 再将 XML 资源信息转换为按目录优先排序的 JSON 列表.
2. 打开文件: 前端请求 `GET /api/file?path=...`, 后端使用 WebDAV `GET` 读取内容, 校验文件大小和 UTF-8 编码后返回 JSON.
3. 选择编辑器: 前端按扩展名将 `.md`, `.markdown`, `.mdown` 和 `.mkd` 交给 ByteMD, 其他 UTF-8 文本交给 `<textarea>`.
4. 保存文件: 前端通过 `PUT /api/file?path=...` 提交 JSON, 后端校验请求和编码后使用 WebDAV `PUT` 覆盖原文件.

### HTTP API

| 方法  | 路径         | 请求                                                | 成功响应                                        |
| ----- | ------------ | --------------------------------------------------- | ----------------------------------------------- |
| `GET` | `/api/files` | 查询参数 `path`                                     | 目录项数组, 包含 `name`, `path`, `type`, `size` |
| `GET` | `/api/file`  | 查询参数 `path`                                     | `{ "path": "...", "content": "..." }`           |
| `PUT` | `/api/file`  | 查询参数 `path`, JSON 请求体 `{ "content": "..." }` | `{ "ok": true }`                                |

所有 API 错误统一返回 `{ "error": "..." }`. Nextcloud 的认证失败, 权限不足和资源不存在会转换为对应的 HTTP 状态码与中文错误信息.

### 构建与运行时

Docker 使用两阶段构建:

1. `node:24-alpine` 通过 `npm ci` 安装锁定依赖, Vite 将 `web/` 构建到 `dist/`.
2. `python:3.12-alpine` 只复制 `app.py` 和前端产物, 不在运行镜像中包含 Node.js 工具链.
3. Python `ThreadingHTTPServer` 监听容器内的 `0.0.0.0:13304`, Compose 将宿主机的 `13304` 端口映射到该端口.

### 目录结构

```text
.
├── app.py # Python 静态服务, JSON API 和 WebDAV 客户端
├── web/
│ ├── index.html # 页面结构和编辑器挂载点
│ ├── app.js # ByteMD 集成, 文件操作和前端状态
│ └── style.css # 布局, 响应式与亮/暗色主题
├── package.json # 前端依赖和 Vite 构建命令
├── package-lock.json # npm 锁定依赖
├── Dockerfile # Node 构建 + Python 运行的多阶段镜像
├── compose.yaml # 运行配置, 环境变量和端口映射
└── .env.example # Nextcloud 配置示例
```

`node_modules/` 和 `dist/` 都是生成目录, 不纳入版本控制.

## 配置

| 环境变量             | 必需 | 默认值           | 说明                                               |
| -------------------- | ---- | ---------------- | -------------------------------------------------- |
| `NEXTCLOUD_URL`      | 是   | 无               | Nextcloud 根地址, 例如 `https://cloud.example.com` |
| `NEXTCLOUD_USER`     | 是   | 无               | Nextcloud 用户名                                   |
| `NEXTCLOUD_PASSWORD` | 是   | 无               | Nextcloud 应用密码                                 |
| `MAX_FILE_BYTES`     | 否   | `2097152`        | 可读写的单文件最大字节数, 默认 2 MiB               |
| `WEB_DIR`            | 否   | 项目下的 `dist/` | 后端提供的前端静态产物目录                         |

## 启动

1. 将 `.env.example` 复制为 `.env`, 填写 Nextcloud 地址, 用户名和应用密码 (在 Nextcloud "个人设置 → 安全" 中创建) .
2. 运行 `docker compose up -d --build`.
3. 打开 <http://127.0.0.1:13304>.

如果不使用 Docker, 先运行 `npm ci && npm run build`, 再配置环境变量并运行 `python app.py`.

## 安全与限制

- Compose 当前使用 `13304:13304` 端口映射, 默认可能在宿主机所有网络接口上监听. 如果只允许本机访问, 应改为 `127.0.0.1:13304:13304`; 如需对外提供服务, 应在前方配置带 HTTPS 和访问控制的反向代理.
- Nextcloud 凭据只存在于后端环境变量和服务端 WebDAV 请求中, 不会发送给浏览器. 不要提交 `.env`, 建议使用 Nextcloud 应用密码.
- 后端会规范化用户输入路径并拒绝向上穿越; 静态资源也被限制在 `WEB_DIR` 下.
- 当前只支持 UTF-8 文本和已存在文件的覆盖保存, 暂不支持新建, 删除, 重命名, 图片上传和并发冲突检测.
- 默认单文件上限为 2 MiB; 读取, JSON 请求体和写入内容都会在后端校验大小.
