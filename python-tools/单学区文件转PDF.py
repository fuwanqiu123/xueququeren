#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
单学区地图PDF生成器
输入一个geojson文件，输出一页带天地图底图的PDF
用法:
    python 单学区文件转PDF.py <输入geojson文件> [输出PDF路径]
"""

import os
import sys
import io
import time
import argparse
import warnings
warnings.filterwarnings('ignore')

import geopandas as gpd
import matplotlib
matplotlib.use('Agg')  # 命令行及 Web 后台均使用无窗口绘图
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.backends.backend_pdf import PdfPages
from PIL import Image
import numpy as np
import requests

# ==================== 默认配置 ====================
CONFIG = {
    "buffer_meters": 1200,          # 出图视野：向校外扩多少米
    "dpi": 600,
    "font": "Microsoft YaHei",
    "tianditu_keys": [
        "cacc8bb34c1a5799407fb0e21b2695e4",
        "0a80ce2522a6dbd742e9c1c3d87b9964",
    ],
    "base_map_type": "vec",         # vec=矢量底图 | img=影像底图
    "show_annotation": True,
    "tile_cache_dir": "./tdt_cache_c",
    "request_interval": 0.03,
}
# ==================================================

plt.rcParams['font.sans-serif'] = [CONFIG["font"], 'Arial Unicode MS', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False

TD_URLS = {
    "vec": "http://t{s}.tianditu.gov.cn/vec_c/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=vec&STYLE=default&TILEMATRIXSET=c&FORMAT=tiles&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}&tk={k}",
    "img": "http://t{s}.tianditu.gov.cn/img_c/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=img&STYLE=default&TILEMATRIXSET=c&FORMAT=tiles&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}&tk={k}",
    "cva": "http://t{s}.tianditu.gov.cn/cva_c/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=cva&STYLE=default&TILEMATRIXSET=c&FORMAT=tiles&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}&tk={k}",
    "cia": "http://t{s}.tianditu.gov.cn/cia_c/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=cia&STYLE=default&TILEMATRIXSET=c&FORMAT=tiles&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}&tk={k}",
}
TD_URLS = {name: url.replace('http://', 'https://') for name, url in TD_URLS.items()}

# ---------- 瓦片坐标转换 ----------
def get_tile_colrow(lon, lat, z):
    ncols = 2**z
    nrows = 2**(z - 1)
    tile_w = 360.0 / ncols
    tile_h = 180.0 / nrows
    col = int((lon + 180.0) / tile_w)
    row = int((90.0 - lat) / tile_h)
    return col, row

def get_tile_bounds(col, row, z):
    ncols = 2**z
    nrows = 2**(z - 1)
    tile_w = 360.0 / ncols
    tile_h = 180.0 / nrows
    minx = col * tile_w - 180.0
    maxx = (col + 1) * tile_w - 180.0
    maxy = 90.0 - row * tile_h
    miny = 90.0 - (row + 1) * tile_h
    return minx, miny, maxx, maxy

# ---------- 瓦片下载 ----------
_key_idx = 0
def get_key():
    global _key_idx
    keys = CONFIG["tianditu_keys"]
    k = keys[_key_idx % len(keys)]
    _key_idx += 1
    return k

def fetch_tile(url_template, z, x, y, cache_dir, tile_type="base"):
    cache_file = os.path.join(cache_dir, f"{tile_type}/{z}/{y}/{x}.png")
    if os.path.exists(cache_file):
        try:
            with Image.open(cache_file) as cached:
                return cached.convert("RGBA")
        except OSError:
            os.remove(cache_file)
    for _ in range(min(len(CONFIG['tianditu_keys']), 3)):
        url = url_template.format(s=(x+y)%8, z=z, x=x, y=y, k=get_key())
        try:
            r = requests.get(url, timeout=12, headers={"User-Agent":"school-district-pdf"})
            if r.status_code == 200:
                with Image.open(io.BytesIO(r.content)) as source:
                    img = source.convert("RGBA")
                os.makedirs(os.path.dirname(cache_file), exist_ok=True)
                img.save(cache_file)
                time.sleep(CONFIG["request_interval"])
                return img
        except (requests.RequestException, OSError):
            continue
    return None

def build_basemap(minx, miny, maxx, maxy, z, cache_dir):
    c1, r1 = get_tile_colrow(minx, maxy, z)
    c2, r2 = get_tile_colrow(maxx, miny, z)
    tile_w = 256
    cols = c2 - c1 + 1
    rows = r2 - r1 + 1
    if cols <= 0 or rows <= 0 or cols * rows > 512:
        raise ValueError('学区范围过大，请上传单所学校的学区文件。')
    base_type = CONFIG["base_map_type"]
    anno_type = "cva" if base_type == "vec" else "cia"
    composite = Image.new("RGBA", (cols * tile_w, rows * tile_w), (255,255,255,255))
    completed = 0
    for c in range(c1, c2 + 1):
        for r in range(r1, r2 + 1):
            img = fetch_tile(TD_URLS[base_type], z, c, r, cache_dir, base_type)
            if img:
                composite.paste(img, ((c - c1) * tile_w, (r - r1) * tile_w))
            else:
                raise RuntimeError('底图下载失败，请检查网络、天地图服务端 Key 及其配额后重试。')
            if CONFIG["show_annotation"]:
                img_anno = fetch_tile(TD_URLS[anno_type], z, c, r, cache_dir, anno_type)
                if img_anno:
                    composite.paste(img_anno, ((c - c1) * tile_w, (r - r1) * tile_w), img_anno)
                else:
                    raise RuntimeError('地图注记下载失败，请检查 Key，或关闭地图文字注记后重试。')
            completed += 1
            print(f'[PROGRESS] {completed}/{cols * rows}', flush=True)
    t_minx, _, _, t_maxy = get_tile_bounds(c1, r1, z)
    _, t_miny, t_maxx, _ = get_tile_bounds(c2, r2, z)
    return composite, (t_minx, t_miny, t_maxx, t_maxy)

def choose_zoom(width_deg, height_deg, min_px):
    # 选择满足输出像素的最低层级，避免小图也下载数百张高层级瓦片。
    best = 1
    for z in range(1, 20):
        tile_deg = 360.0 / 2**z
        cols = int(width_deg / tile_deg) + 2
        rows = int(height_deg / tile_deg) + 2
        if cols * rows > 512:
            break
        best = z
        if max(width_deg, height_deg) / tile_deg * 256 >= min_px:
            return z
    return best

# ---------- 绘制单页 ----------
def plot_one(gdf, output_pdf, cache_dir):
    # 提取学校名称
    school_name = CONFIG.get('school_name') or os.path.splitext(os.path.basename(output_pdf))[0]
    if 'name' in gdf.columns and gdf['name'].notna().any():
        school_name = str(gdf.loc[gdf['name'].notna(), 'name'].iloc[0]).strip() or school_name
    
    # 缓冲出视野（3857下buffer米数，再转回4326）
    gdf_proj = gdf.to_crs(epsg=3857)
    union_geom = gdf_proj.union_all() if hasattr(gdf_proj, 'union_all') else gdf_proj.unary_union
    view_3857 = union_geom.buffer(CONFIG["buffer_meters"])
    view_4326 = gpd.GeoDataFrame(geometry=[view_3857], crs='EPSG:3857').to_crs(epsg=4326).iloc[0].geometry
    minx, miny, maxx, maxy = view_4326.bounds
    w, h = maxx - minx, maxy - miny
    
    # A4横版
    page_w, page_h = 11.69, 8.27
    aspect = w / h if h > 0 else 1
    if aspect > page_w / page_h:
        fig_w, fig_h = page_w, page_w / aspect
    else:
        fig_w, fig_h = page_h * aspect, page_h
    target_px = int(max(fig_w, fig_h) * CONFIG["dpi"])
    
    # 下载底图
    z = choose_zoom(w, h, target_px)
    print(f"    下载底图 z={z} ...", end="", flush=True)
    basemap_img, (t_minx, t_miny, t_maxx, t_maxy) = build_basemap(minx, miny, maxx, maxy, z, cache_dir)
    print(" OK")
    
    # 绘图
    fig, ax = plt.subplots(figsize=(page_w, page_h))
    fig.subplots_adjust(left=0, right=1, bottom=0, top=1)
    
    ax.imshow(np.array(basemap_img), extent=[t_minx, t_maxx, t_miny, t_maxy],
              interpolation='nearest', aspect='equal', zorder=0)
    
    # 绘制所有多边形（同一学校，蓝填充+红边）
    gdf.plot(ax=ax, facecolor='#1f77b4', edgecolor='#d62728',
             linewidth=0.5, alpha=0.32, zorder=5)
    
    # 每个多边形中心标注名称
    for _, row in gdf.iterrows():
        parts = row.geometry.geoms if row.geometry.geom_type == 'MultiPolygon' else [row.geometry]
        for part in parts:
            c = part.representative_point()
            ax.text(c.x, c.y, school_name, fontsize=10, fontweight='bold',
                ha='center', va='center', color='#d62728', zorder=10,
                bbox=dict(boxstyle='round,pad=0.3', facecolor='yellow',
                         edgecolor='#d62728', alpha=0.95))
    
    # 锁定视野
    ax.set_xlim(minx, maxx)
    ax.set_ylim(miny, maxy)
    ax.axis('off')
    
    # 图例
    legend_elements = [
        mpatches.Patch(facecolor='#1f77b4', edgecolor='#d62728', linewidth=0.5,
                       label=f'学区范围：{school_name}'),
    ]
    ax.legend(handles=legend_elements, loc='upper left', fontsize=9,
              framealpha=0.85, edgecolor='#cccccc')
    
    # 保存
    with PdfPages(output_pdf) as pdf:
        pdf.savefig(fig, dpi=CONFIG["dpi"])
    plt.close(fig)
    print(f"  [OK] {school_name} -> {output_pdf}")

# ---------- 主流程 ----------
def parse_args():
    """解析命令行参数，同时保留原有的最简调用方式。"""
    parser = argparse.ArgumentParser(
        description='将单个学区 GeoJSON 导出为带天地图底图的 A4 横版 PDF。'
    )
    parser.add_argument('input_file', help='输入 GeoJSON 文件路径')
    parser.add_argument('output_pdf', nargs='?', default='./output.pdf', help='输出 PDF 路径')
    parser.add_argument('--buffer', type=int, default=CONFIG['buffer_meters'],
                        help='学区边界外扩距离（米）')
    parser.add_argument('--dpi', type=int, choices=[150, 300, 450, 600], default=CONFIG['dpi'],
                        help='PDF 输出精度')
    parser.add_argument('--base-map', choices=['vec', 'img'], default=CONFIG['base_map_type'],
                        help='底图类型：vec=矢量地图，img=卫星影像')
    parser.add_argument('--no-annotation', action='store_true', help='不叠加底图注记')
    parser.add_argument('--key', action='append', dest='keys',
                        help='天地图服务端 Key；可重复传入多个 Key 轮换使用')
    parser.add_argument('--cache-dir', default=CONFIG['tile_cache_dir'], help='瓦片缓存目录')
    return parser.parse_args()


def main():
    args = parse_args()
    input_file = args.input_file
    output_pdf = args.output_pdf

    # 允许命令行或网页工具按任务覆盖出图参数，未提供时仍使用原有默认配置。
    CONFIG['buffer_meters'] = args.buffer
    CONFIG['dpi'] = args.dpi
    CONFIG['base_map_type'] = args.base_map
    CONFIG['show_annotation'] = not args.no_annotation
    CONFIG['tile_cache_dir'] = args.cache_dir
    if args.keys:
        CONFIG['tianditu_keys'] = args.keys

    if args.buffer < 0:
        print('[!] 视野外扩距离不能小于 0')
        return
    output_pdf = os.path.abspath(output_pdf)
    
    if not CONFIG["tianditu_keys"] or "你的Key" in str(CONFIG["tianditu_keys"]):
        raise ValueError('请填写天地图服务端 Key')
    
    if not os.path.isfile(input_file):
        raise ValueError(f'文件不存在: {input_file}')
    
    print(f"[*] 读取: {input_file}")
    gdf = gpd.read_file(input_file)
    gdf = gdf[gdf.geometry.type.isin(['Polygon','MultiPolygon'])].copy()
    
    if len(gdf) == 0:
        raise ValueError('文件中没有 Polygon / MultiPolygon 学区边界。')
    if gdf.geometry.is_empty.any() or not gdf.geometry.is_valid.all():
        raise ValueError('学区包含空或无效几何，请先修复 GeoJSON。')
    if gdf.crs is None:
        gdf = gdf.set_crs(epsg=4326)
    gdf = gdf.to_crs(epsg=4326)
    bounds = gdf.total_bounds
    if not np.isfinite(bounds).all() or bounds[0] < -180 or bounds[2] > 180 or bounds[1] <= -85 or bounds[3] >= 85:
        raise ValueError('坐标超出支持范围，请检查文件坐标系。')
    plt.rcParams['font.sans-serif'] = [CONFIG['font'], 'Microsoft YaHei', 'PingFang SC', 'Arial Unicode MS', 'DejaVu Sans']
    
    os.makedirs(CONFIG["tile_cache_dir"], exist_ok=True)
    out_dir = os.path.dirname(output_pdf)
    if out_dir and not os.path.exists(out_dir):
        os.makedirs(out_dir, exist_ok=True)
    
    plot_one(gdf, output_pdf, CONFIG["tile_cache_dir"])

def main():
    parser = argparse.ArgumentParser(description='单学区 GeoJSON 转 PDF')
    parser.add_argument('input_file')
    parser.add_argument('output_pdf', nargs='?', default='./output.pdf')
    parser.add_argument('--config', help='JSON 配置文件（由本地 Web 工具传入）')
    args = parser.parse_args()
    if args.config:
        with open(args.config, encoding='utf-8') as source:
            CONFIG.update(json.load(source))
    try:
        generate_pdf(args.input_file, args.output_pdf)
    except Exception as exc:
        print(f'[ERROR] {exc}', flush=True)
        sys.exit(1)

if __name__ == '__main__':
    main()
