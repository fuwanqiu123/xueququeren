#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
通用 Excel 地址与房屋底账匹配工具

用法示例：
    python python-tools/match_address_excel.py \
        --input "tmp_data/养老院地址清洗后.xlsx" \
        --address-field "地址_清洗后" \
        --output "tmp_data/养老院匹配结果.xlsx" \
        --clean-district 0

参数说明：
    --input          输入 Excel 文件路径
    --address-field  存放地址的列名
    --output         输出 Excel 文件路径（可选，默认在原文件名后加"匹配结果"）
    --clean-district 是否清洗开头行政区前缀，1=是，0=否（默认 0）
"""

import argparse
import os
import re
import time
from datetime import datetime

import pandas as pd
import psycopg

# ============================================
# 数据库配置（与 server.py 保持一致）
# ============================================
DB_CONFIG = {
    "host": os.environ.get("DB_HOST", "127.0.0.1"),
    "port": int(os.environ.get("DB_PORT", "5432")),
    "dbname": os.environ.get("DB_NAME", "postgres"),
    "user": os.environ.get("DB_USER", "postgres"),
    "password": os.environ.get("DB_PASSWORD", "135086"),
}
TABLE_NAME = "北京市400万房屋底账"

# 基本匹配（模糊匹配）的相似度阈值
SIMILARITY_THRESHOLD = 0.8

# 北京市行政区前缀（长的放前面，优先匹配）
BEIJING_DISTRICT_PREFIXES = [
    "北京市东城区", "北京市西城区", "北京市朝阳区", "北京市丰台区",
    "北京市石景山区", "北京市海淀区", "北京市门头沟区", "北京市房山区",
    "北京市通州区", "北京市顺义区", "北京市昌平区", "北京市大兴区",
    "北京市怀柔区", "北京市平谷区", "北京市密云区", "北京市延庆区",
    "东城区", "西城区", "朝阳区", "丰台区", "石景山区", "海淀区",
    "门头沟区", "房山区", "通州区", "顺义区", "昌平区", "大兴区",
    "怀柔区", "平谷区", "密云区", "延庆区", "北京市",
]


def get_db_connection():
    """获取数据库连接"""
    return psycopg.connect(
        host=DB_CONFIG["host"],
        port=DB_CONFIG["port"],
        dbname=DB_CONFIG["dbname"],
        user=DB_CONFIG["user"],
        password=DB_CONFIG["password"],
        connect_timeout=10,
    )


def ensure_pg_trgm(conn):
    """确保 pg_trgm 扩展已启用"""
    with conn.cursor() as cur:
        cur.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")
        conn.commit()


def remove_district_prefix(address):
    """
    去掉地址开头的行政区名称。
    只匹配完整的行政区名，避免误删小区名。
    """
    for prefix in BEIJING_DISTRICT_PREFIXES:
        if address.startswith(prefix):
            remainder = address[len(prefix):].lstrip()
            return remainder if remainder else address
    return address


def normalize_address(address, clean_district=False):
    """
    地址标准化预处理。
    1. 可选：去掉开头行政区名称；
    2. 把 "数字楼/栋" 统一补成 "数字号楼"。
    """
    if not address:
        return address
    addr = str(address).strip()
    if clean_district:
        addr = remove_district_prefix(addr)
    # 将 "X楼"、"X栋" 补为 "X号楼"；正则保证 "X号楼" 不会被重复处理。
    addr = re.sub(r"(\d+)楼", r"\1号楼", addr)
    addr = re.sub(r"(\d+)栋", r"\1号楼", addr)
    return addr


def exact_match(conn, address):
    """完全匹配"""
    with conn.cursor() as cur:
        cur.execute(
            f'SELECT * FROM "{TABLE_NAME}" WHERE adress = %s LIMIT 1;',
            (address,),
        )
        row = cur.fetchone()
        if row:
            attrs = {d.name: row[i] for i, d in enumerate(cur.description)}
            return attrs, 1.0
    return None, 0.0


def fuzzy_match(conn, address):
    """模糊匹配：使用 pg_trgm"""
    with conn.cursor() as cur:
        cur.execute(
            f'SELECT *, similarity(adress, %s) AS sim '
            f'FROM "{TABLE_NAME}" '
            f'WHERE adress %% %s '
            f'ORDER BY sim DESC LIMIT 1;',
            (address, address),
        )
        row = cur.fetchone()
        if row:
            attrs = {
                d.name: row[i]
                for i, d in enumerate(cur.description)
                if d.name != "sim"
            }
            sim = float(row[-1])
            return attrs, sim
    return None, 0.0


def contains_match(conn, address):
    """包含匹配：数据库地址包含输入地址"""
    with conn.cursor() as cur:
        cur.execute(
            f'SELECT *, similarity(adress, %s) AS sim '
            f'FROM "{TABLE_NAME}" '
            f'WHERE adress LIKE %s '
            f'ORDER BY length(adress) ASC, similarity(adress, %s) DESC '
            f'LIMIT 1;',
            (address, f"%{address}%", address),
        )
        row = cur.fetchone()
        if row:
            attrs = {
                d.name: row[i]
                for i, d in enumerate(cur.description)
                if d.name != "sim"
            }
            sim = float(row[-1])
            return attrs, sim
    return None, 0.0


def match_address(conn, address, cache, clean_district=False):
    """对单个地址进行匹配"""
    if not address or not str(address).strip():
        return {
            "match_status": "地址为空",
            "matched_adress": None,
            "pfhouseid": None,
            "similarity": 0.0,
            "db_qxname": None,
            "db_jdname": None,
            "db_ldname": None,
        }

    addr_key = str(address).strip()
    normalized_key = normalize_address(addr_key, clean_district=clean_district)
    cache_key = normalized_key
    if cache_key in cache:
        return cache[cache_key]

    # 1. 完全匹配
    attrs, sim = exact_match(conn, normalized_key)
    match_type = "exact"

    # 2. 高阈值模糊匹配
    if attrs is None:
        attrs, sim = fuzzy_match(conn, normalized_key)
        match_type = "fuzzy"

    # 3. 包含匹配
    if attrs is None or sim < SIMILARITY_THRESHOLD:
        contains_attrs, contains_sim = contains_match(conn, normalized_key)
        if contains_attrs is not None:
            attrs, sim = contains_attrs, contains_sim
            match_type = "contains"

    if attrs is None:
        result = {
            "match_status": "未匹配",
            "matched_adress": None,
            "pfhouseid": None,
            "similarity": 0.0,
            "db_qxname": None,
            "db_jdname": None,
            "db_ldname": None,
        }
    elif match_type == "contains":
        result = {
            "match_status": "包含匹配",
            "matched_adress": attrs.get("adress"),
            "pfhouseid": attrs.get("pfhouseid"),
            "similarity": sim,
            "db_qxname": attrs.get("qxname"),
            "db_jdname": attrs.get("jdname"),
            "db_ldname": attrs.get("ldname"),
        }
    elif sim >= 1.0:
        result = {
            "match_status": "完全匹配",
            "matched_adress": attrs.get("adress"),
            "pfhouseid": attrs.get("pfhouseid"),
            "similarity": sim,
            "db_qxname": attrs.get("qxname"),
            "db_jdname": attrs.get("jdname"),
            "db_ldname": attrs.get("ldname"),
        }
    elif sim >= SIMILARITY_THRESHOLD:
        result = {
            "match_status": "基本匹配",
            "matched_adress": attrs.get("adress"),
            "pfhouseid": attrs.get("pfhouseid"),
            "similarity": sim,
            "db_qxname": attrs.get("qxname"),
            "db_jdname": attrs.get("jdname"),
            "db_ldname": attrs.get("ldname"),
        }
    else:
        result = {
            "match_status": "未匹配",
            "matched_adress": None,
            "pfhouseid": None,
            "similarity": sim,
            "db_qxname": None,
            "db_jdname": None,
            "db_ldname": None,
        }
    cache[cache_key] = result
    return result


def main():
    parser = argparse.ArgumentParser(description="Excel 地址与房屋底账匹配工具")
    parser.add_argument("--input", required=True, help="输入 Excel 文件路径")
    parser.add_argument("--address-field", required=True, help="存放地址的列名")
    parser.add_argument("--output", help="输出 Excel 文件路径（可选）")
    parser.add_argument("--clean-district", type=int, default=0, help="是否清洗开头行政区前缀，1=是，0=否（默认 0）")
    args = parser.parse_args()

    input_file = args.input
    address_field = args.address_field
    clean_district = bool(args.clean_district)

    if args.output:
        output_file = args.output
    else:
        base, ext = os.path.splitext(input_file)
        output_file = f"{base}_匹配结果{ext}"

    print(f"[{datetime.now().isoformat()}] 开始读取 Excel: {input_file}")
    if not os.path.exists(input_file):
        raise FileNotFoundError(f"输入文件不存在: {input_file}")

    df = pd.read_excel(input_file)
    total = len(df)
    print(f"[{datetime.now().isoformat()}] 共读取 {total} 条记录")

    if address_field not in df.columns:
        raise ValueError(f"Excel 中缺少字段: {address_field}，实际列名为: {list(df.columns)}")

    print(f"[{datetime.now().isoformat()}] 正在连接数据库 {DB_CONFIG['host']}:{DB_CONFIG['port']}/{DB_CONFIG['dbname']} ...")
    with get_db_connection() as conn:
        ensure_pg_trgm(conn)
        print(f"[{datetime.now().isoformat()}] 数据库连接成功，开始逐条匹配（阈值 {SIMILARITY_THRESHOLD}，清洗行政区={clean_district}）...")

        cache = {}
        results = []
        start_time = time.time()

        for idx, row in df.iterrows():
            address = row[address_field]
            match_result = match_address(conn, address, cache, clean_district=clean_district)
            results.append(match_result)

            if (idx + 1) % 100 == 0 or (idx + 1) == total:
                elapsed = time.time() - start_time
                print(
                    f"[{datetime.now().isoformat()}] 已处理 {idx + 1}/{total}，"
                    f"耗时 {elapsed:.1f}s，缓存命中 {len(cache)} 个唯一地址"
                )

    result_df = pd.DataFrame(results)
    output_df = pd.concat([df.reset_index(drop=True), result_df], axis=1)

    status_counts = output_df["match_status"].value_counts().to_dict()
    print(f"\n[{datetime.now().isoformat()}] 匹配完成，统计如下:")
    for status, count in status_counts.items():
        print(f"  - {status}: {count} 条")

    # 输出到 Excel，多 Sheet
    actual_output_file = output_file
    try:
        with pd.ExcelWriter(actual_output_file, engine="openpyxl") as writer:
            output_df.to_excel(writer, sheet_name="全部结果", index=False)
            for status in ["完全匹配", "包含匹配", "基本匹配", "未匹配", "地址为空"]:
                if status in status_counts:
                    sub_df = output_df[output_df["match_status"] == status]
                    sheet_name = status.replace("匹配", "")
                    sub_df.to_excel(writer, sheet_name=sheet_name, index=False)
    except PermissionError:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        actual_output_file = output_file.replace(".xlsx", f"_{ts}.xlsx")
        print(f"\n[{datetime.now().isoformat()}] 警告: 默认输出文件被占用，将保存到备用路径")
        with pd.ExcelWriter(actual_output_file, engine="openpyxl") as writer:
            output_df.to_excel(writer, sheet_name="全部结果", index=False)
            for status in ["完全匹配", "包含匹配", "基本匹配", "未匹配", "地址为空"]:
                if status in status_counts:
                    sub_df = output_df[output_df["match_status"] == status]
                    sheet_name = status.replace("匹配", "")
                    sub_df.to_excel(writer, sheet_name=sheet_name, index=False)

    print(f"\n[{datetime.now().isoformat()}] 结果已保存到: {actual_output_file}")


if __name__ == "__main__":
    main()
