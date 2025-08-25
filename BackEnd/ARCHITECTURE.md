# Recommendation System Architecture

## 🏗️ 架构设计理念

### 为什么需要两个推荐器文件？

#### 1. **技术复杂度分层**

```
┌─────────────────────────────────────┐
│           recommender_factory.py    │ ← 统一接口层
├─────────────────────────────────────┤
│         advanced_recommenders.py    │ ← 高级算法层 (深度学习)
├─────────────────────────────────────┤
│            recommenders.py          │ ← 基础算法层 (传统算法)
└─────────────────────────────────────┘
```

#### 2. **依赖管理**

**基础推荐器 (`recommenders.py`)**
- 轻量级依赖：`numpy`, `pandas`, `scikit-learn`, `sentence-transformers`
- 快速启动，适合生产环境
- 传统机器学习算法

**高级推荐器 (`advanced_recommenders.py`)**
- 重量级依赖：`torch`, `torchvision`, `torch.utils.data`
- 需要GPU支持，训练时间长
- 深度学习算法

#### 3. **渐进式开发策略**

```
Phase 1: 基础功能 (recommenders.py)
├── Content-based filtering
├── Collaborative filtering  
└── Hybrid recommendations

Phase 2: 高级功能 (advanced_recommenders.py)
├── Neural Collaborative Filtering
├── Context-aware recommendations
└── Ensemble methods
```

## 🔧 工厂模式设计

### 统一接口 (`recommender_factory.py`)

```python
class RecommenderFactory:
    def get_recommender(self, type: str) -> object:
        # 根据类型返回对应的推荐器实例
    
    def get_recommendations(self, type: str, **kwargs) -> list:
        # 统一的推荐接口
    
    def initialize_recommender(self, type: str, db: Session):
        # 初始化推荐器
```

### 支持的推荐器类型

| 类型 | 算法 | 复杂度 | 依赖 | 适用场景 |
|------|------|--------|------|----------|
| `content` | 内容推荐 | 中等 | sentence-transformers | 新用户冷启动 |
| `cf` | 协同过滤 | 中等 | scikit-learn | 有历史数据的用户 |
| `hybrid` | 混合推荐 | 高 | 多种 | 平衡准确性和多样性 |
| `neural` | 神经网络 | 很高 | PyTorch | 深度学习研究 |
| `contextual` | 上下文感知 | 高 | pandas | 个性化推荐 |

## 🔌 API 端点总览

- 认证与用户
  - POST /auth/register — 用户注册
  - POST /auth/token — 获取访问令牌（OAuth2 Password）
  - GET /auth/users/me — 获取当前用户信息

- 电影
  - GET /movies/ — 电影列表（支持 skip/limit）
  - GET /movies/popular — 热门电影 Top 10
  - GET /movies/{movie_id} — 电影详情
  - GET /movies/{movie_id}/liked — 是否点赞（需登录）
  - GET /movies/{movie_id}/favorited — 是否收藏（需登录）
  - POST /movies/{movie_id}/unlike — 取消点赞（需登录）
  - POST /movies/{movie_id}/unfavorite — 取消收藏（需登录）
  - GET /movies/search/?query=...&k=10 — 电影搜索

- 交互
  - POST /interactions — 新增交互（需登录）
  - GET /interactions/{user_id} — 获取用户交互列表

- 评论
  - POST /comments — 发表评论（需登录）
  - GET /comments/{movie_id} — 获取电影评论

- 推荐
  - GET /recommend/content-based — 基于内容的个性化推荐（需登录）
  - GET /recommend/collaborative — 协同过滤推荐（需登录）
  - GET /recommend/hybrid — 混合推荐（需登录）
  - GET /recommend/by-movie/{movie_id}?type=content|cf|hybrid&k=10 — 基于电影的相似推荐
  - GET /recommend/recommenders/info — 推荐器类型与描述

- 系统
  - GET /healthz — 健康检查
  - GET /evaluate — 评估当前推荐器
  - GET /evaluate/compare — 对比不同算法
  - GET /performance/stats — 性能统计

## 📊 性能对比

### 算法性能特征

```
算法类型          | 训练时间 | 推理时间 | 内存占用 | 准确性
─────────────────|─────────|─────────|─────────|────────
Content-based    | 快      | 快      | 低      | 中等
Collaborative    | 中等    | 快      | 中等    | 高
Hybrid          | 中等    | 中等    | 中等    | 很高
Neural CF       | 很慢    | 中等    | 高      | 最高
Contextual      | 快      | 快      | 低      | 中等
```

### 资源需求

```
推荐器类型       | CPU使用 | GPU使用 | 内存使用 | 存储需求
────────────────|────────|────────|─────────|────────
基础推荐器       | 低     | 无     | 低      | 小
高级推荐器       | 高     | 需要   | 高      | 大
```

## 🎯 使用建议

### 开发阶段
1. **原型开发**: 使用 `recommenders.py` 快速验证想法
2. **功能扩展**: 在 `advanced_recommenders.py` 中实现高级算法
3. **性能优化**: 通过工厂模式统一管理

### 部署阶段
1. **生产环境**: 优先使用基础推荐器，确保稳定性
2. **实验环境**: 可以启用高级推荐器进行A/B测试
3. **按需加载**: 根据用户需求动态选择推荐器

### 学术价值
1. **技术深度**: 展示了从传统ML到深度学习的完整技术栈
2. **工程实践**: 体现了良好的软件架构设计
3. **可扩展性**: 易于添加新的推荐算法

## 🔄 架构优势

### 1. **模块化设计**
- 每个推荐器独立开发和测试
- 易于维护和扩展
- 支持插件式架构

### 2. **性能优化**
- 按需加载推荐器
- 缓存机制减少重复计算
- 支持并行处理

### 3. **用户体验**
- 统一的API接口
- 透明的算法选择
- 实时的性能监控

### 4. **学术价值**
- 展示了多种推荐算法的实现
- 提供了算法对比分析
- 体现了工程化思维

## 🚀 未来扩展

### 可能的改进方向
1. **图神经网络**: 添加GNN-based推荐器
2. **强化学习**: 实现RL-based推荐策略
3. **联邦学习**: 支持隐私保护的分布式推荐
4. **多模态**: 集成文本、图像、音频特征

### 架构演进
```
当前架构 → 微服务架构 → 云原生架构
├── 单体应用
├── 服务拆分
└── 容器化部署
```

## 📝 总结

这种双推荐器设计体现了**渐进式开发**和**技术分层**的思想：

1. **基础层** (`recommenders.py`): 确保核心功能稳定可靠
2. **高级层** (`advanced_recommenders.py`): 展示技术深度和创新
3. **统一层** (`recommender_factory.py`): 提供一致的用户体验

这种设计既满足了**工程实用性**，又体现了**学术创新性**，是FYP项目的理想架构选择。
