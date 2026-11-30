# 湘潭教育一张图

本项目为前端地图，使用 OpenLayers 和天地图 WMTS。学校点位及小学、初中学区从工程根目录 data 加载；学校图片为示意，学校简介与办学特色尚待完善。区县归属按几何位置计算，数据准确性及适用范围需核验。

## 启动与配置

天地图浏览器端密钥统一在工程根目录的 `config.js` 中配置 `TIANDITU_KEYS`。本页面使用列表中的第一个密钥，主学区地图及 POI 工具共用同一列表。旧 `.env.local` 不再参与密钥读取。

本机运行：在本目录执行 `python3 serve.py`，访问 http://127.0.0.1:5173/；脚本从工程根目录读取配置及学校数据。地图需要联网。

Vite 开发与构建：安装 Node.js/npm 后执行 `npm install`，开发运行 `npm run dev`，生产构建运行 `npm run build`。构建产物会包含地图配置及所需学校数据。构建后若修改根目录配置或数据，需重新构建并部署。

浏览器端密钥可被访问者读取，建议在天地图配置域名白名单。PDF 出图使用服务端密钥，由独立 PDF 工具管理，不应放入公开的浏览器配置。

区县边界来源：阿里云 DataV.GeoAtlas，下载自 https://geo.datav.aliyun.com/areas_v3/bound/430300_full.json。数据适用于可视化参考，精度、时效与坐标基准未经官方核验，不用于权属或行政管理认定。学校点位和学区取自工程根目录 data，图片仅用于界面展示，不代表学校实景。

单图模式校门图片：wang binghua / Unsplash，来源 https://unsplash.com/photos/entrance-to-a-school-with-golden-gates-and-lanterns-LXer5aTSkWk ，仅作原型展示，并非东江翡翠小学实景。

图片替换：assets/school-gate-wide 和 assets/school-aerial 支持 .png、.jpg、.jpeg，优先级为 PNG、JPG、JPEG；建议每种图片只保留一个对应扩展名。替换后刷新页面。IIS 部署包需同步替换文件。

图层数据：本地 Python 服务与 Vite 开发服务从工程根目录 `data` 的学校点位和学区目录读取数据；Vite 构建时将这些目录复制到 `dist/project-data`。更新源数据后需重新构建并部署。

## Windows Server IIS 部署

1. 在本目录运行 `npm ci` 和 `npm run build`，将生成的 `dist` 目录内全部文件复制到 IIS 站点物理目录。`dist/web.config` 配置了 GeoJSON MIME 类型。
2. IIS 启用静态内容和默认文档，确保 `index.html` 可访问，配置目录读取权限和站点绑定。互联网模式浏览器需要能访问天地图；政务网模式需要能访问现场 WMS。OpenLayers 已放入本地发布文件。
3. 默认构建用于站点根路径。若发布在子路径（例如 `/xiangtan/`），执行 `npm run build -- --base=/xiangtan/`，然后在对应 IIS 应用路径下部署并验证。
4. 更新根目录 `config.js`、学校数据或本项目图片后重新构建并部署。构建产物中的 `config.js` 可见于浏览器，天地图密钥需要按域名配置限制。

此发布包只包含湘潭一张图静态页面；工程中的 PDF 生成等 Python 服务需另外部署。

## 底图模式与政务网 WMS

编辑工程根目录 `config.js` 中的 `baseMap`：默认 `mode: 'internet'` 使用天地图；政务网环境改为 `mode: 'production'`，在 `wms` 中填写现场底图服务地址、图层名和样式：

```js
baseMap: {
  mode: 'production',
  service: 'wms',
  wms: {
    url: 'http://现场WMS地址/hgis/ows',
    layers: '工作空间:实际底图图层',
    styles: '',
    version: '1.1.1',
    projection: 'EPSG:4490',
    format: 'image/png',
    image: null
  }
}
```

- `url` 填服务地址及必要的鉴权参数，不要包含 `REQUEST`、`BBOX`、`WIDTH`、`HEIGHT`、`SRS` 等地图请求参数；地图会自动计算。`layers` 和 `styles` 填现场实际值。
- 若有独立影像底图，将 `image` 改为包含 `url`、`layers`、`styles`、`version`、`projection`、`format` 的对象；未配置时隐藏影像切换。
- 支持 EPSG:4490、EPSG:4326、EPSG:3857。EPSG:4490 使用与 WGS84 无偏移的近似转换；高精度定位需按现场测绘要求核验。
- 浏览器需能访问 WMS。跨域服务需允许 CORS；HTTPS 页面需使用 HTTPS WMS 或同源代理。
- 示例 `ktw:primary_4490` 是小学学区专题图层，只用于联调，不是完整基础底图。
- 湘潭一张图的 IIS 发布包包含 `dist/config.js`；修改根目录配置后重新构建，或修改现场发布目录中的配置。PDF 底图生成使用独立服务端流程，不受此开关控制。

## 政务网 WMTS 底图

在根目录 `config.js` 的 `baseMap` 中设置 `mode: 'production'` 和 `service: 'wmts'`，填写 `wmts.url` 与 `wmts.layer`。现场已提供的示例是 `http://10.129.186.100:18080/hgis/wmts` 和 `ktw:XTS_SLT`；部署包默认仍为互联网模式，现场须改为 `production`。

程序向该地址请求 WMTS 1.0.0 GetCapabilities，按返回的图层与瓦片矩阵生成请求。`matrixSet` 留空会选该图层声明的第一个矩阵集；当服务提供多个矩阵集时，建议按照现场能力文档填写准确的 Identifier。`style`、`format` 留空使用服务的默认值；能力文档中瓦片地址不可访问时，可对 KVP 服务填写 `tileUrl`。可选影像在 `wmts.image` 中按同样字段配置。WMS 仍可通过 `service: 'wms'` 使用。

浏览器必须能访问 GetCapabilities 和瓦片地址；跨域时服务需要支持 CORS，HTTPS 页面需要 HTTPS 服务或同源代理。服务支持的坐标系及 EPSG:4490 与 WGS84 近似转换精度须现场核验。旧部署的 `config.js` 需合并新增 `service`、`wmts` 字段；部署包中的配置是副本，更新前请备份现场配置。

政务网底图默认按湘潭行政边界裁切，市域外显示蓝色背景。需要显示市域外底图时，在 `baseMap` 中设置 `clipToBoundary: false`；该设置不改变底图服务本身的透明度。

## 统一生成部署文件

在本目录运行 `npm ci` 后，执行：

```bash
npm run build:deploy
```

命令会按 `/新版教育一张图/` 访问路径重新构建 `dist/`，并将该目录内容打包到工程根目录的 `output/新版教育一张图_部署包.zip`。两者内容一致，IIS 和 Tomcat 可共用：既可直接复制 `dist` 内容到站点目录，也可解压 ZIP 中的 `新版教育一张图` 目录。ZIP 的中文文件名使用 UTF-8，建议用支持 UTF-8 的解压工具。

每次生成会覆盖上述 ZIP。更新现场时先备份现场的 `config.js`，以免默认配置覆盖已设置的政务网服务地址。如果部署路径不是 `/新版教育一张图/`，请按实际路径单独指定 Vite `--base` 构建。

### 湘潭现场 WMTS 直接加载

根据现场提供的能力文档，`TDT_1d4c3920` 为 EPSG:4490、256 像素、0–21 级矩阵；该文档未列出 `ktw:XTS_SLT`。因此配置默认设置 `wmts.method: 'direct'`，使用 `directGrid` 中的现场参数直接发送 GetTile，不请求能力文档。现场应将 `baseMap.mode` 改成 `production`；如更换底图矩阵集，不要沿用该网格参数，须更新整个 `directGrid`。如需恢复按能力文档加载，设置 `method: 'capabilities'`。
