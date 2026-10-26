# 单学区 PDF 工具

把单所学校的 GeoJSON 学区边界叠加到天地图上，生成一页 A4 横版 PDF。
适用于中学和小学；一个文件内的所有多边形会作为同一学校绘制。

## 客户如何使用

1. Windows 双击 `启动单学区PDF工具.bat`；macOS 双击 `启动单学区PDF工具.command`。
2. 浏览器自动打开 `http://127.0.0.1:5051`。
3. 选择或拖入单所学校的 `.geojson` / `.json` 文件。
4. 填写自己的天地图**服务端 Key**（多个 Key 可换行填写）。
5. 默认设置即可使用，也可调整底图、清晰度、视野外扩距离和地图文字。
6. 点击“生成学区 PDF”，完成后点击“下载 PDF”。

首次加载底图可能耗时数分钟。生成期间保持启动窗口开启；关闭窗口即可停止服务。
刷新页面会恢复当前浏览器标签页的任务进度；服务重启后请重新生成。

## 首次安装（交付人员操作一次）

需要 Python 3.10 或以上版本。建议 Python 3.12，使用独立虚拟环境。
在项目根目录打开终端，执行：

Windows：

```bat
python -m venv .venv-pdf
.venv-pdf\Scripts\python -m pip install -r python-tools\requirements-pdf.txt
```

macOS / Linux：

```bash
python3 -m venv .venv-pdf
.venv-pdf/bin/python -m pip install -r python-tools/requirements-pdf.txt
```

macOS 如文件未获得执行权限，在项目根目录执行：

```bash
chmod +x python-tools/启动单学区PDF工具.command
```

Linux 可用 `bash python-tools/启动单学区PDF工具.command` 启动。

也可直接运行：

```bash
.venv-pdf/bin/python python-tools/pdf_web.py --no-browser
```

端口冲突时加 `--port 5052`，然后访问对应端口。该工具独立于项目根目录的 `server.py`，不需要 PostgreSQL。纯静态 HTTP 服务无法执行 PDF 转换，不能直接双击 HTML 使用。

## 输入与输出

- 单文件上限 20 MB；输入需含有效的 Polygon / MultiPolygon。
- 推荐 WGS84（EPSG:4326）的标准 GeoJSON；声明其他有效 CRS 时会转换为 WGS84。未声明 CRS 时按 WGS84 处理。
- 学校名称取第一个非空 `name` 属性；缺少名称时使用输出文件名。请在文件内填写 `name`，以便正确标注学校名称。
- 一个文件中的全部面都会使用同一个学校名称，不会按不同学校自动拆分。
- PDF 使用蓝色半透明填充、红色边界、学校名称和图例。A4 横版，依学区长宽比例可能留白。
- 300 DPI 为默认值。600 DPI 会增加文件大小，底图清晰度受可用瓦片层级及 512 张底图瓦片上限影响。
- “视野外扩”为 EPSG:3857 投影单位的距离，延续原脚本行为，并非严格的地面测距。
- 成果和上传副本保存在 `output/pdf-web/<任务编号>/`；底图缓存保存在 `tdt_cache_c/`。关闭服务后，可按需要删除这些目录回收空间。
- 页面不保存 Key；后台临时配置在任务结束后删除。文件在本机处理，底图瓦片从天地图联网获取。

## 常见问题

- **Key 或底图下载失败**：确认网络可用，使用服务端类型 Key，并检查配额；地图文字下载失败时也可关闭注记重试。
- **文件无法读取**：确认上传的是学区边界 GeoJSON，而非学校点位、文件索引或 SHP 文件。
- **中文显示为方框**：Windows 安装微软雅黑，macOS 使用系统中的 Arial Unicode MS / 苹方；Linux 需要安装中文字体并在 `pdf_web.py` 的 `font` 设置中指定字体名称。
- **服务已重启找不到任务**：重新生成。旧 PDF 仍可在 `output/pdf-web/` 对应目录找到。

## 交付范围

这是一套“本地 Python 服务 + HTML 操作页面”，已提供 Windows / macOS 启动入口。交付时保留 `python-tools` 目录、其脚本与 HTML，以及上面的依赖文件和说明。虚拟环境应在客户机器上创建，不要直接复制开发机的 `.venv-pdf`。

当前未制作免安装 EXE / macOS App；交付人员完成一次环境安装后，客户日常只需双击启动、上传、生成和下载。

## 开发验证

```bash
.venv-pdf/bin/python -m pip install pypdf
.venv-pdf/bin/python -m unittest discover -s python-tools/tests -v
```

自动测试不连接天地图；PDF 绘制测试使用模拟底图，真实网络出图需另行验证。
