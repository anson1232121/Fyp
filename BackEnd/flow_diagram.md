# 电影推荐系统完整流程

## 🎯 系统整体架构

```
用户 → 前端界面 → 后端API → 推荐算法 → 数据库 → 返回结果
```

## 📋 详细流程步骤

### 1. 用户注册/登录 🔐
```
用户打开网站 → 注册账号 → 登录系统 → 获得JWT令牌
```

**代码流程：**
```python
# 用户注册
POST /auth/register
{
    "email": "user@example.com",
    "nickname": "MovieLover",
    "password": "123456"
}

# 用户登录
POST /auth/token
{
    "username": "user@example.com",
    "password": "123456"
}

# 返回JWT令牌
{
    "access_token": "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...",
    "token_type": "bearer"
}
```

### 2. 用户浏览电影 🎬
```
用户进入首页 → 看到推荐电影 → 点击电影详情 → 查看推荐
```

**前端界面：**
- 首页显示多种推荐列表
- 搜索功能
- 电影详情页面
- 用户评分和评论

### 3. 推荐算法工作流程 🤖

#### 3.1 基础推荐器 (`recommenders.py`)
```
电影数据 → 文本嵌入 → FAISS向量搜索 → 相似电影推荐
```

**内容推荐流程：**
1. **数据准备**: 读取电影标题、类型、描述
2. **文本嵌入**: 使用SentenceTransformers转换为向量
3. **相似度计算**: 使用FAISS快速搜索相似电影
4. **返回结果**: 返回最相似的电影列表

**协同过滤流程：**
1. **构建矩阵**: 用户-电影评分矩阵
2. **计算相似度**: 电影间的余弦相似度
3. **推荐生成**: 基于相似电影的评分预测

#### 3.2 高级推荐器 (`advanced_recommenders.py`)
```
用户行为 → 神经网络 → 深度学习预测 → 个性化推荐
```

**神经网络推荐流程：**
1. **数据编码**: 用户ID和电影ID编码
2. **模型训练**: PyTorch神经网络训练
3. **预测评分**: 预测用户对电影的评分
4. **排序推荐**: 按预测评分排序推荐

### 4. 工厂模式统一管理 🏭

#### 4.1 推荐器工厂 (`recommender_factory.py`)
```python
# 用户请求推荐（模块化端点）
GET /recommend/content-based
GET /recommend/collaborative
GET /recommend/hybrid
GET /recommend/by-movie/{movie_id}?type=content|cf|hybrid

# 工厂处理流程
1. 检查推荐器类型 (hybrid)
2. 创建或获取推荐器实例
3. 初始化模型和数据
4. 调用推荐算法
5. 返回推荐结果
```

**支持的推荐类型：**
- `content`: 内容推荐
- `cf`: 协同过滤
- `hybrid`: 混合推荐
- `neural`: 神经网络
- `contextual`: 上下文感知

### 5. API端点处理流程 🔄

#### 5.1 搜索电影
```
用户输入搜索词 → 语义搜索 → 返回相关电影
```

**代码流程：**
```python
@router.get("/movies/search/")
def search_movies(query: str, k: int = 10, db: Session = Depends(get_db)):
    # 1. 加载数据并构建模型（如需）
    from ..recommenders import recommender
    recommender.load_data_and_build_models(db)

    # 2. 语义搜索返回命中 movie_id 列表
    movie_ids = recommender.search_movies(query, k)
    if not movie_ids:
        return []

    # 3. 按命中顺序返回电影并标注来源
    from sqlalchemy import case
    ordering = case({mid: idx for idx, mid in enumerate(movie_ids)}, value=models.Movie.movie_id)
    movies = (
        db.query(models.Movie)
        .filter(models.Movie.movie_id.in_(movie_ids))
        .order_by(ordering)
        .all()
    )
    for m in movies:
        m.recommender_type = "search"
    return movies
```

#### 5.2 获取推荐
```
用户请求推荐 → 选择算法 → 生成推荐 → 返回结果
```

**代码流程：**
```python
@router.get("/recommend/content-based")
def get_content_recommendations(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    """Return content-based recommendations for the current user."""
    from ..recommenders import recommender
    recommender.load_data_and_build_models(db)
    # 取最近互动的电影作为种子，否则回退到热门
    recent = db.query(models.Interaction).filter(models.Interaction.user_id == current_user.id).order_by(models.Interaction.timestamp.desc()).limit(5).all()
    if not recent:
        return db.query(models.Movie).order_by(models.Movie.average_rating.desc()).limit(10).all()
    latest_movie_id = recent[0].movie_id
    ids = recommender.get_recommendations(latest_movie_id, db, k=10, type='content')
    movies = db.query(models.Movie).filter(models.Movie.movie_id.in_(ids)).all()
    for m in movies:
        m.recommender_type = "content-based"
    return movies

@router.get("/recommend/collaborative")
def get_collaborative_recommendations(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    """Return collaborative filtering recommendations for the current user."""
    from ..recommenders import recommender
    recommender.load_data_and_build_models(db)
    recent = db.query(models.Interaction).filter(models.Interaction.user_id == current_user.id).order_by(models.Interaction.timestamp.desc()).limit(5).all()
    if not recent:
        return db.query(models.Movie).order_by(models.Movie.average_rating.desc()).limit(10).all()
    latest_movie_id = recent[0].movie_id
    ids = recommender.get_recommendations(latest_movie_id, db, k=10, type='cf')
    movies = db.query(models.Movie).filter(models.Movie.movie_id.in_(ids)).all()
    for m in movies:
        m.recommender_type = "collaborative"
    return movies

@router.get("/recommend/hybrid")
def get_hybrid_recommendations(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    """Return hybrid recommendations for the current user."""
    from ..recommenders import recommender
    recommender.load_data_and_build_models(db)
    recent = db.query(models.Interaction).filter(models.Interaction.user_id == current_user.id).order_by(models.Interaction.timestamp.desc()).limit(5).all()
    if not recent:
        return db.query(models.Movie).order_by(models.Movie.average_rating.desc()).limit(10).all()
    latest_movie_id = recent[0].movie_id
    ids = recommender.get_recommendations(latest_movie_id, db, k=10, type='hybrid')
    movies = db.query(models.Movie).filter(models.Movie.movie_id.in_(ids)).all()
    for m in movies:
        m.recommender_type = "hybrid"
    return movies

@router.get("/recommend/by-movie/{movie_id}")
def get_movie_recommendations(movie_id: int, type: str = 'hybrid', k: int = 10, db: Session = Depends(get_db)):
    """Return recommendations for a specified movie id using selected algorithm ('content'|'cf'|'hybrid')."""
    from ..recommender_factory import recommender_factory
    recommender_factory.initialize_recommender(type, db)
    ids = recommender_factory.get_recommendations(type, movie_id=movie_id, db=db, k=k)
    movies = db.query(models.Movie).filter(models.Movie.movie_id.in_(ids)).all()
    for m in movies:
        m.recommender_type = type
    return movies
```

### 6. 数据库交互 💾

#### 6.1 数据模型
```python
# 用户表
class User(Base):
    id = Column(Integer, primary_key=True)
    email = Column(String, unique=True)
    nickname = Column(String)
    hashed_password = Column(String)

# 电影表
class Movie(Base):
    movie_id = Column(Integer, primary_key=True)
    title = Column(String)
    genres = Column(String)
    average_rating = Column(Float)
    view_count = Column(Integer)

# 交互表
class Interaction(Base):
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    movie_id = Column(Integer, ForeignKey("movies.movie_id"))
    action_type = Column(String)  # 'rate', 'like', 'view'
    value = Column(Float)  # 评分
    timestamp = Column(DateTime)
```

#### 6.2 数据流程
```
MovieLens数据集 → 数据预处理 → 数据库存储 → 推荐算法使用
```

### 7. 前端展示 🎨

#### 7.1 组件结构
```
App.tsx
├── Home.tsx (首页)
├── MovieDetail.tsx (电影详情)
├── Analytics.tsx (数据分析)
├── Login.tsx (登录)
└── Register.tsx (注册)
```

#### 7.2 数据流
```
API调用 → 状态管理 → 组件渲染 → 用户交互
```

### 8. 评估和分析 📊

#### 8.1 性能评估
```python
# 评估指标
- Precision@K: 推荐准确性
- Recall@K: 推荐覆盖率
- NDCG@K: 推荐质量
- Diversity: 推荐多样性
- Novelty: 推荐新颖性
```

#### 8.2 可视化分析
```
评估结果 → 图表展示 → 性能对比 → 算法优化
```

## 🔄 完整用户旅程

### 新用户流程：
1. **注册登录** → 获得账户
2. **浏览首页** → 看到热门电影
3. **搜索电影** → 找到感兴趣的内容
4. **查看详情** → 了解电影信息
5. **获得推荐** → 基于内容推荐相似电影
6. **评分评论** → 提供用户反馈
7. **个性化推荐** → 基于用户行为推荐

### 老用户流程：
1. **登录系统** → 加载用户数据
2. **查看推荐** → 基于历史行为推荐
3. **探索新内容** → 混合推荐算法
4. **深度推荐** → 神经网络个性化推荐
5. **分析性能** → 查看推荐效果

## 🎯 关键技术点

### 1. **推荐算法层次**
```
基础算法 (recommenders.py)
├── 内容推荐: 基于电影特征
├── 协同过滤: 基于用户行为
└── 混合推荐: 结合多种算法

高级算法 (advanced_recommenders.py)
├── 神经网络: 深度学习推荐
├── 上下文感知: 考虑用户偏好
└── 集成推荐: 多算法组合
```

### 2. **系统架构优势**
- **模块化设计**: 每个组件独立开发
- **可扩展性**: 易于添加新算法
- **性能优化**: 按需加载，缓存机制
- **用户体验**: 统一接口，透明选择

### 3. **学术价值体现**
- **技术深度**: 从传统ML到深度学习
- **工程实践**: 良好的软件架构
- **创新性**: 多种算法对比分析
- **实用性**: 完整的推荐系统

## 📝 总结

这个推荐系统展现了：

1. **完整的技术栈**: 前端React + 后端FastAPI + 数据库SQLite
2. **多种推荐算法**: 从基础到高级的完整实现
3. **良好的架构设计**: 工厂模式统一管理
4. **用户体验优化**: 直观的界面和流畅的交互
5. **学术研究价值**: 算法对比和性能分析

这样的设计既满足了**工程实用性**，又体现了**学术创新性**，是FYP项目的理想选择！
