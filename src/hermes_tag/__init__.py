import importlib
import logging

from .core import PlatformSeam, TagConfig as FeishuTagConfig, TagEngine, TagStore as FeishuTagStore
from .base import BasePlatformUnavailable, HermesCronAPI, assert_real_seams

logger = logging.getLogger(__name__)

__all__ = [
    "FeishuTagAdapter",
    "FeishuTagConfig",
    "FeishuTagStore",
    "HermesCronAPI",
    "MessageEvent",
    "PlatformConfig",
    "PlatformSeam",
    "TagEngine",
    "adapter_factory",
    "assert_real_seams",
    "register",
]

_FEISHU_EXPORTS = {
    "FeishuTagAdapter",
    "MessageEvent",
    "PlatformConfig",
    "adapter_factory",
}


def _tag_command_help(args: str = "") -> str:
    return (
        "Hermes Tag command. Use /tag help, /tag status, "
        "/tag admin count, or /tag standing ... in an enabled chat."
    )


def register(ctx):
    if hasattr(ctx, "register_command"):
        ctx.register_command(
            "tag",
            _tag_command_help,
            description="Hermes Tag commands",
            args_hint="help | status | admin count | standing ...",
        )
    for platform in ("feishu", "slack", "dingtalk"):
        try:
            module = importlib.import_module(f".platforms.{platform}", __name__)
        except BasePlatformUnavailable as exc:
            # One missing platform (e.g. DingTalk users who never installed the dingtalk plugin) must not
            # take /tag and the other wrappers down with it.
            logger.info("hermes-tag: not wrapping %s: %s", platform, exc)
            continue
        module.register(ctx)


def __getattr__(name: str):
    if name in _FEISHU_EXPORTS:
        from . import platforms as _platforms  # noqa: F401
        from .platforms import feishu as _feishu
        value = getattr(_feishu, name)
        globals()[name] = value
        return value
    raise AttributeError(name)
