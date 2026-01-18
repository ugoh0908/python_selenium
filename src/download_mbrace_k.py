import datetime as dt
import os
import time
import subprocess
from pathlib import Path

import requests

BASE = "https://www1.mbrace.or.jp/od2/K"  # Kのベース
OUT_DIR = Path("mbrace_k_download")
LZH_DIR = OUT_DIR / "lzh"
EXTRACT_DIR = OUT_DIR / "extracted"

# サーバ負荷配慮（秒）
SLEEP_SEC = 2.0

# タイムアウト
TIMEOUT = 20


def daterange(start: dt.date, end: dt.date):
    d = start
    while d <= end:
        yield d
        d += dt.timedelta(days=1)


def build_url(d: dt.date) -> str:
    yyyymm = d.strftime("%Y%m")
    yymmdd = d.strftime("%y%m%d")
    return f"{BASE}/{yyyymm}/k{yymmdd}.lzh"


def ensure_dirs():
    LZH_DIR.mkdir(parents=True, exist_ok=True)
    EXTRACT_DIR.mkdir(parents=True, exist_ok=True)


def head_exists(url: str, session: requests.Session) -> bool:
    try:
        r = session.head(url, timeout=TIMEOUT, allow_redirects=True)
        return r.status_code == 200
    except requests.RequestException:
        return False


def download(url: str, save_path: Path, session: requests.Session) -> bool:
    try:
        with session.get(url, timeout=TIMEOUT, stream=True) as r:
            if r.status_code != 200:
                return False
            tmp = save_path.with_suffix(save_path.suffix + ".part")
            with open(tmp, "wb") as f:
                for chunk in r.iter_content(chunk_size=1024 * 128):
                    if chunk:
                        f.write(chunk)
            os.replace(tmp, save_path)
            return True
    except requests.RequestException:
        return False


def extract_lzh(lzh_path: Path, dest_dir: Path) -> bool:
    """
    LZHをdest_dirへ解凍する。
    すでに *.TXT があれば解凍済みとみなしてスキップする（.DS_Store誤判定を避ける）。
    """
    dest_dir.mkdir(parents=True, exist_ok=True)

    # すでに TXT があるならスキップ
    if any(dest_dir.glob("*.TXT")):
        return True

    # ① macで最も安定：unar
    try:
        subprocess.run(
            ["unar", "-o", str(dest_dir), str(lzh_path)],
            check=True,
        )
        return True
    except FileNotFoundError:
        pass
    except subprocess.CalledProcessError:
        pass

    # ② lhasa（入っていれば）
    try:
        subprocess.run(
            ["lhasa", "x", str(lzh_path)],
            check=True,
            cwd=str(dest_dir),
        )
        return True
    except FileNotFoundError:
        pass
    except subprocess.CalledProcessError:
        pass

    # ③ lha（入っていれば）
    try:
        subprocess.run(
            ["lha", "x", str(lzh_path)],
            check=True,
            cwd=str(dest_dir),
        )
        return True
    except FileNotFoundError:
        pass
    except subprocess.CalledProcessError:
        pass

    return False


def extract_all_existing_lzh():
    """
    すでにダウンロード済みの *.lzh を全部解凍する（取りこぼし防止）。
    """
    extracted = 0
    failed = 0

    for lzh_path in sorted(LZH_DIR.glob("*.lzh")):
        dest = EXTRACT_DIR / lzh_path.stem
        try:
            ok = extract_lzh(lzh_path, dest)
            if ok:
                extracted += 1
            else:
                failed += 1
                print(f"[extract failed] {lzh_path}")
        except Exception:
            failed += 1
            print(f"[extract exception] {lzh_path}")

    print(f"[extract existing] extracted={extracted} failed={failed}")


def main():
    ensure_dirs()

    # ここを好きな期間に（例：2024年1月）
    start = dt.date(2024, 1, 1)
    end = dt.date(2024, 1, 31)

    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (compatible; data-collector/1.0)"
    })

    downloaded = 0
    missing = 0
    extracted_ok = 0
    extract_failed = 0

    for d in daterange(start, end):
        url = build_url(d)
        lzh_name = f"k{d.strftime('%y%m%d')}.lzh"
        lzh_path = LZH_DIR / lzh_name
        dest = EXTRACT_DIR / lzh_path.stem  # extracted/k240101 みたいにする

        # すでにDL済みなら、解凍だけは確実にやる
        if lzh_path.exists():
            try:
                if extract_lzh(lzh_path, dest):
                    extracted_ok += 1
                else:
                    extract_failed += 1
                    print(f"[extract failed] {lzh_path}")
            except Exception:
                extract_failed += 1
                print(f"[extract exception] {lzh_path}")
            time.sleep(SLEEP_SEC)
            continue

        # 存在確認
        if not head_exists(url, session):
            missing += 1
            time.sleep(SLEEP_SEC)
            continue

        # DL → 解凍
        if download(url, lzh_path, session):
            downloaded += 1
            try:
                if extract_lzh(lzh_path, dest):
                    extracted_ok += 1
                else:
                    extract_failed += 1
                    print(f"[extract failed] {lzh_path}")
            except Exception:
                extract_failed += 1
                print(f"[extract exception] {lzh_path}")
        else:
            missing += 1

        time.sleep(SLEEP_SEC)

    # 最後に、既存の取りこぼしも一括で解凍しておく（保険）
    extract_all_existing_lzh()

    print("done.")
    print(f"downloaded={downloaded}")
    print(f"missing={missing}")
    print(f"extracted_ok={extracted_ok}")
    print(f"extract_failed={extract_failed}")
    print(f"saved: {OUT_DIR.resolve()}")


if __name__ == "__main__":
    main()
