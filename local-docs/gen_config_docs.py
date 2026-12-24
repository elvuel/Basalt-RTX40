#!/usr/bin/env python3
"""Regenerate local-docs/basalt_config.example.json and local-docs/basalt_config.zh.md from the config schema.

Run it after a repo update pulls in a new data/flags.toml (and with it a new
docs/configuration/basalt_config.schema.json), or on demand:

    python local-docs/gen_config_docs.py          # write both files
    python local-docs/gen_config_docs.py --check  # report drift, write nothing, exit 1 on drift

The example JSON's values live in VALUES below. The Chinese text lives in
basalt_config.zh.tsv beside this script, one `key<TAB>text` line per key; a key the
TSV does not cover is emitted as a 待翻译 marker rather than dropped, so a repo update
that adds a flag shows up as a visible gap instead of a silently missing row.

GROUPS is the document's section order. A key in the schema but in no group is listed
under 未分组 at the end of the engine section, so nothing is lost when a flag is added.
"""
from __future__ import annotations

import argparse
import json
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SCHEMA = ROOT / "docs" / "configuration" / "basalt_config.schema.json"
TSV = HERE / "basalt_config.zh.tsv"
OUT_JSON = HERE / "basalt_config.example.json"
OUT_MD = HERE / "basalt_config.zh.md"

MISSING = "⚠️ 待翻译"

# model and alias are accepted by the config reader but are not in the schema's modelSettings.
EXTRA_KEYS = {"model", "alias"}


GROUPS = [
    ('监听与页面', [
        'host', 'port', 'listen-fd', 'web-host', 'web-port', 'open',
        'allowed-host', 'cors-origin',
    ]),
    ('图片与媒体', [
        'image-url-host', 'image-dir', 'image-remote-only',
    ]),
    ('队列与多模型', [
        'max-queue', 'queue-timeout', 'max-loaded-models', 'model-cache-mib', 'min-free-vram-mib',
    ]),
    ('日志与调试', [
        'debug', 'request-lines', 'log-colors', 'session-headers', 'max-payload-mib',
    ]),
    ('启动行为', [
        'lazy', 'mock-engine', 'script', 'tokenizer', 'pool-spread',
    ]),
    ('采样默认值', [
        'more-samplers', 'gbnf-grammar', 'tfs', 'typical', 'top-a', 'xtc-threshold',
        'xtc-probability', 'dynatemp-min', 'dynatemp-max', 'dynatemp-exponent', 'smoothing-factor', 'smoothing-curve',
        'thinking-temperature',
    ]),
    ('会话与工具', [
        'force-call-on-reopen',
    ]),
    ('健康、计数与计价', [
        'health-loading', 'totals-file', 'totals-reset', 'cost-in', 'cost-out', 'cost-cache-write',
        'cost-cache-hit',
    ]),
    ('KV 与上下文', [
        'kv', 'kv-resident', 'kv-disk', 'kv-pool', 'max-context', 'max-new',
        'rope-scaling', 'rope-scale', 'rope-freq-base', 'rope-freq-scale', 'yarn-orig-ctx', 'yarn-ext-factor',
        'yarn-attn-factor', 'yarn-beta-fast', 'yarn-beta-slow', 'prefill', 'prefill-until',
    ]),
    ('提示词缓存与会话', [
        'prompt-cache', 'prompt-cache-root', 'prompt-cache-every', 'checkpoint-pool-mib', 'turn-token', 'tail-role-token',
        'conversation-cache-mib', 'conversation-cache-page-lock', 'conversation-cache-prefault-mib', 'conversation-cache-slots', 'conversation-cache-min-free-mib', 'conversation-cache-min-tokens',
        'conversation-idle-seconds', 'conversation-cache-eviction', 'conversation-cache-disk-min-tokens', 'conversation-cache-disk-mib', 'conversation-cache-disk-queue-mib', 'conversation-cache-park-mode',
        'conversation-cache-dir',
    ]),
    ('显存、专家层与内存', [
        'expert-cache', 'expert-profile', 'expert-profile-save', 'expert-profile-save-every', 'vram-reserve-mib', 'vram-elastic',
        'vram-segment-mib', 'ram-reserve-mib', 'resident-experts', 'resident-budget-gib', 'resident-cpu-experts', 'mmap-experts',
        'shared-expert-arena', 'peer-exclusive', 'no-pool', 'pool-workers', 'pool-affinity', 'adapt-every',
        'adapt-decay', 'adapt-swaps', 'peer-adapt-swaps', 'prefill-cpu-share', 'plan-reclaim-mib',
    ]),
    ('n-gram 表（PLE）', [
        'ple-io', 'ple-row-cache', 'ple-inflight', 'ple-delay-us',
    ]),
    ('起草（drafting）', [
        'spec', 'drafter', 'dmtp-weights', 'mtp-window', 'mtp-max-t', 'draft-vocab',
        'draft-experts', 'relaxed-drafting', 'suffix-draft', 'short-read', 'draft-log', 'spec-corrupt',
        'spec-oracle',
    ]),
    ('有损路由', [
        'route-tail-skip', 'route-prior', 'no-prompt-skip',
    ]),
    ('控制向量（仅 Flash-Next）', [
        'control-vector-scaled', 'control-vector', 'control-vector-layer-range', 'cvec-mode', 'cvec-dir',
    ]),
    ('多卡', [
        'gpu', 'gpu-mode', 'gpu-share', 'gpu-plan', 'no-prompt-split', 'peer-reserve-mib',
    ]),
    ('采样与推理', [
        'greedy', 'temperature', 'top-p', 'top-k', 'min-p', 'presence-penalty',
        'frequency-penalty', 'repetition-penalty', 'penalty-last-n', 'seed', 'stop-eos', 'eos-ids',
        'reasoning-effort', 'reasoning-budget-tokens', 'reasoning-wrap-up', 'thinking-loop-tokens', 'thinking-cycle-tokens', 'thinking-max-codeblocks',
        'script-filter',
    ]),
    ('视觉与视频', [
        'vision-external', 'image', 'image-at', 'image-pad-id', 'video-max-tokens',
    ]),
    ('服务与电源', [
        'serve', 'fit-max-tokens', 'grammar', 'idle-sleep', 'idle-unload', 'stall-seconds',
    ]),
    ('仅诊断', [
        'exp', 'dump-residual', 'dump-mixed', 'dump-final-r', 'dump-routing', 'no-capture',
        'stage-timing', 'graph-only', 'gpu-only-full', 'gpu-stages', 'stats', 'profile',
        'wait-stats', 'decode-timing', 'gap-warnings', 'trace-ring', 'trace-dir', 'trace-gap-ms',
        'reproducible', 'force-zero-doorbell', 'ppl-base', 'ppl-out', 'diag-batch-check', 'diag-drafter-gpu',
        'diag-dump', 'diag-fixed-experts', 'diag-gpu-check', 'diag-gpu-cut', 'diag-gpu-ref', 'diag-gpu-trace',
        'diag-gpu-same', 'diag-logits', 'diag-main-card-bits', 'diag-rows', 'diag-serial-prompt', 'diag-teacher',
        'diag-tensor-link', 'diag-tier-frozen', 'diag-sleep-refuse', 'diag-tier-ram', 'diag-tier-vram', 'diag-tree-verify',
        'tokens', 'tokens-file',
    ]),
    ('models 段（31 个键，外加 `model` 和 `alias`）', [
        'model', 'alias', 'max-running', 'kv-pool', 'kv', 'max-context',
        'gpu', 'gpu-mode', 'gpu-share', 'expert-cache', 'vram-reserve-mib', 'ram-reserve-mib',
        'resident-budget-gib', 'prompt-cache', 'conversation-cache-mib', 'conversation-cache-disk-mib', 'vision', 'vision-exe',
        'media-cache', 'vision-cache-mib', 'video-max-tokens', 'idle-sleep', 'idle-unload', 'temperature',
        'top-p', 'top-k', 'min-p', 'presence-penalty', 'frequency-penalty', 'repetition-penalty',
        'penalty-last-n', 'seed', 'min-free-vram-mib', 'reasoning-effort', 'reasoning-budget-tokens', 'reasoning-wrap-up',
        'thinking-loop-tokens', 'thinking-cycle-tokens', 'thinking-max-codeblocks', 'answer-room', 'fit-max-tokens', 'grammar',
    ]),
]


SERVER = {
    'mock-engine': False,
    'pool-spread': True,
    'image-url-host': ['images.internal.example', 'cdn.example'],
    'image-dir': '/srv/basalt/images',
    'image-remote-only': False,
    'host': '0.0.0.0',
    'script': ['hello', 'world'],
    'port': 8090,
    'listen-fd': 3,
    'web-host': '127.0.0.1',
    'web-port': 8091,
    'tokenizer': 'llama',
    'open': False,
    'more-samplers': 'on',
    'gbnf-grammar': 'on',
    'allowed-host': '*',
    'cors-origin': ['http://localhost:3000'],
    'session-headers': 'x-my-session',
    'max-payload-mib': 64,
    'debug': False,
    'request-lines': True,
    'log-colors': 'auto',
    'lazy': False,
    'model-cache-mib': 8192,
    'max-loaded-models': 2,
    'max-queue': 64,
    'queue-timeout': 120,
    'tfs': 1.0,
    'typical': 1.0,
    'top-a': 0.1,
    'xtc-threshold': 0.5,
    'xtc-probability': 0.3,
    'dynatemp-min': 0.5,
    'dynatemp-max': 1.5,
    'dynatemp-exponent': 1.0,
    'smoothing-factor': 0.2,
    'smoothing-curve': 2.0,
    'thinking-temperature': 1.0,
    'force-call-on-reopen': False,
    'totals-file': 'basalt_totals.json',
    'health-loading': 503,
    'totals-reset': False,
    'cost-in': 0.6,
    'cost-out': 1.8,
    'cost-cache-write': 0.75,
    'cost-cache-hit': 0.1,
}

ENGINE = {
    'expert-profile': 'auto',
    'tokens': '1 2 3',
    'tokens-file': 'prompt.tokens',
    'ple-io': 'ram',
    'ple-row-cache': 4096,
    'ple-inflight': 8,
    'ple-delay-us': 0,
    'kv': 'int8',
    'kv-resident': 32768,
    'kv-disk': '/srv/basalt/kv',
    'serve': True,
    'exp': 'concur9_logit_hash=1',
    'gpu-plan': False,
    'plan-reclaim-mib': 0,
    'mtp-window': 4,
    'stop-eos': True,
    'eos-ids': '2 613',
    'prompt-cache-root': 512,
    'stall-seconds': 120,
    'max-new': 4096,
    'max-context': 262144,
    'rope-scaling': 'linear',
    'rope-scale': 1.0,
    'rope-freq-base': 0,
    'rope-freq-scale': 0,
    'yarn-orig-ctx': 4096,
    'yarn-ext-factor': 1.0,
    'yarn-attn-factor': 1.0,
    'yarn-beta-fast': 32.0,
    'yarn-beta-slow': 1.0,
    'greedy': False,
    'dump-residual': 0,
    'dump-routing': 0,
    'no-capture': False,
    'vision-external': False,
    'no-prompt-skip': False,
    'prompt-cache': 4,
    'checkpoint-pool-mib': 1024,
    'conversation-cache-mib': 2048,
    'conversation-cache-page-lock': 'on',
    'conversation-cache-prefault-mib': 256,
    'conversation-cache-slots': 16,
    'conversation-cache-min-free-mib': 2560,
    'ram-reserve-mib': 2048,
    'conversation-cache-min-tokens': 1024,
    'conversation-idle-seconds': 300,
    'conversation-cache-disk-min-tokens': 8192,
    'conversation-cache-disk-mib': 16384,
    'conversation-cache-disk-queue-mib': 4096,
    'conversation-cache-eviction': 'lru',
    'conversation-cache-park-mode': 'auto',
    'conversation-cache-dir': '/srv/basalt/conversations',
    'vram-elastic': True,
    'vram-segment-mib': 512,
    'prompt-cache-every': 2048,
    'turn-token': 12,
    'tail-role-token': 13,
    'short-read': 64,
    'suffix-draft': 8,
    'spec': 4,
    'drafter': 'mtp',
    'dmtp-weights': 'nvfp4',
    'draft-vocab': 'none',
    'draft-experts': 32,
    'relaxed-drafting': 0.9,
    'route-tail-skip': 2,
    'route-prior': 0.5,
    'script-filter': 'auto',
    'mtp-max-t': 8,
    'control-vector-scaled': 0,
    'control-vector': 0,
    'control-vector-layer-range': [0, 32],
    'cvec-mode': 'project',
    'cvec-dir': 0,
    'prefill': 512,
    'no-pool': False,
    'dump-mixed': 0,
    'dump-final-r': 0,
    'stage-timing': False,
    'graph-only': False,
    'gpu-only-full': False,
    'stats': False,
    'profile': False,
    'wait-stats': False,
    'gap-warnings': 50,
    'trace-ring': 10,
    'trace-dir': 'basalt-traces',
    'trace-gap-ms': 500,
    'decode-timing': False,
    'draft-log': 0,
    'reproducible': False,
    'force-zero-doorbell': False,
    'ppl-base': 'wikitext',
    'ppl-out': 'ppl',
    'gpu-stages': False,
    'expert-profile-save': 'expert_profile.json',
    'expert-profile-save-every': 5,
    'expert-cache': 'auto',
    'vram-reserve-mib': 512,
    'peer-exclusive': True,
    'no-prompt-split': False,
    'peer-reserve-mib': [256, 256],
    'adapt-every': 8,
    'adapt-decay': 0.95,
    'prefill-cpu-share': 0.25,
    'adapt-swaps': 16,
    'peer-adapt-swaps': 8,
    'pool-workers': 8,
    'pool-affinity': 'auto',
    'mmap-experts': False,
    'shared-expert-arena': '/dev/shm/basalt_arena',
    'resident-cpu-experts': False,
    'resident-experts': True,
    'resident-budget-gib': 24,
    'diag-batch-check': False,
    'diag-drafter-gpu': 0,
    'diag-dump': 0,
    'diag-fixed-experts': False,
    'diag-gpu-check': False,
    'diag-gpu-cut': 16,
    'diag-gpu-ref': 'ref.bin',
    'diag-gpu-same': False,
    'diag-gpu-trace': 'trace.bin',
    'diag-logits': 0,
    'diag-main-card-bits': False,
    'diag-rows': 0,
    'diag-serial-prompt': False,
    'diag-teacher': False,
    'diag-tensor-link': 'p2p',
    'diag-tier-frozen': False,
    'diag-sleep-refuse': False,
    'diag-tier-ram': 0,
    'diag-tier-vram': 0,
    'diag-tree-verify': False,
    'image': 'photo.png',
    'image-at': 0,
    'image-pad-id': 1,
    'prefill-until': 256,
    'spec-corrupt': 0,
    'spec-oracle': 0,
}

MODEL = {
    'gpu': 0,
    'kv': 'int8',
    'max-context': 262144,
    'max-running': 8,
    'kv-pool': '300k',
    'vision': 'dynamic',
    'vision-exe': 'basalt-vision',
    'media-cache': True,
    'vision-cache-mib': 512,
    'gpu-mode': 'single',
    'gpu-share': [1.0],
    'expert-cache': 'auto',
    'vram-reserve-mib': 512,
    'ram-reserve-mib': 2048,
    'resident-budget-gib': 24,
    'prompt-cache': 4,
    'conversation-cache-mib': 2048,
    'conversation-cache-disk-mib': 16384,
    'idle-sleep': 300,
    'idle-unload': 600,
    'temperature': 0.7,
    'top-p': 0.95,
    'top-k': 40,
    'min-p': 0.01,
    'presence-penalty': 0.0,
    'frequency-penalty': 0.0,
    'repetition-penalty': 1.0,
    'penalty-last-n': 256,
    'seed': 1234,
    'min-free-vram-mib': 1024,
    'reasoning-effort': 'medium',
    'reasoning-budget-tokens': 4096,
    'reasoning-wrap-up': 'model',
    'thinking-loop-tokens': 64,
    'thinking-cycle-tokens': 128,
    'thinking-max-codeblocks': 8,
    'video-max-tokens': 12288,
    'answer-room': 'auto',
    'fit-max-tokens': True,
    'grammar': True,
}


SERVER_KEYS = ["version"]


# a model entry takes its own modelSettings keys and may also override any engine flag
MODEL_SET = (set(json.loads(SCHEMA.read_text(encoding="utf-8"))["$defs"]["modelSettings"]["properties"])
             | set(json.loads(SCHEMA.read_text(encoding="utf-8"))["$defs"]["engineFlags"]["properties"]))


def load_schema():
    return json.loads(SCHEMA.read_text(encoding="utf-8"))


def load_translations():
    if not TSV.exists():
        return {}
    out = {}
    for line in TSV.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        key, _, text = line.partition("\t")
        out[key] = text
    return out


def schema_sections(schema):
    """{section: ordered [key, ...]} for the four top-level places a key can live."""
    return {
        "version": ["version"],
        "server": list(schema["properties"]["server"]["properties"]),
        "engine": list(schema["$defs"]["engineFlags"]["properties"]),
        "models": list(schema["$defs"]["modelSettings"]["properties"]),
    }


def build_example(schema):
    """The example config: every schema key, at the value in its section's dict, or a type-derived placeholder."""
    sections = schema_sections(schema)
    tables = {"server": SERVER, "engine": ENGINE, "models": MODEL}
    models = {"model": "Qwen4-35B-A3B-Unbound-NVFP4-PLE-Q8_0.basalt", "alias": "unbound"}
    models.update(MODEL)
    return {
        "version": 2,
        "server": {k: SERVER.get(k, 0) for k in sections["server"]},
        "engine": {k: ENGINE.get(k, 0) for k in sections["engine"]},
        "models": [models],
    }


def type_of(schema, key):
    """The key's declared type, as the document's 类型 column shows it."""
    for node in (schema["properties"]["server"], schema["$defs"]["engineFlags"], schema["$defs"]["modelSettings"]):
        prop = node["properties"].get(key)
        if prop is None:
            continue
        if "enum" in prop:
            return "enum " + "/".join(str(e) for e in prop["enum"])
        if "anyOf" in prop:
            parts = []
            for branch in prop["anyOf"]:
                if "const" in branch:
                    parts.append(str(branch["const"]))
                elif isinstance(branch.get("type"), list):
                    parts += [x for x in branch["type"] if x != "null"]
                elif "type" in branch:
                    parts.append(branch["type"])
            return "/".join(dict.fromkeys(parts)) or "?"
        t = prop.get("type")
        if isinstance(t, list):
            return "/".join(x for x in t if x != "null")
        return t or "?"
    return "?"


def row(key, zh, schema):
    return f"| `{key}` | {type_of(schema, key)} | {zh} |"


def build_markdown(schema, zh):
    sections = schema_sections(schema)
    grouped = {k for _, keys in GROUPS for k in keys}
    out = [
        "# basalt 配置文件详解",
        "",
        "由 `local-docs/gen_config_docs.py` 从 `docs/configuration/basalt_config.schema.json` 生成，",
        "中文文案来自 `local-docs/basalt_config.zh.tsv`。不要直接编辑本文件。",
        "",
        f"对应示例：[basalt_config.example.json](basalt_config.example.json)"
        f"（覆盖 schema 里全部 {sum(len(v) for v in sections.values())} 个键）。",
        "",
        "Schema 本体：[docs/configuration/basalt_config.schema.json](../docs/configuration/basalt_config.schema.json)"
        "，由 [data/flags.toml](../data/flags.toml) 生成。",
        "",
        "## 总览",
        "",
        "顶层只有四个键，`additionalProperties: false`，多写一个就报错：",
        "",
        "| 键 | 类型 | 说明 |",
        "| --- | --- | --- |",
        "| `version` | 常量 `2` | 必须是 2。 |",
        "| `server` | 对象 | 服务器本身：监听、页面、队列、日志、计价、默认采样器。 |",
        "| `engine` | 对象 | 传给引擎的 flag。对每个模型生效。 |",
        "| `models` | 数组，**必填** | 每个元素一个模型包。 |",
        "",
        "`engine` 里的键可以在 `models[]` 的条目里按模型覆盖；`models[]` 条目额外接受 `model`（包路径）",
        "和 `alias`（模型名），这两个不在 schema 的 `modelSettings` 里，但配置读取器认。",
        "",
        "---",
        "",
    ]
    for title, keys in GROUPS:
        out += [f"## {title}", "", "| 键 | 类型 | 含义与用法 |", "| --- | --- | --- |"]
        out += [row(k, zh.get(k, MISSING), schema) for k in keys]
        out.append("")
    known = grouped | set(sections["server"]) | set(sections["engine"]) | set(sections["models"])
    leftover = [k for k in sections["engine"] if k not in known]
    if leftover:
        out += ["## 未分组", "", "| 键 | 类型 | 含义与用法 |", "| --- | --- | --- |"]
        out += [row(k, zh.get(k, MISSING), schema) for k in leftover]
        out.append("")
    out += [
        "---",
        "",
        "## 校验",
        "",
        "```bash",
        "basalt config check local-docs/basalt_config.example.json          # 构建之后",
        "python -m serve.config_check local-docs/basalt_config.example.json --json   # 不构建时",
        "```",
        "",
        "不带 `--engine-bin` 时，[serve/config_check.py:44](../serve/config_check.py#L44) 跳过对 `engine` 段 flag 的核对；",
        "构建之后用 `basalt config check` 才会带上。",
        "",
    ]
    return "\n".join(out) + "\n"


def wrap(text, width=96, indent="#   "):
    """Fold one description onto comment lines; the kv entry alone runs past 1500 characters."""
    out, line = [], ""
    for word in text.split():
        if line and len(line) + 1 + len(word) > width:
            out.append(line)
            line = word
        else:
            line = word if not line else line + " " + word
    if line:
        out.append(line)
    return "\n".join(indent + l for l in out)


def toml_value(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, str):
        return '"' + v.replace('"', '\\"') + '"'
    if isinstance(v, list):
        return "[" + ", ".join(toml_value(x) for x in v) + "]"
    return repr(v)


def annotated(schema, zh, marker="#"):
    """One annotated block per section: every key, its type, and its Chinese description."""
    sections = schema_sections(schema)
    example = build_example(schema)
    out = [f"{marker} 由 local-docs/gen_config_docs.py 生成。类型与说明来自 schema 与 basalt_config.zh.tsv。", ""]
    for title, keys in (("version", ["version"]), ("server", sections["server"]),
                        ("engine", sections["engine"]), ("models", sections["models"])):
        if title == "version":
            out += [f"{marker} version: 常量 2", "version = 2", ""]
            continue
        head = f"[{title}]" if title != "models" else "[[models]]"
        out += [f"{marker} {title}", head]
        table = example["models"][0] if title == "models" else example[title]
        # a model entry may also override engine flags, so walk what the example holds, not just modelSettings
        keys = list(keys) + [k for k in table if k not in keys and k not in ("model", "alias")]
        for k in keys:
            out.append(wrap(zh.get(k, MISSING), indent=f"{marker}   [{type_of(schema, k)}] "))
            out.append(f"{k} = {toml_value(table[k])}")
        out.append("")
    return "\n".join(out) + "\n"


def yaml_value(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, (list, dict)):
        return json.dumps(v, ensure_ascii=False)
    return '"' + str(v).replace('"', '\\"') + '"'


def yaml_text(schema, zh):
    """The same annotation in YAML: comments above each key, values indented under their section."""
    sections = schema_sections(schema)
    example = build_example(schema)
    out = ["# 由 local-docs/gen_config_docs.py 生成。类型与说明来自 schema 与 basalt_config.zh.tsv。", ""]
    out += ["version: 2", ""]
    for title in ("server", "engine"):
        out.append(f"{title}:")
        for k in sections[title]:
            out.append(wrap(zh.get(k, MISSING), indent="  # [%s] " % type_of(schema, k)))
            v = example[title][k]
            out.append(f"  {k}: " + yaml_value(v))
        out.append("")
    out.append("models:")
    out.append("  - model: Qwen4-35B-A3B-Unbound-NVFP4-PLE-Q8_0.basalt")
    out.append("    alias: unbound")
    extra = [k for k in example["models"][0] if k not in sections["models"] and k not in ("model", "alias")]
    for k in sections["models"] + extra:
        out.append(wrap(zh.get(k, MISSING), indent="    # [%s] " % type_of(schema, k)))
        v = example["models"][0][k]
        out.append(f"    {k}: " + yaml_value(v))
    return "\n".join(out) + "\n"


def check(schema, zh):
    """Report drift: schema keys with no value or no translation, and stale TSV rows."""
    sections = schema_sections(schema)
    every = {k for keys in sections.values() for k in keys}
    problems = []
    for section, table in (("server", SERVER), ("engine", ENGINE), ("models", MODEL)):
        for k in sorted(set(sections[section]) - set(table)):
            problems.append(f"{section} 值表缺 {k}")
    for k in sorted(every - set(zh)):
        problems.append(f"TSV 缺 {k}")
    for k in sorted(set(zh) - every - EXTRA_KEYS):
        problems.append(f"TSV 多 {k}（schema 里已没有）")
    grouped = {k for _, keys in GROUPS for k in keys}
    for k in sorted(grouped - every - EXTRA_KEYS):
        problems.append(f"GROUPS 多 {k}（schema 里已没有）")
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="report drift without writing")
    ap.add_argument("--format", choices=["json", "md", "toml", "yaml"], action="append",
                    help="which outputs to write; repeatable, default json and md")
    args = ap.parse_args()

    schema = load_schema()
    zh = load_translations()
    problems = check(schema, zh)
    if problems:
        print("\n".join(problems))
    if args.check:
        return 1 if problems else 0

    formats = args.format or ["json", "md"]
    written = []
    if "json" in formats:
        OUT_JSON.write_text(json.dumps(build_example(schema), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        written.append(OUT_JSON.name)
    if "md" in formats:
        OUT_MD.write_text(build_markdown(schema, zh), encoding="utf-8")
        written.append(OUT_MD.name)
    if "toml" in formats:
        (HERE / "basalt_config.example.toml").write_text(annotated(schema, zh), encoding="utf-8")
        written.append("basalt_config.example.toml")
    if "yaml" in formats:
        (HERE / "basalt_config.example.yaml").write_text(yaml_text(schema, zh), encoding="utf-8")
        written.append("basalt_config.example.yaml")
    print(f"wrote {', '.join(written)}" + (f" ({len(problems)} 处缺口)" if problems else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
