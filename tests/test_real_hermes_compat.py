import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest


# Run each scenario in a fresh interpreter so loader and registry state cannot leak.
_BOOTSTRAP = r"""
import importlib.util
import os
from pathlib import Path
import shutil
import sys


def skip(reason, *, required=False):
    print(reason, file=sys.stderr)
    sys.exit(1 if required and os.environ.get('HERMES_TAG_REQUIRE_REAL_HERMES') == '1' else 77)


if importlib.util.find_spec('hermes_cli') is None:
    skip(f'Hermes is not importable by {sys.executable}', required=True)


def core_ships(name):
    spec = importlib.util.find_spec(f'plugins.platforms.{name}')
    return spec is not None and spec.origin is not None


bundled = {name for name in ('feishu', 'dingtalk') if core_ships(name)}
if split_only and any(name in bundled for name in split_only):
    skip('Hermes core still ships ' + ', '.join(name for name in split_only if name in bundled))
paths = os.environ.get('HERMES_TAG_PLATFORM_PLUGINS', '').split(os.pathsep)
platform_plugins = {Path(path).name: Path(path) for path in paths if path}
needed = [name for name in platforms if name not in bundled]
missing = [name for name in needed if name not in platform_plugins or not platform_plugins[name].is_dir()]
if missing:
    skip('HERMES_TAG_PLATFORM_PLUGINS must supply: ' + ', '.join(missing), required=True)

tree = Path(os.environ['HERMES_TAG_PLUGIN_TREE'])
home = Path(os.environ['HERMES_HOME'])
ignore_cache = shutil.ignore_patterns('__pycache__')


def configure(home, platform_names):
    enabled = ['hermes-tag', *platform_names]
    (home / 'config.yaml').write_text(
        'plugins:\n  enabled: [' + ', '.join(enabled) + ']\n' + feishu_yaml
    )


def prepare(home, platform_names):
    target = home / 'plugins' / 'hermes-tag'
    target.mkdir(parents=True)
    for name in ('__init__.py', 'plugin.yaml', 'pyproject.toml'):
        shutil.copy2(tree / name, target / name)
    shutil.copytree(tree / 'src', target / 'src', ignore=ignore_cache)
    for name in platform_names:
        shutil.copytree(platform_plugins[name], home / 'plugins' / name, ignore=ignore_cache)
    (home / '.env').write_text(
        'FEISHU_APP_ID=cli_test_app\nFEISHU_APP_SECRET=test_secret_not_real\n'
        'FEISHU_HOME_CHANNEL=oc_probe_home\n'
    )
    configure(home, platform_names)


prepare(home, needed)
from hermes_cli.env_loader import load_hermes_dotenv
load_hermes_dotenv(hermes_home=str(home))
from hermes_cli.plugins import get_plugin_commands, get_plugin_manager
from gateway.platform_registry import platform_registry


def assert_tag_loaded():
    plugin = next(p for p in get_plugin_manager().list_plugins() if p['name'] == 'hermes-tag')
    assert plugin['enabled'] and not plugin['error'], plugin
    assert get_plugin_commands()['tag']['plugin'] == 'hermes-tag'
    assert platform_registry.get('slack').plugin_name == 'hermes-tag'


def wrapper(name):
    entry = platform_registry.get(name)
    assert entry is not None and entry.plugin_name == 'hermes-tag', entry
    return sys.modules[entry.adapter_factory.__module__]


manager = get_plugin_manager()
manager.discover_and_load()
assert_tag_loaded()
"""

_FEISHU_YAML = textwrap.dedent("""\
    platforms:
      feishu:
        enabled: true
        require_mention: false
        extra:
          feishu_tag:
            enabled: true
            enabled_chats: [oc_probe_home]
            bot_open_id: ou_probe_bot
            granted_scopes: [im:message.group_msg]
            encryption_posture: plaintext-db-on-local-disk
    """)


class RealHermesCompatTest(unittest.TestCase):
    def run_scenario(self, body, *, platforms=(), split_only=()):
        env = {key: value for key, value in os.environ.items()
               if not (key.startswith('HERMES_PLUGIN_') and key.endswith('_USE_STUBS'))
               and not key.startswith(('FEISHU_', 'SLACK_', 'DINGTALK_'))}
        env.pop('PYTHONPATH', None)
        repo = Path(__file__).resolve().parents[1]
        env['HERMES_TAG_PLUGIN_TREE'] = str(Path(env.get('HERMES_TAG_PLUGIN_TREE', repo)).resolve())
        if 'HERMES_TAG_PLATFORM_PLUGINS' in env:
            env['HERMES_TAG_PLATFORM_PLUGINS'] = os.pathsep.join(
                str(Path(path).resolve()) for path in env['HERMES_TAG_PLATFORM_PLUGINS'].split(os.pathsep) if path
            )
        env['PYTHONDONTWRITEBYTECODE'] = '1'
        with tempfile.TemporaryDirectory() as work:
            env.update(HOME=work, HERMES_HOME=str(Path(work) / 'first'))
            settings = f'platforms = {platforms!r}\nsplit_only = {split_only!r}\nfeishu_yaml = {_FEISHU_YAML!r}\n'
            script = settings + _BOOTSTRAP + textwrap.dedent(body)
            result = subprocess.run([sys.executable, '-c', script], cwd=work, env=env, text=True, capture_output=True)
        if result.returncode == 77:
            self.skipTest(result.stderr.strip())
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def test_runtime_contract(self):
        output = self.run_scenario("""
            import asyncio
            import json
            from types import SimpleNamespace
            from unittest.mock import AsyncMock, patch

            from gateway.config import load_gateway_config, Platform, PlatformConfig
            from gateway.platforms.base import MessageEvent, MessageType
            from gateway.session import SessionSource

            feishu, slack, dingtalk = (wrapper(name) for name in ('feishu', 'slack', 'dingtalk'))
            package = feishu.__package__.rsplit('.', 1)[0]
            base = sys.modules[package + '.base']
            copy_event = sys.modules[package + '.core'].copy_event
            _command_event = base._command_event

            for mod, name in ((feishu, 'feishu'), (slack, 'slack'), (dingtalk, 'dingtalk')):
                base_module = getattr(mod, f'_base_{name}')
                upstream = (base.capture_platform_registration(base_module)
                            if name in bundled or name == 'slack' else mod._base_registration)
                entry = platform_registry.get(name)
                assert entry.env_overrides or entry.env_enablement_fn, name
                assert entry.ensure_deps_fn is upstream.get('ensure_deps_fn'), name
                assert entry.check_fn is upstream['check_fn'], name
                assert entry.check_fn.__name__ == f'{name}_deps_present', name
                assert entry.check_fn is not entry.ensure_deps_fn, name
                assert entry.adapter_factory is mod.adapter_factory, name
                assert entry.apply_yaml_config_fn is mod.apply_yaml_config, name
                assert mod._base_apply_yaml_config is upstream['apply_yaml_config_fn'], name
                assert mod._base_registration.keys() >= upstream.keys(), name

            cfg = load_gateway_config()
            pc = cfg.platforms[Platform('feishu')]
            assert pc.home_channel.chat_id == 'oc_probe_home', pc.home_channel
            entry = platform_registry.get('feishu')
            # Refuse an accidental dependency install: all SDKs must already be present.
            assert entry.check_fn(), 'Feishu dependencies missing'
            adapter = platform_registry.create_adapter('feishu', pc)
            assert type(adapter) is feishu.FeishuTagAdapter, type(adapter)
            assert issubclass(type(adapter), feishu._base_feishu.FeishuAdapter)
            assert adapter._app_id == 'cli_test_app', adapter._app_id
            expected_db = home / 'plugin-data/hermes-tag/feishu-tag.sqlite3'
            assert adapter.store.path == expected_db, adapter.store.path

            if 'dingtalk' not in bundled:
                assert platform_registry.get('dingtalk').check_fn(), 'DingTalk dependencies missing'
                ding = dingtalk.adapter_factory(PlatformConfig(extra={
                    'dingtalk_tag': {'enabled': True, 'enabled_chats': ['cid_probe']},
                }))
                assert type(ding) is dingtalk.DingTalkTagAdapter, type(ding)
                assert issubclass(type(ding), dingtalk._base_dingtalk.DingTalkAdapter)
                ding.store.conn.close()

            async def exercise():
                slack_adapter = slack.SlackTagAdapter(slack.PlatformConfig(),
                    slack.TagConfig(enabled_chats=('C',), db_path=str(Path(os.environ['HERMES_HOME']) / 'slack.db'), max_context_chars=1600))
                messages = [{'ts': str(i + 1), 'user': f'U{i}', 'text': f'message {i} ' + 'x' * 60}
                            for i in range(30)]
                for authorized in (True, False):
                    with patch.object(slack_adapter, '_resolve_user_name', AsyncMock(side_effect=lambda user, **kwargs: user)), patch.object(slack_adapter, '_is_sender_authorized', return_value=authorized):
                        native, _ = await slack.SlackAdapter._format_thread_context(slack_adapter, messages,
                            thread_ts='1', current_ts='31', team_id='T', channel_id='C')
                    context = slack_adapter._budget_context('question', [], ['deadline Friday'], [], native)
                    header, footer = native.rstrip().splitlines()[0], native.rstrip().splitlines()[-1]
                    assert header in context and footer in context, context
                    assert 'U29: message 29 ' + 'x' * 60 in context, context
                    assert 'earlier thread messages omitted]' in context, context
                    assert 'deadline Friday' in context, context
                    assert len(context) <= 1600, len(context)
                slack_adapter.store.conn.close()
                message = SimpleNamespace(content=json.dumps({'text': 'hello probe'}),
                    message_type='text', message_id='om_probe', mentions=None)
                result = await adapter._extract_message_content(message)
                assert len(result) == 6, result
                assert result[0] == 'hello probe', result
                assert result[4] == [] and result[5] == [], result
                # The real extractor must keep the flag in slot 5, mentions in slot 6.
                with patch.object(adapter, '_download_feishu_message_resources', AsyncMock(return_value=(['data.csv'], ['text/csv']))), patch.object(adapter, '_maybe_extract_text_document', AsyncMock(return_value='')):
                    document = await adapter._extract_message_content(message)
                assert document[4] == [False] and document[5] == [], document
                event = MessageEvent(text='question', message_type=MessageType.DOCUMENT,
                    source=SessionSource(platform=Platform('feishu'), chat_id='oc_probe_home', user_id='ou_user'),
                    message_id='om_event', reply_to_message_id='om_parent',
                    media_urls=['data.csv'], media_types=['text/csv'], media_text_inlined=[False],
                    channel_prompt='bound prompt', auto_skill='bound skill', metadata={'probe': True})
                event._gateway_accepted = True
                event._notification_reply_muted = True
                with patch.object(adapter, '_load_reply_media', AsyncMock(return_value=(['parent.png'], ['image/png'], [], []))):
                    enhanced, _ = await adapter._enhance_event(event)
                for copied in (copy_event(event), _command_event(event, '/tag status'), enhanced):
                    assert copied.channel_prompt == 'bound prompt'
                    assert copied.auto_skill == 'bound skill'
                    assert copied.metadata == {'probe': True} and copied.metadata is not event.metadata
                    assert copied._gateway_accepted and copied._notification_reply_muted
                    for attr in ('media_urls', 'media_types', 'media_text_inlined'):
                        assert getattr(copied, attr) is not getattr(event, attr), attr
                assert enhanced.media_text_inlined == [False, False], enhanced.media_text_inlined
                assert len(enhanced.media_text_inlined) == len(enhanced.media_urls)
                assert event.media_text_inlined == [False]
            asyncio.run(exercise())
            adapter.store.conn.close()
            print('real Hermes: extraction, registration, home_channel, adapter identity, storage, event preservation PASS')
            """, platforms=('feishu', 'dingtalk'))
        self.assertIn('event preservation PASS', output)

    def test_split_core_without_platform_plugins(self):
        self.run_scenario("""
            assert platform_registry.get('feishu') is None
            assert platform_registry.get('dingtalk') is None
            """, split_only=('feishu', 'dingtalk'))

    def test_enabled_invalid_feishu_fails_closed(self):
        self.run_scenario("""
            from dataclasses import replace
            from gateway.config import Platform, load_gateway_config
            from unittest import TestCase

            feishu = wrapper('feishu')
            assert platform_registry.get('feishu').check_fn(), 'Feishu dependencies missing'
            config = load_gateway_config().platforms[Platform('feishu')]
            bad = replace(config, extra={**config.extra, 'feishu_tag': {'enabled': True}})
            with TestCase().assertLogs('gateway.platform_registry', level='ERROR') as logged:
                assert platform_registry.create_adapter('feishu', bad) is None
            assert any(record.levelname == 'ERROR' and
                       'Failed to create adapter for platform' in record.getMessage()
                       and 'enabled_chats' in record.getMessage() for record in logged.records), logged.output
            disabled = replace(config, extra={**config.extra, 'feishu_tag': {'enabled': False}})
            native = platform_registry.create_adapter('feishu', disabled)
            assert type(native) is feishu._base_feishu.FeishuAdapter, type(native)
            """, platforms=('feishu',))

    def test_reload_after_platform_update(self):
        self.run_scenario("""
            old_base = wrapper('feishu').FeishuAdapter
            adapter_source = home / 'plugins/feishu/adapter.py'
            with adapter_source.open('a') as stream:
                stream.write('\\nFeishuAdapter.tag_reload_probe = True\\n')
            manager.discover_and_load(force=True)
            current = wrapper('feishu')
            assert current.FeishuAdapter is not old_base, 'Tag reused the old Feishu adapter class'
            assert current.FeishuAdapter.tag_reload_probe is True
            assert issubclass(current.FeishuTagAdapter, current.FeishuAdapter)
            """, platforms=('feishu',), split_only=('feishu',))

    def test_reload_after_platform_disable(self):
        self.run_scenario("""
            wrapper('feishu')
            configure(home, ())
            manager.discover_and_load(force=True)
            assert_tag_loaded()
            assert platform_registry.get('feishu') is None, 'Tag registered disabled Feishu'
            """, platforms=('feishu',), split_only=('feishu',))

    def test_platform_wrappers_are_profile_isolated(self):
        self.run_scenario("""
            from hermes_constants import set_hermes_home_override, reset_hermes_home_override

            first = platform_registry.get('feishu')
            assert Path(wrapper('feishu')._base_feishu.__file__).resolve() == (home / 'plugins/feishu/adapter.py').resolve()
            absent = home.parent / 'without-feishu'
            prepare(absent, ())
            token = set_hermes_home_override(absent)
            try:
                get_plugin_manager().discover_and_load()
                assert_tag_loaded()
                absent_entry = platform_registry.get('feishu')
            finally:
                reset_hermes_home_override(token)

            separate = home.parent / 'with-feishu'
            prepare(separate, ('feishu',))
            token = set_hermes_home_override(separate)
            try:
                get_plugin_manager().discover_and_load()
                other = wrapper('feishu')
                other_path = Path(other._base_feishu.__file__).resolve()
                assert issubclass(other.FeishuTagAdapter, other._base_feishu.FeishuAdapter)
            finally:
                reset_hermes_home_override(token)

            assert platform_registry.get('feishu') is first
            assert absent_entry is None, 'A profile without Feishu inherited a Feishu registration'
            assert other_path == (separate / 'plugins/feishu/adapter.py').resolve(), other_path
            """, platforms=('feishu',), split_only=('feishu',))


if __name__ == '__main__':
    unittest.main()
