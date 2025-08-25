# 數據庫設置指南

本指南提供完整的數據庫初始化和配置說明，確保系統能夠一運行就能使用，並保證數據一致性。

## 🚀 快速開始

> **重要提示**：如果您的數據庫已經有表和數據，請跳到 [現有數據庫遷移](#-現有數據庫遷移) 部分。

### 1. 環境準備

確保已安裝以下依賴：
```bash
pip install -r BackEnd/requirements.txt
```

### 2. 環境變量配置

複製並配置環境變量文件：
```bash
cp env.example .env
```

編輯 `.env` 文件，設置數據庫連接：
```env
# 數據庫配置
DATABASE_URL=postgresql://username:password@localhost:5432/movie_recommendation

# 或使用 Supabase
DATABASE_URL=postgresql://postgres:[YOUR-PASSWORD]@db.[YOUR-PROJECT-REF].supabase.co:5432/postgres

# 其他必要配置
SECRET_KEY=your-secret-key-here
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30

# 日誌配置
LOG_LEVEL=INFO
LOG_FILE=logs/app.log
```

### 3. 一鍵數據庫初始化

使用新的數據庫設置腳本：
```bash
cd BackEnd
python setup_database.py
```

或使用 Makefile：
```bash
cd BackEnd
make init-db
```

### 4. 數據填充

初始化電影數據：
```bash
cd BackEnd
python seed_movies.py
```

### 5. 啟動應用

```bash
cd BackEnd
uvicorn main:app --reload
```

## 📋 數據庫架構

### 核心表結構

1. **users** - 用戶信息
2. **movies** - 電影信息
3. **interactions** - 用戶互動（點讚、評分、觀看）
4. **comments** - 評論
5. **comment_likes** - 評論點讚

### 統計快表（性能優化）

6. **movie_stats** - 電影統計數據（點讚數、觀看數、評分等）
7. **comment_stats** - 評論統計數據（點讚數）

### 去重表

8. **views** - 觀看記錄去重（防止刷新增加觀看數）

### 冪等性支持

所有互動表都包含 `client_id` 列，支持前端樂觀更新和冪等操作。

## 🔄 現有數據庫遷移

如果您的數據庫已經有表和數據，使用增量遷移腳本來安全地添加新功能，**不會影響現有數據**。

### 📋 遷移內容

增量遷移會添加以下新功能：
- **client_id 列**：為 `comments`、`interactions`、`comment_likes` 表添加客戶端ID支援
- **統計快表**：創建 `movie_stats` 和 `comment_stats` 表提升性能
- **去重表**：創建 `views` 表防止重複計數
- **數據填充**：自動計算並填充統計數據

### 🚀 執行遷移

#### 1. 預覽遷移（推薦）

先查看遷移會做什麼，不會修改數據：
```bash
cd BackEnd
make migrate-dry-run
```

#### 2. 執行增量遷移

確認無誤後執行實際遷移：
```bash
cd BackEnd
make migrate-existing
```

或直接使用 Python 腳本：
```bash
cd BackEnd
python migrate_existing_db.py
```

#### 3. 驗證遷移結果

遷移完成後驗證：
```bash
cd BackEnd
make test-db
```

### ⚠️ 遷移注意事項

1. **備份數據**：雖然遷移是安全的，但建議先備份數據庫
2. **停止應用**：遷移期間建議停止應用服務
3. **檢查日誌**：遷移過程中注意查看日誌輸出
4. **測試功能**：遷移後測試新功能是否正常工作

### 🔍 遷移後檢查

遷移完成後，您的數據庫將包含：

#### 新增列
- `comments.client_id` - 評論的客戶端ID
- `interactions.client_id` - 互動的客戶端ID  
- `comment_likes.client_id` - 點讚的客戶端ID

#### 新增表
- `movie_stats` - 電影統計快表（點讚數、觀看數、評分等）
- `comment_stats` - 評論統計快表（點讚數）
- `views` - 觀看記錄去重表

#### 新增索引
- 所有 `client_id` 列的索引
- 統計表的排序索引
- 去重表的複合索引

### 🚨 遷移失敗處理

如果遷移失敗：

1. **查看錯誤日誌**：檢查具體錯誤信息
2. **檢查權限**：確保數據庫用戶有 ALTER TABLE 權限
3. **手動修復**：根據錯誤信息手動執行失敗的步驟
4. **重新運行**：修復問題後可以重新運行遷移腳本

遷移腳本設計為冪等的，可以安全地多次運行。

## 🔧 高級配置

### 清理重建數據庫

如果需要完全重建數據庫：
```bash
cd BackEnd
python setup_database.py --clean
```

### 手動執行遷移

如果自動化腳本失敗，可以手動執行 SQL 文件：

#### PostgreSQL/Supabase 順序：
1. `supabase/01_extensions_and_initial_tables.sql`
2. `supabase/02_converted_dump_part_001.sql` 到 `supabase/02_converted_dump_part_010.sql`
3. `supabase/migrations/create_initial_tables.sql`
4. `supabase/migrations/create_comment_likes_table.sql`
5. `supabase/migrations/add_client_id_columns.sql`
6. `supabase/migrations/create_stats_tables.sql`
7. `supabase/migrations/create_views_dedup_table.sql`
8. `supabase/migrations/optimize_database_indexes.sql`
9. `supabase/99_optimize_indexes.sql`

#### SQLite（開發環境）順序：
```bash
cd BackEnd
alembic upgrade head
```

### 驗證數據庫狀態

檢查表是否正確創建：
```bash
cd BackEnd
make check-tables
```

## 🛠️ 故障排除

### 常見問題

#### 1. 連接失敗
```
psycopg2.OperationalError: could not connect to server
```
**解決方案：**
- 檢查 `DATABASE_URL` 是否正確
- 確認數據庫服務器正在運行
- 檢查網絡連接和防火牆設置

#### 2. 權限錯誤
```
psycopg2.errors.InsufficientPrivilege: permission denied
```
**解決方案：**
- 確認數據庫用戶有創建表的權限
- 對於 Supabase，確保使用正確的服務角色密鑰

#### 3. 表已存在錯誤
```
psycopg2.errors.DuplicateTable: relation already exists
```
**解決方案：**
- 這通常是正常的，腳本使用 `IF NOT EXISTS`
- 如果需要重建，使用 `--clean` 選項

#### 4. 遷移文件缺失
```
No migration files found
```
**解決方案：**
- 確認 `supabase/` 目錄存在
- 檢查文件路徑是否正確
- 重新下載項目文件

### 數據一致性檢查

運行以下查詢檢查數據一致性：

```sql
-- 檢查統計表是否與實際數據一致
SELECT 
    m.movie_id,
    ms.like_count as stats_likes,
    COUNT(CASE WHEN i.action_type = 'like' THEN 1 END) as actual_likes
FROM movies m
LEFT JOIN movie_stats ms ON ms.movie_id = m.movie_id
LEFT JOIN interactions i ON i.movie_id = m.movie_id
GROUP BY m.movie_id, ms.like_count
HAVING ms.like_count != COUNT(CASE WHEN i.action_type = 'like' THEN 1 END)
LIMIT 10;
```

## 📊 性能優化

### 索引策略

數據庫包含以下關鍵索引：
- 用戶和電影的主鍵索引
- 互動表的複合索引（action_type, movie_id, user_id）
- 統計表的排序索引（like_count DESC, view_count DESC）
- client_id 的唯一約束索引

### 查詢優化

1. **電影詳情頁**：從 `movie_stats` 表讀取統計數據，避免實時聚合
2. **評論列表**：使用 `comment_stats` 表獲取點讚數
3. **觀看去重**：使用 `views` 表防止重複計數

## 🔄 備份和恢復

### 創建備份

```bash
cd BackEnd
make backup
```

### 恢復備份

```bash
# 對於 SQLite
cp backup_YYYYMMDD_HHMMSS.db test.db

# 對於 PostgreSQL
pg_restore -d movie_recommendation backup.sql
```

## 🚀 部署注意事項

### 生產環境

1. **數據庫連接池**：配置適當的連接池大小
2. **備份策略**：設置定期自動備份
3. **監控**：監控數據庫性能和錯誤日誌
4. **安全**：使用強密碼和 SSL 連接

### 環境變量

生產環境必須設置：
```env
DATABASE_URL=postgresql://...
SECRET_KEY=<strong-random-key>
LOG_LEVEL=WARNING
```

## 📞 支持

如果遇到問題：

1. 檢查日誌文件：`logs/app.log`
2. 查看數據庫連接狀態
3. 確認所有依賴已正確安裝
4. 參考 `DATABASE_MIGRATION.md` 了解詳細的遷移信息

---

**注意**：本系統設計為即開即用，所有必要的表結構、索引和初始數據都會在首次運行時自動創建。