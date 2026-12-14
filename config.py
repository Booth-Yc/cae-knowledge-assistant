"""
配置层 —— 检索参数集中管理，配置与逻辑分离。

工程实践要点：
- 阈值、路径、开关集中定义，消除散落的魔法数字
- 支持环境变量覆盖，部署到不同场景无需改代码
- 启动时校验，非法配置尽早暴露
"""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class RetrievalConfig:
    kb_path: str = ""
    top_k: int = 3
    min_score: float = 0.01   # 低于此相关度的结果过滤掉
    tag_boost: int = 2        # 标签词在文档向量中的重复加权次数
    use_synonyms: bool = True

    def __post_init__(self):
        if not 1 <= self.top_k <= 20:
            raise ValueError(f"top_k 需在 1~20 之间，当前为 {self.top_k}")
        if self.min_score < 0:
            raise ValueError(f"min_score 不能为负，当前为 {self.min_score}")
        if self.tag_boost < 1:
            raise ValueError(f"tag_boost 至少为 1，当前为 {self.tag_boost}")

    @classmethod
    def from_env(cls, kb_path=""):
        def env_int(name, default):
            raw = os.getenv("CAE_" + name)
            return int(raw) if raw is not None else default
        def env_float(name, default):
            raw = os.getenv("CAE_" + name)
            return float(raw) if raw is not None else default
        return cls(
            kb_path=kb_path,
            top_k=env_int("TOP_K", 3),
            min_score=env_float("MIN_SCORE", 0.01),
        )
