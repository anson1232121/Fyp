# check_db.py
# Run:  python check_db.py
from __future__ import annotations

import os
import sys
from typing import Optional

try:
    # 可選：讀取 .env（若專案已在 settings.py 裡 load 過 .env，這段就只是保險）
    from dotenv import load_dotenv  # type: ignore
    load_dotenv()
except Exception:
    pass

from sqlalchemy import create_engine, text, inspect
from sqlalchemy.engine import URL


def mask_password(url: URL) -> str:
    try:
        return str(url.set(password="***"))
    except Exception:
        # SQLAlchemy 舊版 URL 物件可能沒有 set(); 退而求其次手動遮蔽
        s = str(url)
        return s.replace(f":{url.password}@", ":***@") if url.password else s


def get_engine_from_env() -> tuple:
    """從環境變數建立 engine；若無 DATABASE_URL，fallback 至 sqlite:///./app.db"""
    db_url = os.getenv("DATABASE_URL") or os.getenv("SQLALCHEMY_DATABASE_URL")
    if not db_url:
        db_url = "sqlite:///./app.db"

    connect_args = {}
    if db_url.startswith("sqlite"):
        connect_args = {"check_same_thread": False}

    engine = create_engine(db_url, connect_args=connect_args, pool_pre_ping=True)
    return engine, db_url


def main() -> int:
    print("=== DB Connectivity Check ===")
    engine, raw_url = get_engine_from_env()
    dialect = engine.dialect.name

    # 顯示連線資訊（遮蔽密碼）
    try:
        masked = mask_password(engine.url)
    except Exception:
        masked = raw_url.replace(raw_url.split("@")[0].split(":")[-1], "***") if "@" in raw_url else raw_url

    print(f"[1] Dialect       : {dialect}")
    print(f"[2] Connection URL: {masked}")

    try:
        with engine.connect() as conn:
            # 版本 & 基本環境
            if dialect == "postgresql":
                version = conn.execute(text("SELECT version()")).scalar()
                current_db = conn.execute(text("SELECT current_database()")).scalar()
                current_user = conn.execute(text("SELECT current_user")).scalar()
                current_schema = conn.execute(text("SELECT current_schema()")).scalar()
            elif dialect == "sqlite":
                version = conn.execute(text("SELECT sqlite_version()")).scalar()
                current_db = "sqlite file"
                current_user = None
                current_schema = "main"
            else:
                # 其他方言的最小化處理
                version = conn.exec_driver_sql("SELECT 1").scalar()
                current_db = None
                current_user = None
                current_schema = None

            print(f"[3] Server Version: {version}")
            if current_db is not None:
                print(f"[4] Current DB    : {current_db}")
            if current_user is not None:
                print(f"[5] Current User  : {current_user}")
            if current_schema is not None:
                print(f"[6] Current Schema: {current_schema}")

            # 列出資料表
            insp = inspect(engine)
            tables = insp.get_table_names(schema=current_schema) if current_schema else insp.get_table_names()
            print(f"[7] Tables ({len(tables)}): {tables}")

            # 重要表筆數（有就查，沒有就跳過）
            def count_if_exists(table: str) -> Optional[int]:
                if table in tables:
                    try:
                        return conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar()
                    except Exception:
                        return None
                return None

            for t in ["movies", "users", "interactions", "comments"]:
                c = count_if_exists(t)
                if c is not None:
                    print(f"    - rows in {t:<13}: {c}")

            # 權限/可寫測試（僅在非唯讀資料庫時有意義；若怕修改可移除）
            # 這裡做一個「無副作用」的 read-only 測試即可：
            conn.execute(text("SELECT 1"))

        print("\n✅ DB check completed successfully.")
        return 0

    except Exception as e:
        print("\n❌ DB check failed.")
        print(f"Reason: {e}")
        print("\nTroubleshooting:")
        print("  - 確認 .env 的 DATABASE_URL 是否正確（用你的實際密碼替換 [YOUR-PASSWORD]）。")
        print("  - Supabase 專案是否啟用，資料庫是否允許外部連線（IP/Region 正確）。")
        print("  - 若你看到 'Tenant or user not found'，通常是連線字串中「使用者或密碼」錯了。")
        print("  - Windows 上請安裝 psycopg2-binary：  pip install psycopg2-binary")
        return 2


if __name__ == "__main__":
    sys.exit(main())
