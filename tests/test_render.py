"""渲染通道选择的测试：云端自动降级、环境变量强制的优先级。

这几条是 `viz/render.py` 里 `on_streamlit_cloud()` / `native_ready()` 的回归保护：
一旦有人改动降级逻辑，测试会立刻发现"云端又回到 0 高度白块"的风险。
"""

from __future__ import annotations

import viz.render as render


def _reset() -> None:
    """清掉两个 lru_cache，让环境变量/工作目录的改动立刻生效。"""
    render.on_streamlit_cloud.cache_clear()
    render.native_ready.cache_clear()


def test_cloud_detected_by_env(monkeypatch):
    monkeypatch.setenv("IS_STREAMLIT_CLOUD", "true")
    _reset()
    try:
        assert render.on_streamlit_cloud() is True
    finally:
        _reset()


def test_cloud_detected_by_mount_src(monkeypatch):
    monkeypatch.delenv("IS_STREAMLIT_CLOUD", raising=False)
    monkeypatch.setattr(render.os, "getcwd", lambda: "/mount/src/pagelens")
    _reset()
    try:
        assert render.on_streamlit_cloud() is True
    finally:
        _reset()


def test_local_is_not_cloud(monkeypatch):
    monkeypatch.delenv("IS_STREAMLIT_CLOUD", raising=False)
    monkeypatch.setattr(render.os, "getcwd", lambda: "C:\\Users\\Administrator\\project")
    _reset()
    try:
        assert render.on_streamlit_cloud() is False
    finally:
        _reset()


def test_cloud_forces_html_channel(monkeypatch):
    """云端没强制指定时不能走组件通道，否则图表会变成 0 高度白块。"""
    monkeypatch.setenv("IS_STREAMLIT_CLOUD", "true")
    monkeypatch.setattr(render, "RENDERER", "auto")
    _reset()
    try:
        assert render.native_ready() is False
    finally:
        _reset()


def test_force_native_beats_cloud(monkeypatch):
    """排障用：显式 PAGELENS_RENDERER=native 时仍允许试组件。"""
    monkeypatch.setenv("IS_STREAMLIT_CLOUD", "true")
    monkeypatch.setattr(render, "RENDERER", "native")
    _reset()
    try:
        assert render.native_ready() is True
    finally:
        _reset()
