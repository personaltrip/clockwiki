# 钟楼百科镜像站

[钟楼百科](https://clocktower-wiki.gstonegames.com) 的静态镜像，支持离线浏览，通过 Docker 一键部署。

## 快速开始

### Docker 一键部署（推荐）

直接从 Docker Hub 拉取并运行：

```bash
docker run -d -p 8080:80 --restart unless-stopped steammilk/clocktower-wiki-mirror:latest
```

访问 [http://localhost:8080](http://localhost:8080)

### 从源码构建

#### 1. 克隆仓库

```bash
git clone https://github.com/personaltrip/clockwiki.git
cd clockwiki
```

#### 2. 安装依赖

```bash
pip3 install requests beautifulsoup4
```

#### 3. 爬取内容

首次运行，完整爬取所有页面（约 25 分钟）：

```bash
python3 wiki_mirror.py
```

#### 4. 本地构建镜像

```bash
docker build -t clocktower-wiki-mirror:latest .
docker run -d -p 8080:80 --restart unless-stopped clocktower-wiki-mirror:latest
```

访问 [http://localhost:8080](http://localhost:8080)

### Docker Compose

```bash
docker compose up -d
```

---

## 更新内容

与源站同步（只重新下载有变动的页面）：

```bash
python3 update_mirror.py
```

强制全量重新下载：

```bash
python3 update_mirror.py --force
```

---

## 项目结构

```
.
├── mirror_lib.py       # 核心处理逻辑（链接重写、资源下载、页面 patch）
├── wiki_mirror.py      # 首次全量爬取
├── update_mirror.py    # 增量更新
├── postprocess.py      # 重新应用 patch（处理逻辑变更时用）
├── Dockerfile          # Docker 镜像构建
├── docker-compose.yml  # Docker Compose 部署配置
├── nginx.conf          # Nginx 静态服务配置
└── mirror/             # 生成的静态文件（不纳入版本控制）
    ├── index.html      # 重定向到首页
    ├── search.html     # 客户端搜索页
    ├── search_index.json
    ├── pages/          # 所有 wiki 页面 HTML
    ├── assets/         # 图片、CSS、JS
    ├── skins/          # 皮肤资源
    ├── resources/      # MediaWiki 资源
    └── w/              # 字体等静态资源
```

## 技术说明

- **页面发现**：从首页出发 BFS 爬取所有内部链接
- **增量更新**：对比 `wgCurRevisionId` 检测页面变动，只重新下载有变化的页面
- **JS bundle**：MediaWiki 的动态 JS bundle 已预下载为 `assets/mw_bundle.js`，`startup.js` 中的 `addScript` 函数被 patch 以拦截 `/load.php` 请求，完全离线可用
- **搜索**：基于 [Fuse.js](https://fusejs.io/) 的客户端模糊搜索，无需后端

## 端口

默认监听 `8080`，修改 `docker-compose.yml` 中的端口映射可更改。
