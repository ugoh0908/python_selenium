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


def extract_lzh(lzh_path: Path, dest_dir: Path):
  # lhasa: lha x file.lzh -w=dest
  # lhasa のコマンドは "lha" として入るケースが多い
  # だめなら "lhasa" を試す
  for cmd in (["lha"], ["lhasa"]):
    try:
      subprocess.run(
        cmd + ["x", str(lzh_path), f"-w={dest_dir}"],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
      )
      return True
    except FileNotFoundError:
      continue
    except subprocess.CalledProcessError:
      return False
  raise RuntimeError("lha/lhasa が見つかりません。`brew install lhasa` を実行してください。")


def main():
  ensure_dirs()

  # ここを好きな期間に
  start = dt.date(2024, 1, 1)
  end = dt.date(2024, 1, 2)

  session = requests.Session()
  session.headers.update({
    "User-Agent": "Mozilla/5.0 (compatible; data-collector/1.0; +https://example.invalid)"
  })

  ok_count = 0
  miss_count = 0

  for d in daterange(start, end):
    url = build_url(d)
    lzh_name = f"k{d.strftime('%y%m%d')}.lzh"
    lzh_path = LZH_DIR / lzh_name
    dest = EXTRACT_DIR / d.strftime("%Y%m%d")
    dest.mkdir(parents=True, exist_ok=True)

    # すでにDL済みならスキップ
    if lzh_path.exists():
      ok_count += 1
      time.sleep(SLEEP_SEC)
      continue

    # まず存在確認（サーバ/通信の無駄を減らす）
    if not head_exists(url, session):
      miss_count += 1
      time.sleep(SLEEP_SEC)
      continue

    if download(url, lzh_path, session):
      ok_count += 1
      # 解凍（失敗してもDLは残す）
      extract_lzh(lzh_path, dest)
    else:
      miss_count += 1

    time.sleep(SLEEP_SEC)

  print(f"done. downloaded={ok_count}, missing_or_failed={miss_count}")
  print(f"saved: {OUT_DIR.resolve()}")


if __name__ == "__main__":
  main()
