"""
pipelines/download_mdic_data.py
功能：
1. 从巴西发展、工业、贸易和服务部 (MDIC) 官方静态服务器下载：
   - 关联参考字典表：PAIS.csv（国家代码表）、NCM_UNIDADE.csv（计量单位表）
   - 年度进口原始数据：IMP_2023.csv, IMP_2024.csv, IMP_2025.csv（及可选 2026）
2. 支持断点检查（已下载的完整文件不重复下载）与实时下载进度显示
"""

from pathlib import Path
import requests
import urllib3

# 禁用部分巴西政府网站 SSL 证书链校验告警
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"

# MDIC 官方公开数据直链（balanca.economia.gov.br 为 MDIC 外贸统计官方分发域名）
MDIC_FILES = {
    # 1. 关联参考字典表
    "PAIS.csv": "https://balanca.economia.gov.br/balanca/bd/tabelas/PAIS.csv",
    "NCM_UNIDADE.csv": "https://balanca.economia.gov.br/balanca/bd/tabelas/NCM_UNIDADE.csv",
    # 2. 年度进口原始贸易数据（单文件约 150MB - 280MB）
    "IMP_2023.csv": "https://balanca.economia.gov.br/balanca/bd/comexstat-bd/ncm/IMP_2023.csv",
    "IMP_2024.csv": "https://balanca.economia.gov.br/balanca/bd/comexstat-bd/ncm/IMP_2024.csv",
    "IMP_2025.csv": "https://balanca.economia.gov.br/balanca/bd/comexstat-bd/ncm/IMP_2025.csv",
    "IMP_2026.csv": "https://balanca.economia.gov.br/balanca/bd/comexstat-bd/ncm/IMP_2026.csv",
}


def download_file_with_progress(filename: str, url: str, target_dir: Path) -> bool:
    """流式下载大文件并打印实时进度"""
    target_path = target_dir / filename

    # 如果文件已存在且大于 1KB，跳过下载
    if target_path.exists() and target_path.stat().st_size > 1024:
        size_mb = target_path.stat().st_size / (1024 * 1024)
        print(f"[SKIP] {filename} 已存在 ({size_mb:.2f} MB)，跳过重复下载。")
        return True

    print(f"[DOWN] 正在连接官方服务器下载 {filename} ...")
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) BrazilEcommerceAgent/1.0"
    }

    try:
        resp = requests.get(
            url, headers=headers, stream=True, timeout=60, verify=False
        )
        if resp.status_code == 404:
            print(f"[WARN] 服务器返回 404，{filename} 暂未发布或路径不存在，已跳过。")
            return False
        resp.raise_for_status()

        total_size = int(resp.headers.get("content-length", 0))
        downloaded = 0
        chunk_size = 1024 * 1024  # 每次读取 1MB

        with open(target_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=chunk_size):
                if chunk:
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total_size > 0:
                        pct = (downloaded / total_size) * 100
                        mb_done = downloaded / (1024 * 1024)
                        mb_total = total_size / (1024 * 1024)
                        print(
                            f"\r       进度: {pct:5.1f}% ({mb_done:6.1f} MB / {mb_total:6.1f} MB)",
                            end="",
                            flush=True,
                        )
                    else:
                        mb_done = downloaded / (1024 * 1024)
                        print(f"\r       已下载: {mb_done:6.1f} MB", end="", flush=True)

        print(f"\n[OK]   {filename} 下载完成！")
        return True

    except Exception as e:
        print(f"\n[ERR]  下载 {filename} 失败: {e}")
        # 删除未下载完整的残缺文件
        if target_path.exists():
            target_path.unlink()
        return False


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    print(f"目标存储目录: {RAW_DIR}\n" + "=" * 60)

    results = {}
    for fname, url in MDIC_FILES.items():
        results[fname] = download_file_with_progress(fname, url, RAW_DIR)
        print("-" * 60)

    print("\n下载汇总状态：")
    for fname, ok in results.items():
        status = "成功/已就绪" if ok else "未下载/跳过"
        print(f"  - {fname:<18}: {status}")


if __name__ == "__main__":
    main()