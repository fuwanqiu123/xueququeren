import {getRenderPixel} from 'ol/render.js'; import {apply as applyTransform} from 'ol/transform.js'; import GeoJSON from 'ol/format/GeoJSON.js'; import Map from 'ol/Map.js'; import View from 'ol/View.js'; import TileLayer from 'ol/layer/Tile.js'; import VectorLayer from 'ol/layer/Vector.js'; import VectorSource from 'ol/source/Vector.js'; import XYZ from 'ol/source/XYZ.js'; import TileWMS from 'ol/source/TileWMS.js'; import WMTS, {optionsFromCapabilities} from 'ol/source/WMTS.js'; import WMTSTileGrid from 'ol/tilegrid/WMTS.js'; import WMTSCapabilities from 'ol/format/WMTSCapabilities.js'; import Projection from 'ol/proj/Projection.js'; import Feature from 'ol/Feature.js'; import Polygon from 'ol/geom/Polygon.js'; import Point from 'ol/geom/Point.js'; import {fromLonLat,toLonLat,addProjection,addEquivalentProjections,addCoordinateTransforms,get as getProjection} from 'ol/proj.js'; import {Fill,Stroke,Style,Text,Icon} from 'ol/style.js'; import {defaults as defaultControls,ScaleLine} from 'ol/control.js';
const types=['小学','初中','高中','大学'];
const schools=[];
// 支持同名 PNG、JPG、JPEG；优先使用 PNG，缺失或文件无效时依次尝试 JPG、JPEG。
const assetRoot=new URL('../assets/',import.meta.url);
const photoCandidates=stem=>['png','jpg','jpeg'].map(ext=>new URL(stem+'.'+ext,assetRoot).href);
const photoSets=[photoCandidates('school-gate-wide').concat(photoCandidates('school-gate')),photoCandidates('school-aerial')];
const photoVersion=Date.now();
const colors={'小学':'#f5b63e','初中':'#287de0','高中':'#e44952','大学':'#9365d0'};
const iconSprite=new URL('../四级教育图标 қатар.png',import.meta.url).href;
const schoolIcons=Object.fromEntries(Object.entries({'小学':[240,170],'初中':[700,170],'大学':[1175,170],'高中':[1640,170]}).map(([type,offset])=>[type,new Icon({src:iconSprite,offset,size:[300,300],scale:0.11,declutterMode:'none'})]));
const key=window.MAP_CONFIG?.TIANDITU_KEYS?.[0] || '';
let selected=null,hover=null,activeSchool=null,zoneSelected=null,enabled=new Set(),speechState='stopped';
const layerNames=['小学点','初中点','高中及中职点','大学点','小学学区','初中学区'];
const pointLayers={'小学':'小学点','初中':'初中点','高中':'高中及中职点','大学':'大学点'};
const districtColors={'湘乡市':'#5895e6','韶山市':'#d89b4e','雨湖区':'#41b8a4','岳塘区':'#a77cd5','湘潭县':'#dc777f'};
const app=document.querySelector('#app'); app.innerHTML=`<header><div class="brand"><span class="logo">◈</span><b>湘潭教育一张图应用</b><span class="subbrand">湘潭教育一张图</span><span>⠿</span></div><nav><span class="on">🌐 全景驾驶舱</span><span>☀ 教育资源一张图</span><span>◉ 学区信息合规核验</span><span>☑ 报名信息追溯查询</span><span>● 统计报表中心</span><span>⌂ 基础数据维护</span></nav><div class="user"><i>●</i><span>admin<br><small>系统管理员</small></span>⌄</div></header><main><div id="map"></div><div class="top-left"><div class="crumb"><span class="pulse"></span><span id="region">湘潭市 · 全市视图</span><button id="back" hidden>返回全市</button></div><div id="stats"></div></div><div class="right"><div class="panel"><div class="panel-title"><span>◈</span> 图层控制 <small>LAYERS</small></div><div class="panel-sub">图层列表 <span>选择显示内容</span></div><div id="layers"></div></div><div class="panel guide"><div class="panel-title"><span>⌖</span> 地图导览</div><p>选择地图中的区县，查看区域内学校分布及统计。</p><div class="legend"><b></b> 区县范围 <b></b> 学区范围</div></div></div><div class="map-tools"><button id="zoomIn" title="放大">＋</button><button id="zoomOut" title="缩小">－</button><button id="reset" title="地图复位">⌂</button></div><div class="coord" id="coord">经纬度：--</div><div class="status" id="status">正在加载天地图…</div><div class="basemap-switch" role="group" aria-label="底图切换"><button class="active" data-base="vec">矢量</button><button data-base="img">影像</button></div><div id="tooltip" hidden></div><div id="modal" class="modal" hidden></div></main>`;
const districtSource=new VectorSource(),schoolSource=new VectorSource(),zoneSource=new VectorSource();
// DataV GeoAtlas 区县 GeoJSON；可视化用途，非权属边界。
const boundaryResponse=await fetch(new URL('../data/xiangtan.geojson', import.meta.url));
if(!boundaryResponse.ok) throw new Error('区县边界数据加载失败');
const boundaryData=await boundaryResponse.json();
const boundaryFeatures=new GeoJSON().readFeatures(boundaryData,{dataProjection:'EPSG:4326',featureProjection:'EPSG:3857'});
boundaryFeatures.forEach(f=>{f.set('kind','district');districtSource.addFeature(f)});
// 数据通过 project-data 路径提供，开发和构建均使用工程根目录下的数据。
const dataRoot=new URL('project-data/',document.baseURI);
const dataErrors=[];
const geoFormat=new GeoJSON();
const districtFor=coordinate=>boundaryFeatures.find(f=>f.getGeometry().intersectsCoordinate(coordinate))?.get('name')||'';
const readJson=async path=>{const response=await fetch(new URL(path,dataRoot));if(!response.ok)throw new Error(`${path}: HTTP ${response.status}`);return response.json()};
const escapeHtml=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pointFiles=[['小学','小学点/xts_primary_point.geojson'],['初中','中学点/xts_middle_point.geojson'],['高中','高中及中职点/senior.geojson'],['大学','大学点/university.geojson']];
async function loadPoints(type,path){
 const data=await readJson(path), features=geoFormat.readFeatures(data,{dataProjection:'EPSG:4326',featureProjection:'EPSG:3857'});
 features.forEach((f,i)=>{const props=f.getProperties(),district=districtFor(f.getGeometry().getCoordinates());const name=props.sch_name||props.text||'未命名学校';const details=[props.sch_type&&`学校类型：${props.sch_type}`,props.district&&`所属区域：${props.district}`,props.stu_ttl!=null&&`在校学生：${props.stu_ttl}人`,props.sch_code&&`学校编码：${props.sch_code}`].filter(Boolean).join('；')||'学校简介待补充';const school={id:`${type}-${i}`,name:escapeHtml(name),type,district,description:escapeHtml(details)};schools.push(school);f.set('kind','school');f.set('school',school);schoolSource.addFeature(f)});
}
async function loadZones(type,folder){
 const files=await readJson(`${folder}/index.json`);
 const results=await Promise.allSettled(files.map(async filename=>{const data=await readJson(`${folder}/${filename}`);const features=geoFormat.readFeatures(data,{dataProjection:'EPSG:4326',featureProjection:'EPSG:3857'});features.forEach((f,i)=>{const geom=f.getGeometry();const coord=geom.getType()==='Polygon'?geom.getInteriorPoint().getCoordinates():geom.getType()==='MultiPolygon'?geom.getInteriorPoints().getCoordinates()[0]:null;const district=coord?districtFor(coord):'';const name=f.get('name')||filename.replace(/\.geojson$/i,'');const school={id:`zone-${type}-${filename}`,name:escapeHtml(name),type,district,description:'学校简介待补充'};f.set('kind','zone');f.set('zoneType',type+'学区');f.set('school',school);zoneSource.addFeature(f)})}));
 const failed=results.filter(r=>r.status==='rejected');if(failed.length)throw new Error(`${folder}：${failed.length} 个学区文件加载失败`);
}
const tasks=[...pointFiles.map(([type,path])=>({name:type+'点',run:()=>loadPoints(type,path)})),{name:'小学学区',run:()=>loadZones('小学','小学学区')},{name:'初中学区',run:()=>loadZones('初中','中学学区')}];
const loadResults=await Promise.allSettled(tasks.map(t=>t.run()));
loadResults.forEach((result,i)=>{if(result.status==='rejected'){dataErrors.push(tasks[i].name);console.error('图层加载失败',tasks[i].name,result.reason)}});
if(dataErrors.length){const notice=document.createElement('div');notice.className='data-error';notice.textContent='图层数据加载失败：'+dataErrors.join('、');app.querySelector('main').appendChild(notice)}
// 包围盒相交是相邻的保守判定：真正接触或重叠的学区一定会被分配不同颜色。
const zonePalette=['#42a5f5','#ef9a62','#52c7a5','#bd83d8','#e6c05d','#ea7a91','#72b8d2','#a7ca70','#d99cbd','#8198e2','#d6a56e','#73c2ba','#c1a0e4','#c8c66d','#e28c73','#86b98a'];
function colorZones(){
 const groups=new globalThis.Map();
 zoneSource.getFeatures().forEach(f=>{const id=f.get('school').id;if(!groups.has(id))groups.set(id,{id,features:[],neighbors:new Set()});groups.get(id).features.push(f)});
 const list=[...groups.values()].sort((a,b)=>a.id.localeCompare(b.id,'zh-CN'));
 const overlap=(a,b)=>a[0]<=b[2]&&a[2]>=b[0]&&a[1]<=b[3]&&a[3]>=b[1];
 for(let i=0;i<list.length;i++)for(let j=i+1;j<list.length;j++)if(list[i].features.some(a=>list[j].features.some(b=>overlap(a.getGeometry().getExtent(),b.getGeometry().getExtent())))){list[i].neighbors.add(list[j]);list[j].neighbors.add(list[i])}
 // 按邻居已用颜色数量优先分配，颜色不足时继续生成新颜色，避免相邻颜色重复。
 const pending=new Set(list);
 while(pending.size){const group=[...pending].sort((a,b)=>new Set([...b.neighbors].map(n=>n.color).filter(c=>c!==undefined)).size-new Set([...a.neighbors].map(n=>n.color).filter(c=>c!==undefined)).size||b.neighbors.size-a.neighbors.size||a.id.localeCompare(b.id,'zh-CN'))[0];const used=new Set([...group.neighbors].map(n=>n.color));let color=0;while(used.has(color))color++;group.color=color;pending.delete(group);group.features.forEach(f=>f.set('zoneColor',color))}
}
colorZones();
const zoneColor=index=>zonePalette[index]||`hsla(${Math.round((index*137.508)%360)}, 58%, 62%, 0.65)`;
const districtsLayer=new VectorLayer({source:districtSource,style:f=>{const name=f.get('name'),chosen=name===selected,over=name===hover,showZones=enabled.has('小学学区')||enabled.has('初中学区');return new Style({fill:new Fill({color:showZones?'rgba(0,0,0,0)':districtColors[name]+(selected&&!chosen?'35':chosen?'80':'65')}),stroke:new Stroke({color:chosen?'#ffffff':over?'#e6f7ff':'rgba(210,235,255,0.85)',width:chosen||over?2.2:1.4}),text:new Text({text:name,font:'bold 14px Microsoft YaHei',fill:new Fill({color:'#fff'}),stroke:new Stroke({color:'#174275',width:4})})})}});
const zonesLayer=new VectorLayer({source:zoneSource,declutter:true,style:f=>{const school=f.get('school'),type=f.get('zoneType');if((selected&&school.district!==selected)||!enabled.has(type))return null;const color=zoneColor(f.get('zoneColor'));return new Style({fill:new Fill({color:color.startsWith('#')?color+'a6':color}),stroke:new Stroke({color:zoneSelected===school.id?'#fff':'rgba(238,247,255,0.9)',width:zoneSelected===school.id?2.5:1.25}),text:new Text({text:f.get('name')||school.name,font:'bold 12px Microsoft YaHei',fill:new Fill({color:'#fff'}),stroke:new Stroke({color:'#1b3854',width:3}),overflow:true,padding:[3,4,3,4]})})}});
const schoolsLayer=new VectorLayer({source:schoolSource,declutter:true,style:f=>{let school=f.get('school');if((selected&&school.district!==selected)||!enabled.has(pointLayers[school.type]))return null;let z=map.getView().getZoom();return new Style({image:schoolIcons[school.type],text:z>=10?new Text({text:school.name,offsetY:-25,font:`${z>=14?16:z>=12?14:12}px Microsoft YaHei`,fill:new Fill({color:'#fff'}),stroke:new Stroke({color:'#102f58',width:4})}):undefined})}});
// CGCS2000 与 WGS84 在此采用无偏移近似；现场应核验坐标精度。
const cgcs=new Projection({code:'EPSG:4490',units:'degrees',axisOrientation:'neu',extent:[-180,-90,180,90],worldExtent:[-180,-90,180,90]});
addProjection(cgcs);addEquivalentProjections([cgcs,getProjection('EPSG:4326')]);addCoordinateTransforms(cgcs,getProjection('EPSG:3857'),coordinate=>fromLonLat(coordinate),coordinate=>toLonLat(coordinate));
const baseConfig=window.MAP_CONFIG?.baseMap||{mode:'internet'};
const production=baseConfig.mode==='production';
const status=document.querySelector('#status');
let failures=0,loaded=0;
function watchSource(source,label){source.on('tileloaderror',()=>{failures++;if(failures>3&&!loaded){status.hidden=false;status.textContent=label+'加载失败，请检查服务地址、网络、坐标系和跨域配置。'}});source.on('tileloadend',()=>{loaded++;status.hidden=true});return source}
function tile(layer){return new TileLayer({source:watchSource(new XYZ({url:`https://t{0-7}.tianditu.gov.cn/${layer}/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=${layer.split('_')[0]}&STYLE=default&TILEMATRIXSET=w&FORMAT=tiles&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}&tk=${key}`,crossOrigin:'anonymous',maxZoom:18}),'天地图')})}
function wmsLayer(options){if(!options?.url||!options?.layers)return new TileLayer({visible:false});const projection=options.projection||'EPSG:4490';if(!getProjection(projection)){status.textContent='不支持的 WMS 坐标系：'+projection;return new TileLayer({visible:false})}const source=new TileWMS({url:options.url,projection,params:{LAYERS:options.layers,STYLES:options.styles||'',VERSION:options.version||'1.1.1',FORMAT:options.format||'image/png',TRANSPARENT:false},crossOrigin:'anonymous'});return new TileLayer({source:watchSource(source,'政务网 WMS 底图')})}
async function configureWmts(layer,options){
 if(!options?.url||!options?.layer)throw new Error('请在 config.js 中填写 WMTS 服务地址和图层名');
 if(options.method==='direct'){
  const g=options.directGrid;if(!options.matrixSet||!g||!getProjection(g.projection)||!Number.isInteger(g.maxZoom)||g.maxZoom<1||g.maxZoom>30||!g.tileSize||!g.initialResolution||!Array.isArray(g.origin0)||!Array.isArray(g.origin))throw new Error('请检查 WMTS 直接加载的矩阵集和网格配置');
  const levels=Array.from({length:g.maxZoom+1},(_,z)=>z),grid=new WMTSTileGrid({origins:levels.map(z=>z===0?g.origin0:g.origin),resolutions:levels.map(z=>g.initialResolution/2**z),matrixIds:levels.map(String),sizes:levels.map(z=>z===0?[1,1]:[2**z,2**(z-1)]),tileSize:g.tileSize});
  const source=new WMTS({url:options.tileUrl||options.url,layer:options.layer,matrixSet:options.matrixSet,format:options.format||'image/png',style:options.style||'',projection:g.projection,tileGrid:grid,requestEncoding:'KVP',crossOrigin:'anonymous'});
  source.setTileUrlFunction(coord=>{if(!coord)return undefined;const url=new URL(options.tileUrl||options.url,document.baseURI);for(const k of [...url.searchParams.keys()])if(['service','request','version','format','tilecol','tilerow','tilematrixset','matrixset','tilematrix','layer','layers','style'].includes(k.toLowerCase()))url.searchParams.delete(k);Object.entries({SERVICE:'WMTS',version:'1.0.0',REQUEST:'GetTile',FORMAT:options.format||'image/png',TILECOL:coord[1],TILEROW:coord[2],tilematrixset:options.matrixSet,MATRIXSET:options.matrixSet,TILEMATRIX:coord[0],LAYER:options.layer,layers:options.layer}).forEach(([k,v])=>url.searchParams.set(k,String(v)));if(options.style)url.searchParams.set('STYLE',options.style);return url.href});
  layer.setSource(watchSource(source,'政务网 WMTS 底图'));return;
 }
 const url=new URL(options.url,document.baseURI);url.searchParams.set('SERVICE','WMTS');url.searchParams.set('REQUEST','GetCapabilities');url.searchParams.set('VERSION','1.0.0');
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),15000);let response;try{response=await fetch(url,{signal:controller.signal})}catch(e){throw new Error(e.name==='AbortError'?'WMTS 能力文档请求超时，请检查网络和服务地址':'无法访问 WMTS 能力文档，请检查网络和跨域配置')}finally{clearTimeout(timer)}if(!response.ok)throw new Error(`WMTS GetCapabilities 返回 HTTP ${response.status}`);
 const capabilities=new WMTSCapabilities().read(await response.text());
 const layerInfo=capabilities?.Contents?.Layer?.find(x=>x.Identifier===options.layer);if(!layerInfo)throw new Error(`WMTS 服务中未找到图层 ${options.layer}`);
 if(options.matrixSet&&!layerInfo.TileMatrixSetLink?.some(x=>x.TileMatrixSet===options.matrixSet))throw new Error(`图层未关联瓦片矩阵集 ${options.matrixSet}`);
 const selection={layer:options.layer};if(options.matrixSet)selection.matrixSet=options.matrixSet;if(options.format)selection.format=options.format;
 if(options.style){const style=layerInfo.Style?.find(x=>x.Identifier===options.style||x.Title===options.style);if(!style)throw new Error(`未找到 WMTS 样式 ${options.style}`);selection.style=style.Title}
 const settings=optionsFromCapabilities(capabilities,selection);if(!settings)throw new Error('无法读取 WMTS 矩阵集或坐标系，请检查服务能力文档');
 if(options.tileUrl){if(settings.requestEncoding!=='KVP')throw new Error('tileUrl 仅支持 KVP 瓦片地址');settings.urls=[options.tileUrl];delete settings.url}
 settings.crossOrigin='anonymous';layer.setSource(watchSource(new WMTS(settings),'政务网 WMTS 底图'));
}
let vectorBase,vectorLabels,imageBase,imageLabels;
if(production){const service=baseConfig.service||'wms',options=baseConfig[service]||{};vectorLabels=new TileLayer({visible:false});imageLabels=new TileLayer({visible:false});
 if(service==='wmts'){vectorBase=new TileLayer();imageBase=new TileLayer({visible:false});status.textContent='正在连接政务网 WMTS 服务…';configureWmts(vectorBase,options).catch(e=>{console.error('WMTS 加载失败',e);status.hidden=false;status.textContent='政务网 WMTS 底图加载失败：'+e.message});if(options.image?.url&&options.image?.layer)configureWmts(imageBase,options.image).catch(e=>console.error('WMTS 影像加载失败',e));else document.querySelector('[data-base="img"]').hidden=true}
 else if(service==='wms'){vectorBase=wmsLayer(options);imageBase=wmsLayer(options.image);imageBase.setVisible(false);if(!options.url||!options.layers)status.textContent='请在 config.js 中填写政务网 WMS 底图地址和图层名。';else if(getProjection(options.projection||'EPSG:4490'))status.textContent='正在加载政务网 WMS 底图…';if(!options.image?.url||!options.image?.layers)document.querySelector('[data-base="img"]').hidden=true}
 else {vectorBase=new TileLayer({visible:false});imageBase=new TileLayer({visible:false});status.textContent='不支持的政务网底图类型：'+service;document.querySelector('[data-base="img"]').hidden=true}}

else {vectorBase=tile('vec_w');vectorLabels=tile('cva_w');imageBase=tile('img_w');imageLabels=tile('cia_w');imageBase.setVisible(false);imageLabels.setVisible(false)}
const map=new Map({target:'map',layers:[vectorBase,vectorLabels,imageBase,imageLabels,districtsLayer,zonesLayer,schoolsLayer],view:new View({center:fromLonLat([112.43,27.73]),zoom:9}),controls:defaultControls({zoom:false,rotate:false,attribution:false}).extend([new ScaleLine()])});
// 政务网底图在市域外裁切，露出地图容器的透明蓝色背景。
function clipBasemapToCity(layer){
 layer.on('prerender',event=>{
  const ctx=event.context, transform=event.frameState?.coordinateToPixelTransform;
  if(!ctx||!transform)return;
  ctx.save();ctx.beginPath();
  const trace=ring=>{ring.forEach((coordinate,i)=>{const pixel=getRenderPixel(event,applyTransform(transform,coordinate.slice(0,2)));if(i===0)ctx.moveTo(pixel[0],pixel[1]);else ctx.lineTo(pixel[0],pixel[1])});ctx.closePath()};
  boundaryFeatures.forEach(feature=>{const geometry=feature.getGeometry(),type=geometry.getType(),coords=geometry.getCoordinates();if(type==='Polygon')coords.forEach(trace);else if(type==='MultiPolygon')coords.forEach(polygon=>polygon.forEach(trace))});
  ctx.clip('evenodd');
 });
 layer.on('postrender',event=>{if(event.context&&event.frameState?.coordinateToPixelTransform)event.context.restore()});
}
if(production&&baseConfig.clipToBoundary!==false){clipBasemapToCity(vectorBase);clipBasemapToCity(imageBase)}
document.querySelectorAll('[data-base]').forEach(button=>button.onclick=()=>{let image=button.dataset.base==='img';vectorBase.setVisible(!image);vectorLabels.setVisible(!image&&!production);imageBase.setVisible(image);imageLabels.setVisible(image&&!production);document.querySelectorAll('[data-base]').forEach(b=>{b.classList.toggle('active',b===button);b.setAttribute('aria-pressed',String(b===button))});});
const full=()=>{selected=null;zoneSelected=null;map.getView().fit(districtSource.getExtent(),{padding:[65,300,60,70],duration:600});refresh()};
function selectDistrict(name){selected=name;zoneSelected=null;let f=districtSource.getFeatures().find(x=>x.get('name')===name);map.getView().fit(f.getGeometry().getExtent(),{padding:[90,330,100,250],duration:600,maxZoom:12});refresh()}
function refresh(){
 document.querySelector('#region').textContent=selected?'当前区域：'+selected:'湘潭市 · 全市视图';document.querySelector('#back').hidden=!selected;
 const layerColors={'小学点':colors['小学'],'初中点':colors['初中'],'高中及中职点':colors['高中'],'大学点':colors['大学'],'小学学区':'#40a9ff','初中学区':'#39d6a3'};
 document.querySelector('#layers').innerHTML=`<label class="all-layers"><input id="all-layers" type="checkbox"> 全选</label>`+layerNames.map(t=>`<label><input type="checkbox" data-type="${t}" ${enabled.has(t)?'checked':''}><span class="swatch" style="background:${layerColors[t]}"></span>${t}</label>`).join('');
 const all=document.querySelector('#all-layers');all.checked=layerNames.every(t=>enabled.has(t));all.indeterminate=enabled.size>0&&!all.checked;all.onchange=()=>{enabled=all.checked?new Set(layerNames):new Set();refresh()};document.querySelectorAll('[data-type]').forEach(el=>el.onchange=()=>{el.checked?enabled.add(el.dataset.type):enabled.delete(el.dataset.type);refresh()});
 const list=selected?schools.filter(s=>s.district===selected):schools;document.querySelector('#stats').innerHTML=`<div class="panel stats"><div class="panel-title"><span>▥</span> ${selected?'区域学校统计':'全市教育资源统计'}</div><div class="stat-total"><strong>${list.length}</strong><span>所<br>学校总数</span></div><div class="stat-grid">${types.map(t=>`<div><em style="color:${colors[t]}">${list.filter(s=>s.type===t).length}</em><span>${t==='高中'?'高中及中职':t}（所）</span></div>`).join('')}</div></div>`;districtsLayer.changed();schoolsLayer.changed();zonesLayer.changed()
}
function stop(){if('speechSynthesis'in window)speechSynthesis.cancel();speechState='stopped'}
function showSchool(s){
 stop();activeSchool=s;zoneSelected=s.id;zonesLayer.changed();const modal=document.querySelector('#modal');modal.hidden=false;
 const intro='东江翡翠小学，是一所由湘乡市教育局主管的公办完全小学，学校成立于2021年，校园占地面积48亩，现有56个教学班，在校学生2996名，教师133名，其中正高级教师1名，副高级教师5名，湖南省特级教师2名，湘潭市骨干教师8名，湘乡市学科带头人1名。';const feature='学校坚持立德树人，注重学生综合素质培养，积极推进教育教学改革，形成了特色鲜明的办学风格。';let currentText=intro;
 modal.innerHTML=`<div class="dialog" role="dialog" aria-modal="true" aria-label="学校档案"><div class="dialog-head"><div><small>学校档案 / SCHOOL PROFILE</small><h2>${s.name}</h2><span class="tag">${s.type}</span></div><button id="close" aria-label="关闭">×</button></div><div class="dialog-body"><div class="single-gallery"><div class="gallery-stage"><button class="photo single-photo" data-image="" aria-label="查看学校正门大图"><img alt="学校正门"></button><button class="gallery-arrow prev" aria-label="上一张图片">‹</button><button class="gallery-arrow next" aria-label="下一张图片">›</button></div><div class="gallery-bar"><span class="gallery-caption">学校正门</span><small>示意图片</small><span id="image-status" role="status"></span><div class="gallery-tabs" role="group" aria-label="选择学校图片"><button data-photo="0" aria-pressed="true">学校正门</button><button data-photo="1" aria-pressed="false">校园航拍</button></div><span class="gallery-count">01 / 02</span></div></div><div class="intro-head"><div class="intro-tabs" role="tablist"><button role="tab" data-intro="intro" aria-selected="true">学校简介</button><button role="tab" data-intro="feature" aria-selected="false">办学特色</button></div><button class="voice-icon" id="voice" title="播放或停止朗读" aria-label="播放当前内容" aria-pressed="false">🔊</button></div><p class="description">${intro}</p><div id="voice-msg" role="status"></div></div></div><div class="lightbox" hidden tabindex="-1" role="dialog" aria-label="图片查看器"><div class="lightbox-toolbar"><span>滚轮缩放 · 拖动查看</span><button class="zoom-out" aria-label="缩小图片">−</button><span class="zoom-value">100%</span><button class="zoom-in" aria-label="放大图片">＋</button><button class="zoom-reset">重置</button><button class="lightbox-close" aria-label="关闭大图">×</button></div><img alt="学校图片大图" draggable="false"></div>`;
 let index=0;const names=['学校正门','校园航拍'],button=modal.querySelector('.single-photo'),preview=button.querySelector('img');let imageRequest=0;
 const update=()=>{const current=++imageRequest,name=names[index],candidates=photoSets[index],v=photoVersion;let candidate=0;button.dataset.image='';button.setAttribute('aria-label','查看'+name+'大图');preview.alt=name;modal.querySelector('.gallery-caption').textContent=name;modal.querySelector('.gallery-count').textContent=`0${index+1} / 02`;modal.querySelectorAll('[data-photo]').forEach(b=>b.setAttribute('aria-pressed',String(Number(b.dataset.photo)===index)));modal.querySelector('#image-status').textContent='图片加载中…';
 const attempt=()=>{if(current!==imageRequest)return;if(candidate>=candidates.length){preview.removeAttribute('src');modal.querySelector('#image-status').textContent='图片暂不可用，请检查图片文件';return}const url=candidates[candidate++]+'?v='+v;const probe=new Image();probe.onload=()=>{if(current!==imageRequest)return;preview.src=url;button.dataset.image=url;modal.querySelector('#image-status').textContent=''};probe.onerror=attempt;probe.src=url};attempt()};modal.querySelectorAll('.gallery-arrow').forEach(b=>b.onclick=()=>{index=1-index;update()});modal.querySelectorAll('[data-photo]').forEach(b=>b.onclick=()=>{index=Number(b.dataset.photo);update()});update();
 const voice=modal.querySelector('#voice');modal.querySelectorAll('[data-intro]').forEach(b=>b.onclick=()=>{stop();voice.classList.remove('speaking');voice.setAttribute('aria-pressed','false');currentText=b.dataset.intro==='intro'?intro:feature;modal.querySelector('.description').textContent=currentText;modal.querySelectorAll('[data-intro]').forEach(t=>t.setAttribute('aria-selected',String(t===b)))});
 const close=()=>{stop();modal.hidden=true};modal.querySelector('#close').onclick=close;modal.onclick=e=>{if(e.target===modal)close()};const box=modal.querySelector('.lightbox'),picture=box.querySelector('img'),indicator=box.querySelector('.zoom-value');let scale=1,offsetX=0,offsetY=0,drag=null;
 const renderZoom=()=>{picture.style.transform=`translate(${offsetX}px,${offsetY}px) scale(${scale})`;indicator.textContent=Math.round(scale*100)+'%';picture.classList.toggle('zoomed',scale>1)};
 const resetZoom=()=>{scale=1;offsetX=0;offsetY=0;renderZoom()};const zoomTo=(next,x=box.clientWidth/2,y=box.clientHeight/2)=>{next=Math.max(1,Math.min(8,next));let dx=x-box.clientWidth/2,dy=y-box.clientHeight/2,ratio=next/scale;offsetX=dx-(dx-offsetX)*ratio;offsetY=dy-(dy-offsetY)*ratio;scale=next;if(scale===1){offsetX=0;offsetY=0}renderZoom()};
 const closeImage=()=>{box.hidden=true;resetZoom();modal.querySelector('[data-image]').focus()};modal.querySelector('[data-image]').onclick=e=>{if(!e.currentTarget.dataset.image)return;picture.src=e.currentTarget.dataset.image;resetZoom();box.hidden=false;box.focus()};box.onclick=e=>{if(e.target===box||e.target.closest('.lightbox-close'))closeImage()};box.addEventListener('wheel',e=>{e.preventDefault();zoomTo(scale*(e.deltaY<0?1.18:1/1.18),e.clientX,e.clientY)},{passive:false});box.querySelector('.zoom-in').onclick=()=>zoomTo(scale*1.25);box.querySelector('.zoom-out').onclick=()=>zoomTo(scale/1.25);box.querySelector('.zoom-reset').onclick=resetZoom;box.onkeydown=e=>{if(e.key==='Escape'){e.stopPropagation();closeImage()}else if(e.key==='+'||e.key==='=')zoomTo(scale*1.25);else if(e.key==='-')zoomTo(scale/1.25)};
 picture.onpointerdown=e=>{if(scale<=1)return;drag={x:e.clientX,y:e.clientY,startX:offsetX,startY:offsetY};picture.setPointerCapture(e.pointerId);picture.classList.add('dragging');e.preventDefault()};picture.onpointermove=e=>{if(!drag)return;offsetX=drag.startX+e.clientX-drag.x;offsetY=drag.startY+e.clientY-drag.y;renderZoom()};picture.onpointerup=picture.onpointercancel=()=>{drag=null;picture.classList.remove('dragging')};
 voice.onclick=()=>{if(!('speechSynthesis'in window)){modal.querySelector('#voice-msg').textContent='当前浏览器不支持语音朗读';return}if(speechState==='playing'){stop();voice.classList.remove('speaking');voice.setAttribute('aria-pressed','false');return}stop();let u=new SpeechSynthesisUtterance(currentText);u.lang='zh-CN';u.voice=speechSynthesis.getVoices().find(v=>v.lang.toLowerCase().startsWith('zh'))||null;u.onend=u.onerror=()=>{speechState='stopped';voice.classList.remove('speaking');voice.setAttribute('aria-pressed','false')};speechSynthesis.speak(u);speechState='playing';voice.classList.add('speaking');voice.setAttribute('aria-pressed','true')};
}
map.on('singleclick',e=>{let hits=[];map.forEachFeatureAtPixel(e.pixel,f=>{hits.push(f)},{hitTolerance:5});let school=hits.find(f=>f.get('kind')==='school'&&(!selected||f.get('school').district===selected)&&enabled.has(pointLayers[f.get('school').type]));let zone=hits.find(f=>f.get('kind')==='zone'&&(!selected||f.get('school').district===selected)&&enabled.has(f.get('zoneType')));let district=hits.find(f=>f.get('kind')==='district');if(school||zone)showSchool((school||zone).get('school'));else if(district)selectDistrict(district.get('name'))});
map.on('pointermove',e=>{let coord=toLonLat(e.coordinate);document.querySelector('#coord').textContent=`经度 ${coord[0].toFixed(4)}　纬度 ${coord[1].toFixed(4)}`;let hits=[];map.forEachFeatureAtPixel(e.pixel,f=>{hits.push(f)});let d=hits.find(f=>f.get('kind')==='district');hover=d?.get('name')||null;districtsLayer.changed();let s=hits.find(f=>f.get('kind')==='school'&&(!selected||f.get('school').district===selected)&&enabled.has(pointLayers[f.get('school').type]))?.get('school');let tip=document.querySelector('#tooltip');tip.hidden=!s;if(s){tip.textContent=s.name+' · '+s.type;tip.style.left=(e.pixel[0]+15)+'px';tip.style.top=(e.pixel[1]+15)+'px'}map.getTargetElement().style.cursor=hits.length?'pointer':''});
document.querySelector('#back').onclick=full;document.querySelector('#reset').onclick=full;document.querySelector('#zoomIn').onclick=()=>map.getView().animate({zoom:map.getView().getZoom()+1,duration:250});document.querySelector('#zoomOut').onclick=()=>map.getView().animate({zoom:map.getView().getZoom()-1,duration:250});map.getView().on('change:resolution',()=>schoolsLayer.changed());refresh();setTimeout(full,150);if(!production&&!key)document.querySelector('#status').textContent='未配置天地图密钥，请在工程根目录 config.js 中配置 TIANDITU_KEYS。';




