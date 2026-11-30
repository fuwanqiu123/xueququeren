# 湘潭教育一张图

本项目为纯前端演示，使用 OpenLayers 及天地图 WMTS。区县边界、学区范围、所有学校名称、坐标、数量及示意图均为模拟数据；26 条市直档案结构为演示，不代表真实市直学校。学校真实照片、档案、学区、行政边界和数据库均待接入。

## 启动
安装 Node.js 和 npm 后，运行 `npm install`，将 `.env.example` 复制为 `.env.local`，填写 `VITE_TIANDITU_KEY`，运行 `npm run dev`。生产构建：`npm run build`。浏览器可读取前端密钥，建议在天地图配置域名白名单。地图依赖网络及天地图服务。

本机也可使用 Python 3 运行 `python serve.py`，访问 http://127.0.0.1:5173/；此方式依赖联网加载 OpenLayers。

区县边界来源：阿里云 DataV.GeoAtlas，下载自 https://geo.datav.aliyun.com/areas_v3/bound/430300_full.json。数据适用于可视化参考，精度、时效与坐标基准未经官方核验，不用于权属或行政管理认定。学校名称、点位、数量、学区和简介仍为模拟；上传的两张图片仅用于界面展示，不代表与各模拟学校存在真实关联。

单图模式校门图片：wang binghua / Unsplash，来源 https://unsplash.com/photos/entrance-to-a-school-with-golden-gates-and-lanterns-LXer5aTSkWk ，仅作原型展示，并非东江翡翠小学实景。

图片替换：assets/school-gate-wide 和 assets/school-aerial 支持 .png、.jpg、.jpeg，优先级为 PNG、JPG、JPEG；建议每种图片只保留一个对应扩展名。替换后刷新页面。IIS 部署包需同步替换文件。
