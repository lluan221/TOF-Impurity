"""从 Unimod 下载 XML 并编译为 SQLite 数据库 (data/unimod.db).

用法:
    python scripts/build_unimod_db.py                # 默认: 下载 → 编译
    python scripts/build_unimod_db.py --force        # 强制重新下载 (忽略缓存)
    python scripts/build_unimod_db.py --check        # 只检查 XML 是否有更新, 不重写 db
    python scripts/build_unimod_db.py --data-dir DIR # 自定义 data/ 目录路径

仅依赖标准库 + 已安装的 requests (项目 requirements_win.txt 已有).
"""
import argparse
import hashlib
import os
import shutil
import sqlite3
import sys
import tempfile
import warnings
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

try:
    import requests
except ImportError:
    print("[FATAL] requests not installed. pip install requests", file=sys.stderr)
    sys.exit(1)


# ============================================================
# 配置
# ============================================================

UNIMOD_URLS = [
    "https://www.unimod.org/xml/unimod.xml",
    "https://raw.githubusercontent.com/HUPO-PSI/unimod/master/xml/unimod.xml",
]
MIN_XML_BYTES = 100_000   # < 100KB 视为下载失败
TIMEOUT = 60             # 下载超时 (秒)
UA = "TOF-Impurity-data-builder/1.0 (+https://www.unimod.org)"


# ============================================================
# 下载
# ============================================================

def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _http_get(url: str) -> bytes:
    """带超时和 User-Agent 的 HTTP GET."""
    r = requests.get(url, timeout=TIMEOUT, headers={"User-Agent": UA})
    r.raise_for_status()
    return r.content


def download_unimod_xml(data_dir: Path, force: bool = False) -> Tuple[Path, str, str]:
    """下载或复用缓存的 unimod.xml.

    Returns: (xml_path, sha256, source_url)
    """
    data_dir.mkdir(parents=True, exist_ok=True)
    cached = data_dir / "unimod.xml"
    meta_file = data_dir / "unimod.xml.sha256"

    # 1. 命中缓存且未 force
    if not force and cached.exists() and meta_file.exists():
        actual = _sha256(cached)
        expected = meta_file.read_text(encoding="utf-8").strip()
        if actual == expected and cached.stat().st_size >= MIN_XML_BYTES:
            print(f"[cache] reuse {cached.name} ({cached.stat().st_size:,} bytes, sha256={actual[:12]}...)")
            return cached, actual, "(cached)"

    # 2. 尝试下载
    last_err: Optional[Exception] = None
    for url in UNIMOD_URLS:
        try:
            print(f"[download] GET {url}")
            content = _http_get(url)
            if len(content) < MIN_XML_BYTES:
                raise ValueError(f"response too small ({len(content)} bytes)")
            break
        except Exception as e:
            last_err = e
            warnings.warn(f"[download] {url} failed: {e}")
            continue
    else:
        # 所有 URL 失败
        if cached.exists() and cached.stat().st_size >= MIN_XML_BYTES:
            warnings.warn(f"[download] all mirrors failed; reusing stale cache {cached}")
            return cached, _sha256(cached), "(stale cache)"
        raise SystemExit(f"[FATAL] cannot download unimod.xml: {last_err}")

    # 3. 原子写入 (避免下载中途残留)
    tmp = cached.with_suffix(".xml.tmp")
    try:
        tmp.write_bytes(content)
        sha = _sha256(tmp)
        meta_file.write_text(sha, encoding="utf-8")
        shutil.move(str(tmp), str(cached))
    finally:
        if tmp.exists():
            tmp.unlink()

    print(f"[download] saved {cached.name} ({len(content):,} bytes, sha256={sha[:12]}...)")
    return cached, sha, url


# ============================================================
# 解析
# ============================================================

def _strip_ns(tag: str) -> str:
    """去掉 {namespace} 或 prefix: 前缀."""
    if "}" in tag:
        return tag.split("}", 1)[1]
    if ":" in tag:
        return tag.split(":", 1)[1]
    return tag


def _parse_composition(s: Optional[str]) -> Optional[str]:
    """将 'H(2) C(2) O(1)' 转为 JSON 串 '{"H":2,"C":2,"O":1}'. 失败返回 None."""
    if not s:
        return None
    out: Dict[str, int] = {}
    for tok in s.split():
        tok = tok.strip()
        if not tok:
            continue
        if "(" in tok:
            sym, num = tok.split("(", 1)
            num = num.rstrip(")")
            try:
                out[sym] = int(num)
            except ValueError:
                continue
        else:
            # 无括号 = 1
            out[tok] = 1
    return str(out).replace("'", '"') if out else None


class _ModRecord:
    __slots__ = ("id", "title", "full_name", "mono_mass", "avg_mass",
                 "composition", "category", "specificities")

    def __init__(self):
        self.id = 0
        self.title = ""
        self.full_name = ""
        self.mono_mass = 0.0
        self.avg_mass: Optional[float] = None
        self.composition: Optional[str] = None
        self.category: Optional[str] = None
        self.specificities: List[Dict] = []


def _parse(xml_path: Path) -> List[_ModRecord]:
    """流式解析 Unimod XML → _ModRecord 列表."""
    out: List[_ModRecord] = []
    current: Optional[_ModRecord] = None
    spec_count = 0

    for event, elem in ET.iterparse(str(xml_path), events=("start", "end")):
        tag = _strip_ns(elem.tag)
        if event == "start" and tag == "mod":
            current = _ModRecord()
            current.id = int(elem.get("record_id", "0"))
            current.title = elem.get("title", "") or ""
            current.full_name = elem.get("full_name", "") or ""
        elif event == "end":
            if tag == "specificity" and current is not None:
                spec_count += 1
                current.specificities.append({
                    "residue": elem.get("site", ""),
                    "position": elem.get("position", ""),
                    "mono_mass": None,   # specificity 一般无独立 mass, 用 mod.mono_mass
                    "classification": elem.get("classification", ""),
                    "hidden": elem.get("hidden", "0") == "1",
                })
                elem.clear()
            elif tag == "delta" and current is not None:
                try:
                    current.mono_mass = float(elem.get("mono_mass", "0") or 0)
                except (TypeError, ValueError):
                    current.mono_mass = 0.0
                try:
                    avg = elem.get("avge_mass")
                    current.avg_mass = float(avg) if avg else None
                except (TypeError, ValueError):
                    current.avg_mass = None
                current.composition = _parse_composition(elem.get("composition"))
                elem.clear()
            elif tag == "mod" and current is not None:
                # 决定 category: 取首个非 hidden 的 specificity classification
                for sp in current.specificities:
                    if not sp["hidden"] and sp["classification"]:
                        current.category = sp["classification"]
                        break
                if current.category is None:
                    for sp in current.specificities:
                        if sp["classification"]:
                            current.category = sp["classification"]
                            break
                if current.mono_mass != 0.0:
                    out.append(current)
                current = None
                elem.clear()

    print(f"[parse] {len(out)} modifications, {spec_count} specificities")
    return out


# ============================================================
# SQLite 写入
# ============================================================

SCHEMA = """
CREATE TABLE IF NOT EXISTS modifications (
    id          INTEGER PRIMARY KEY,
    title       TEXT NOT NULL,
    full_name   TEXT NOT NULL,
    mono_mass   REAL NOT NULL,
    avg_mass    REAL,
    composition TEXT,
    category    TEXT,
    updated_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_mod_mass ON modifications(mono_mass);

CREATE TABLE IF NOT EXISTS specificities (
    mod_id        INTEGER NOT NULL,
    residue       TEXT NOT NULL,
    position      TEXT NOT NULL,
    mono_mass     REAL,
    classification TEXT,
    hidden        INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (mod_id) REFERENCES modifications(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_spec_residue ON specificities(residue, mono_mass);
CREATE INDEX IF NOT EXISTS idx_spec_mod     ON specificities(mod_id);

CREATE TABLE IF NOT EXISTS metadata (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


def write_db(mods: List[_ModRecord], db_path: Path,
             xml_sha: str, source_url: str) -> None:
    """原子写入 SQLite (失败时 db 文件保持上次成功状态)."""
    if db_path.exists():
        backup = db_path.with_suffix(".db.bak")
        shutil.copy2(str(db_path), str(backup))

    tmp_fd, tmp_path = tempfile.mkstemp(suffix=".db.tmp", dir=str(db_path.parent))
    try:
        os.close(tmp_fd)
        conn = sqlite3.connect(tmp_path)
        try:
            conn.executescript(SCHEMA)
            now = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")

            # 批量 INSERT modifications
            conn.executemany(
                "INSERT INTO modifications "
                "(id, title, full_name, mono_mass, avg_mass, composition, category, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [(m.id, m.title, m.full_name, m.mono_mass,
                  m.avg_mass, m.composition, m.category, now)
                 for m in mods],
            )

            # 批量 INSERT specificities (展平)
            spec_rows = []
            for m in mods:
                for sp in m.specificities:
                    spec_rows.append((
                        m.id, sp["residue"], sp["position"],
                        m.mono_mass if sp["mono_mass"] is None else sp["mono_mass"],
                        sp["classification"] or None,
                        1 if sp["hidden"] else 0,
                    ))
            conn.executemany(
                "INSERT INTO specificities "
                "(mod_id, residue, position, mono_mass, classification, hidden) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                spec_rows,
            )

            # metadata
            conn.executemany(
                "INSERT OR REPLACE INTO metadata (key, value) VALUES (?, ?)",
                [
                    ("xml_sha256", xml_sha),
                    ("xml_source", source_url),
                    ("built_at", now),
                    ("record_count", str(len(mods))),
                    ("spec_count", str(len(spec_rows))),
                    ("schema_version", "1"),
                ],
            )

            conn.commit()
        finally:
            conn.close()

        # 原子替换
        shutil.move(tmp_path, str(db_path))
        if db_path.with_suffix(".db.bak").exists():
            db_path.with_suffix(".db.bak").unlink()
    except Exception:
        if Path(tmp_path).exists():
            Path(tmp_path).unlink()
        raise


# ============================================================
# 入口
# ============================================================

def main() -> int:
    parser = argparse.ArgumentParser(
        description="下载 Unimod XML 并编译为 SQLite db (data/unimod.db)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--force", action="store_true",
                        help="强制重新下载 XML, 忽略缓存")
    parser.add_argument("--check", action="store_true",
                        help="只检查 XML 是否有更新, 不重写 db")
    parser.add_argument("--data-dir", type=Path, default=None,
                        help="data/ 目录路径 (默认: 脚本同级 ../data)")
    args = parser.parse_args()

    data_dir = args.data_dir or Path(__file__).resolve().parent.parent / "data"
    db_path = data_dir / "unimod.db"

    xml_path, sha, source = download_unimod_xml(data_dir, force=args.force)

    if args.check:
        print(f"[check] XML sha256={sha[:12]}..., source={source}")
        if db_path.exists():
            with sqlite3.connect(str(db_path)) as c:
                row = c.execute("SELECT value FROM metadata WHERE key='xml_sha256'").fetchone()
                if row and row[0] == sha:
                    print("[check] db is up-to-date")
                    return 0
                print("[check] db is stale; rerun without --check to rebuild")
                return 1
        print("[check] db does not exist")
        return 1

    mods = _parse(xml_path)
    if not mods:
        print("[FATAL] no modifications parsed", file=sys.stderr)
        return 1

    write_db(mods, db_path, sha, source)
    print(f"[done] {db_path} ({db_path.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())