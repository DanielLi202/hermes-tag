import asyncio
from dataclasses import dataclass, field
import os
import tempfile
import unittest
from types import SimpleNamespace
from typing import Any

os.environ["HERMES_PLUGIN_SLACK_USE_STUBS"] = "1"

from hermes_tag.platforms.slack import MessageEvent, PlatformConfig, SlackAdapter, SlackTagAdapter, adapter_factory


@dataclass
class SlackEvent:
    text: str
    source: Any = None
    raw_message: Any = None
    message_id: str | None = None
    media_urls: list[str] = field(default_factory=list)
    media_types: list[str] = field(default_factory=list)
    reply_to_message_id: str | None = None
    reply_to_text: str | None = None
    channel_context: str | None = None
    message_type: str = "text"


class SlackSeamTest(unittest.TestCase):
    def test_slack_tag_intercepts_enabled_chats_mentions_and_passthrough(self):
        tmp = tempfile.NamedTemporaryFile(delete=False)
        tmp.close()
        os.unlink(tmp.name)
        cfg = PlatformConfig({
            "slack_tag": {
                "enabled": True,
                "enabled_chats": ["C1"],
                "db_path": tmp.name,
                "media_cache_dir": tmp.name + ".media",
                "encryption_posture": "plain",
            }
        })
        adapter = adapter_factory(cfg)
        self.assertIsInstance(adapter, SlackTagAdapter)
        self.assertFalse(adapter.tag.has_group_msg_scope)
        self.assertTrue(adapter.tag.uses_tier0_context)
        adapter._bot_user_id = "BOT"

        ambient = SlackEvent("ambient", source=SimpleNamespace(chat_id="C1", user_id="U1"), message_id="m1")
        self.assertIsNone(asyncio.run(adapter.handle_message(ambient)))
        self.assertEqual(adapter.store.count_tier0("C1"), 1)
        self.assertEqual(adapter.dispatched, [])

        mentioned = SlackEvent("<@BOT> ping", source=SimpleNamespace(chat_id="C1", user_id="U1"), message_id="m2")
        self.assertIsNone(asyncio.run(adapter.handle_message(mentioned)))
        self.assertEqual(adapter.store.count_tier0("C1"), 2)
        self.assertEqual(len(adapter.dispatched), 1)
        self.assertTrue(adapter.dispatched[0].channel_context.startswith("current: <@BOT> ping"))
        self.assertIn("U1: ambient", adapter.dispatched[0].channel_context)
        self.assertTrue(adapter.is_mentioned(mentioned))
        self.assertFalse(adapter.is_mentioned(SlackEvent("ping", source=SimpleNamespace(chat_id="C1"))))
        self.assertTrue(adapter.is_mentioned(SlackEvent("dm", source=SimpleNamespace(chat_id="D1", chat_type="dm"))))

        other = SlackEvent("outside", source=SimpleNamespace(chat_id="C2"), message_id="m3")
        self.assertIsNone(asyncio.run(adapter.handle_message(other)))
        self.assertEqual(adapter.store.count_tier0("C2"), 0)
        self.assertEqual(len(adapter.dispatched), 2)

        stripped = SlackEvent("ping", source=SimpleNamespace(chat_id="C1", user_id="U1"), raw_message={"text": "<@BOT> ping"}, message_id="m4")
        self.assertIsNone(asyncio.run(adapter.handle_message(stripped)))
        self.assertEqual(adapter.dispatched[-1].text, "ping")

        hermes_slash = SlackEvent("native slash", source=SimpleNamespace(chat_id="C1", user_id="U1"), raw_message={"command": "/hermes"}, message_id="m5")
        self.assertIsNone(asyncio.run(adapter.handle_message(hermes_slash)))
        self.assertIs(adapter.dispatched[-1], hermes_slash)

        tag_slash = SlackEvent("/tag", source=SimpleNamespace(chat_id="C1", user_id="U1"), raw_message={"command": "/tag"}, message_id="m6", message_type="command")
        self.assertIsNotNone(asyncio.run(adapter.handle_message(tag_slash)))
        self.assertIn("tag commands:", adapter.sent[-1][1])

        self.assertTrue(issubclass(MessageEvent, object))

    def test_adapter_factory_disabled_or_malformed(self):
        for extra in ({}, {"slack_tag": {"enabled": False}}):
            self.assertIs(type(adapter_factory(PlatformConfig(extra))), SlackAdapter)
        with self.assertRaisesRegex(ValueError, "enabled_chats requires at least one"):
            adapter_factory(PlatformConfig({"slack_tag": {"enabled": True, "enabled_chats": [], "db_path": "unused.sqlite3"}}))

    def test_slack_tier0_context_does_not_require_feishu_scope(self):
        tmp = tempfile.NamedTemporaryFile(delete=False)
        tmp.close()
        os.unlink(tmp.name)
        cfg = PlatformConfig({"slack_tag": {"enabled": True, "enabled_chats": ["C1"], "db_path": tmp.name, "media_cache_dir": tmp.name + ".media", "encryption_posture": "plain"}})
        adapter = adapter_factory(cfg)
        adapter._bot_user_id = "BOT"

        asyncio.run(adapter.handle_message(SlackEvent("the deadline is Friday", source=SimpleNamespace(chat_id="C1", user_id="U1"), message_id="m1")))
        asyncio.run(adapter.handle_message(SlackEvent("<@BOT> when is the deadline?", source=SimpleNamespace(chat_id="C1", user_id="U2"), message_id="m2")))

        self.assertFalse(adapter.tag.has_group_msg_scope)
        self.assertTrue(adapter.preflight_status()["capabilities"]["l2_context"])
        self.assertIn("U1: the deadline is Friday", adapter.dispatched[-1].channel_context)



    def test_slack_reply_media_stub_is_observable_and_tier0_media_still_contextual(self):
        tmp = tempfile.NamedTemporaryFile(delete=False)
        tmp.close()
        os.unlink(tmp.name)
        media = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        media.write(b"png")
        media.close()
        cfg = PlatformConfig({"slack_tag": {"enabled": True, "enabled_chats": ["C1"], "db_path": tmp.name, "media_cache_dir": tmp.name + ".media", "encryption_posture": "plain"}})
        adapter = adapter_factory(cfg)
        adapter._bot_user_id = "BOT"

        parent = SlackEvent("", source=SimpleNamespace(chat_id="C1", user_id="U1"), message_id="p1", media_urls=[media.name], media_types=["image/png"])
        asyncio.run(adapter.handle_message(parent))
        ask = SlackEvent("<@BOT> 上面这张图是什么", source=SimpleNamespace(chat_id="C1", user_id="U2"), message_id="m2")
        asyncio.run(adapter.handle_message(ask))
        self.assertTrue(adapter.dispatched[-1].media_urls)
        self.assertIn("related media from p1", adapter.dispatched[-1].channel_context)

        buffered_reply = SlackEvent("<@BOT> parent image?", source=SimpleNamespace(chat_id="C1", user_id="U2"), message_id="m3", reply_to_message_id="p1")
        asyncio.run(adapter.handle_message(buffered_reply))
        self.assertTrue(adapter.dispatched[-1].media_urls)
        self.assertEqual(adapter.preflight_status()["metrics"]["slack_reply_media_unavailable"],0)

        reply = SlackEvent("<@BOT> parent image?", source=SimpleNamespace(chat_id="C1", user_id="U2"), message_id="m4", reply_to_message_id="missing-parent")
        asyncio.run(adapter.handle_message(reply))
        self.assertEqual(adapter.preflight_status()["metrics"]["slack_reply_media_unavailable"],1)


class SlackBaseLoaderTest(unittest.TestCase):
    def test_loader_uses_bundled_platform_only(self):
        from hermes_tag.platforms import slack as slack_mod

        sentinel = SimpleNamespace(__name__="plugins.platforms.slack.adapter")
        tried: list[str] = []

        def fake_import(name):
            tried.append(name)
            if name == "plugins.platforms.slack.adapter":
                return sentinel
            raise ModuleNotFoundError(name)

        orig = slack_mod.importlib.import_module
        slack_mod.importlib.import_module = fake_import
        try:
            self.assertIs(slack_mod._load_base_slack_module(), sentinel)
        finally:
            slack_mod.importlib.import_module = orig
        self.assertEqual(tried, ["plugins.platforms.slack.adapter"])

    def test_loader_raises_when_bundled_missing(self):
        from hermes_tag.platforms import slack as slack_mod

        orig = slack_mod.importlib.import_module
        slack_mod.importlib.import_module = lambda name: (_ for _ in ()).throw(ModuleNotFoundError(name))
        try:
            with self.assertRaises(ImportError) as ctx:
                slack_mod._load_base_slack_module()
        finally:
            slack_mod.importlib.import_module = orig
        msg = str(ctx.exception)
        self.assertIn("plugins.platforms.slack.adapter", msg)
        self.assertNotIn("gateway.platforms.slack", msg)


if __name__ == "__main__":
    unittest.main()
