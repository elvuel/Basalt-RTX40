# basalt 配置文件详解

由 `local-docs/gen_config_docs.py` 从 `docs/configuration/basalt_config.schema.json` 生成，
中文文案来自 `local-docs/basalt_config.zh.tsv`。不要直接编辑本文件。

对应示例：[basalt_config.example.json](basalt_config.example.json)（覆盖 schema 里全部 218 个键）。

Schema 本体：[docs/configuration/basalt_config.schema.json](../docs/configuration/basalt_config.schema.json)，由 [data/flags.toml](../data/flags.toml) 生成。

## 总览

顶层只有四个键，`additionalProperties: false`，多写一个就报错：

| 键 | 类型 | 说明 |
| --- | --- | --- |
| `version` | 常量 `2` | 必须是 2。 |
| `server` | 对象 | 服务器本身：监听、页面、队列、日志、计价、默认采样器。 |
| `engine` | 对象 | 传给引擎的 flag。对每个模型生效。 |
| `models` | 数组，**必填** | 每个元素一个模型包。 |

`engine` 里的键可以在 `models[]` 的条目里按模型覆盖；`models[]` 条目额外接受 `model`（包路径）
和 `alias`（模型名），这两个不在 schema 的 `modelSettings` 里，但配置读取器认。

---

## 监听与页面

| 键 | 类型 | 含义与用法 |
| --- | --- | --- |
| `host` | string/number | 监听地址。`0.0.0.0` 服务整个网络；**不带 `api-key` 时绝不要这么写**。 |
| `port` | string/number | TCP 端口。服务 `/v1/*`、Anthropic 路径、Kobold、分词器路由、`/metrics`、`/props`、`/slots`。 |
| `listen-fd` | string/number | 在这个已打开的 TCP socket 描述符上服务（systemd socket activation 传 `3`），不再绑定 `host`/`port`。别的值会让启动停下。`web-port` 仍自己绑端口。**仅 Linux**。 |
| `web-host` | string/number | 页面的监听地址。需要配合 `web-port`。 |
| `web-port` | string/number | 页面单独占的端口。页面本身、它的数据、`/status` 和模型控制走这里；客户端 API 走 `host`/`port`。两边对对方的路由答 404，`/health` 两边都答。不写就是单端口服务一切。 |
| `open` | boolean | 就绪时打开 web 页面。 |
| `allowed-host` | string/number/array | 额外应答这个 `Host` 名；`"*"` 关掉这个检查。 |
| `cors-origin` | string/number/array | 允许来自这个 origin 的网页调 `/v1/*`。 |

## 图片与媒体

| 键 | 类型 | 含义与用法 |
| --- | --- | --- |
| `image-url-host` | string/number/array | 允许别的机器用这个 host 上的 `http(s)` 图片 URL。 |
| `image-dir` | string/number/array | 允许别的机器读这个目录下的图片文件。 |
| `image-remote-only` | boolean | 把本机的请求也当作远程处理。 |

## 队列与多模型

| 键 | 类型 | 含义与用法 |
| --- | --- | --- |
| `max-queue` | string/number | 最多多少个请求在等它模型的轮次；再多一个拿到 429 带 `Retry-After`。 |
| `queue-timeout` | string/number | 一个请求最多等多久它模型的轮次；超时拿 503 带 `Retry-After`。 |
| `max-loaded-models` | string/number | 同时最多加载几个模型。请求已加载的模型立刻跑；请求别的模型会加载它，先结束它那些卡上的模型，数量满时再结束最近最少用的空闲模型。两个已加载模型绝不共享一张卡。 |
| `model-cache-mib` | string/number | 把路由器换走的模型停在内存里，所有停放的模型合计不超过这么多 MiB（最近最少用的先出），于是换回来是一次内存拷贝而不是一次 SSD 加载。多个模型且**仅 Linux**。 |
| `min-free-vram-mib` | string/number | 只有空闲显存这么多以上才加载一个未加载的模型；否则 503。（此项 schema 归在 modelSettings，见下。） |

## 日志与调试

| 键 | 类型 | 含义与用法 |
| --- | --- | --- |
| `debug` | boolean | 每个请求一行日志，外加模型原始文本。 |
| `request-lines` | boolean | 把每请求摘要回显到 stdout。 |
| `log-colors` | enum auto/on/off | 服务器控制台日志的 ANSI 颜色。`auto` 在终端上色，除非设了 `TERM=dumb` 或 `NO_COLOR`；`on` 总是上色；`off` 关掉。覆盖 `BASALT_LOG_COLORS`。 |
| `session-headers` | string/number | 优先读取的请求会话 id 的 HTTP header，排在内置列表（`x-opencode-session-id`、`x-session-id`、`x-claude-code-session-id` 等）之前；请求 body 的 `session_id` 排最后。这个 id 决定保留会话的那个槽。 |
| `max-payload-mib` | string/number | 服务器读取的最大请求 body；更大的拿 413。 |

## 启动行为

| 键 | 类型 | 含义与用法 |
| --- | --- | --- |
| `lazy` | boolean | 启动时不加载，第一个请求才加载。会丢掉 sidecar 编码器。 |
| `mock-engine` | boolean | 用一个脚本化的引擎代替真模型，给客户端和测试用；此时不需要 `model`。 |
| `script` | string/number/array | mock 引擎依次给出的回答；最后一个重复。 |
| `tokenizer` | string/number | mock 引擎的分词器（不写就是字节分词器）。 |
| `pool-spread` | boolean | 在请求池里，没有 session ID 的请求先按负载路由（先挑有空位且没读过 prompt 的副本），prompt 前缀匹配只作平手判据。 |

## 采样默认值

| 键 | 类型 | 含义与用法 |
| --- | --- | --- |
| `more-samplers` | enum on/off | `on`：请求可以设 `tfs`、`typical`、`top_a`、`xtc_*`、`dynatemp_*`、`smoothing_*`（它们需要 `top_k` 在 1..64）；`off`：这样的请求拿 400。 |
| `gbnf-grammar` | enum on/off | `on`：任何生成 API 上的请求可以用自己的 `grammar`（GBNF）或 `grammar_schema`（JSON schema）约束文本；`off`：这样的请求拿 400。工具和响应格式的语法无论如何都归 `grammar` 管。 |
| `tfs` | string/number | tfs 采样器默认值。 |
| `typical` | string/number | typical 采样器默认值。 |
| `top-a` | string/number | top-a 采样器默认值。 |
| `xtc-threshold` | string/number | xtc 阈值默认值。 |
| `xtc-probability` | string/number | xtc 概率默认值。 |
| `dynatemp-min` | string/number | dynatemp 下限默认值。 |
| `dynatemp-max` | string/number | dynatemp 上限默认值。 |
| `dynatemp-exponent` | string/number | dynatemp 指数默认值。 |
| `smoothing-factor` | string/number | smoothing 因子默认值。 |
| `smoothing-curve` | string/number | smoothing 曲线默认值。 |
| `thinking-temperature` | string/number | 请求不写 `thinking_temperature` 时的默认：thinking 块的Temperature；`temperature` 在 `</think>` 之后生效。 |

## 会话与工具

| 键 | 类型 | 含义与用法 |
| --- | --- | --- |
| `force-call-on-reopen` | boolean | 对分块思考的模型：给了工具、而它在说任何话或调任何工具之前开了第二个 thinking 块时，关掉这个块并强制一次调用，相当于 `tool_choice` 为 `required`。关掉时由模型自己决定。 |

## 健康、计数与计价

| 键 | 类型 | 含义与用法 |
| --- | --- | --- |
| `health-loading` | enum 200/503/200/503 | 模型加载中（启动加载、换入、唤醒）时 `GET /health` 的回答。`200` 答 200 带 `"loaded": false` 和加载百分比；`503` 答 503，带同样字段外加 `progress`（0..1）和 `message`，给前面那个把任何 200 都当作就绪的代理用。 |
| `totals-file` | string/number | 跨重启保存请求和 token 计数的文件。`none` 或 `off`：不保存。既没有配置文件也没有 `totals-file` 时同样不保存。 |
| `totals-reset` | boolean | 从零开始计数：当前文件移到 `.prev.json`。 |
| `cost-in` | string/number | 每百万输入 token 的价钱，用于合计里的美元数字。 |
| `cost-out` | string/number | 每百万输出 token 的价钱。 |
| `cost-cache-write` | string/number | 每百万新写（cache-write）输入 token 的价钱。命令行给的价压过合计文件里存的；服务器运行时 `POST /api/pricing` 可以改。 |
| `cost-cache-hit` | string/number | 每百万复用（cache-hit）输入 token 的价钱。同上。 |

## KV 与上下文

| 键 | 类型 | 含义与用法 |
| --- | --- | --- |
| `kv` | string/number | KV 存储格式。各模型接受的取值不同，不接受的会被拒并列出可用的；`/v1/models` 按模型列出 `kv`。常见：`fp16`、`fp8`、`int8`、`nvfp4`、`q4_0`、`k8v4`、`k8v5`、`f32`。 |
| `kv-resident` | string/number | 把 N 个 cell 的 KV 留在显存、其余放在 pinned 内存。Flash-Next 和 Qwen4-35B-A3B 每个槽这样流式跑自己的 K/V；`k8v5` 拒绝这个 flag。Qwen3.8-27B 每层把前 N 个位置留在卡上。输出不变。 |
| `kv-disk` | string/number | 把流式的 INT8 K/V 块放在 `DIR` 的磁盘上（无缓冲 DirectFile I/O），只把显存常驻槽、紧凑 scale 和一个小的内存 staging 环留在内存。要求 `kv int8`、显式的正 `kv-resident N`（最小 20480）、以及单条活跃会话。 |
| `kv-pool` | True/string/integer | 有 KV 池的模型从同一个池给每个槽供 cell，每个槽都能用到整个 `max-context`。`true`：随会话增长收缩。计数（`300000`、`"300k"`、`"1M"`）：从启动起持有这么多 token 的 KV，作为下限。`"full"`：`max-running` 个槽各自持有整个 `max-context`，启动时全分配、从不削减。放不下的下限会被拒，并给出能放下的最大计数。 |
| `max-context` | string/number | 最长上下文。每个槽都到得了。KV 缓存随它增长。 |
| `max-new` | string/number | 生成的 token 数。 |
| `rope-scaling` | string/number | Flash-Next 和 Qwen3.8-27B。超出训练长度（Qwen3.8-27B：`max-context` 最大 262,144 x `rope-scale`）。整次运行固定，且改变每个位置的旋转，短 prompt 也一样。 |
| `rope-scale` | string/number | 同上两个模型。`linear` 和 `yarn` 的因子。 |
| `rope-freq-base` | string/number | 同上两个模型。原始 RoPE 值。除非你清楚它们的值，留 0。 |
| `rope-freq-scale` | string/number | 同上两个模型。原始 RoPE 值。除非你清楚它们的值，留 0。 |
| `yarn-orig-ctx` | string/number | 同上两个模型。YaRN 参数，同 llama.cpp。 |
| `yarn-ext-factor` | string/number | 同上两个模型。YaRN 参数，同 llama.cpp。 |
| `yarn-attn-factor` | string/number | 同上两个模型。YaRN 参数，同 llama.cpp。 |
| `yarn-beta-fast` | string/number | 同上两个模型。YaRN 参数，同 llama.cpp。 |
| `yarn-beta-slow` | string/number | 同上两个模型。YaRN 参数，同 llama.cpp。 |
| `prefill` | string/number | 仅 Flash-Next。prompt chunk 大小。 |
| `prefill-until` | string/number | 批处理前 P 个 prompt 位置；其余 teacher-forced 跑。 |

## 提示词缓存与会话

| 键 | 类型 | 含义与用法 |
| --- | --- | --- |
| `prompt-cache` | string/number | 一条会话保留的检查点数，Flash-Next 上每个约 118 MB 内存。`0` 表示每个 prompt 都从头读。 |
| `prompt-cache-root` | string/number | 系统 prompt 至少这么长时，在它的结尾打检查点。 |
| `prompt-cache-every` | string/number | qwen4exp 打包的模型（Flash-Next、Qwen4-35B-A3B）。长消息每 N 个 token 也打一个检查点，保留最深的四个（仅内存），于是同一条消息换个结尾时，从改动前的检查点起重读。需要检查点池和一个装得下每个专家的专家缓存；跨卡读取不占。默认关：在这些检查点处切开的分段读取，取整方式与整读不同。 |
| `checkpoint-pool-mib` | string/number | 每个槽共享、检查点所用的 pinned 内存，从启动起持有（绝不超过槽能持有的量）。这个池受加载后剩下的主机内存封顶；Flash-Next 在它的内存副本之前先持一条会话的检查点，所以槽不会从专家那里抢内存。超过后最近最少用的检查点离开。要的下限低于两个检查点会让启动停下；内存上限留给它的低于两个时会带警告关掉，启动继续但没有池。 |
| `turn-token` | string/number | 开启一轮聊天的 token；检查点打在最后一个之前。 |
| `tail-role-token` | string/number | 以这个 token 开头的一小段收尾轮次，会保留它前面的检查点。 |
| `conversation-cache-mib` | string/number | 停放会话（含来自空闲槽的）的内存预算。 |
| `conversation-cache-page-lock` | enum on/off | 给停放的会话内存层做页锁。`off` 时该层仍工作，OS 可以把它的页换出。 |
| `conversation-cache-prefault-mib` | string/number | 可选：为 Qwen4 会话预预备主机缓冲。启用时就绪缓冲和在途缓冲共享内存缓存预算。 |
| `conversation-cache-slots` | string/number | 最多多少条普通停放会话；空闲槽在同一个内存预算内有自己的数量上限。 |
| `conversation-cache-min-free-mib` | string/number | 停放时保留多少物理内存空闲。 |
| `conversation-cache-min-tokens` | string/number | 只停放至少这么多 token 的会话。 |
| `conversation-idle-seconds` | string/number | 一条空闲会话这么久没有轮次就离开显存：有层收就去内存或磁盘层，没有就丢掉。它的 cell 回到 KV 池和专家缓存。当运行中的请求要它的空间时，过期且无层可收的会话也会被丢掉；没有这个设置时它留在显存里。 |
| `conversation-cache-eviction` | enum lru/value | 压力下哪条停放会话先离开内存缓存：最旧的，还是复用所省 prompt 读取每 MiB 最少的那条。 |
| `conversation-cache-disk-min-tokens` | string/number | 只把至少这么多 token 的会话存到磁盘；内存停放不变。 |
| `conversation-cache-disk-mib` | string/number | 停放会话的磁盘预算。 |
| `conversation-cache-disk-queue-mib` | string/number | 排队快照（含正在写的那个）的内存上限。从会话直接写绕过这个上限；内存层放不下的 park 从会话写出（见 `conversation-cache-park-mode`）。设 `conversation-cache-disk-mib` 为 0 关掉磁盘缓存。 |
| `conversation-cache-park-mode` | enum auto/stream/image | 一次 park 怎么到磁盘层。`auto`：内存层永远装不下这个镜像、或内存准入不了时从会话写，否则作为整镜像写。`stream`：磁盘层肯收的地方都走它，内存层只留 streaming 装不下的。`image`：总是先把整镜像准入内存，持到 writer 拿到为止。 |
| `conversation-cache-dir` | string/number | 磁盘层的另一个文件夹。 |

## 显存、专家层与内存

| 键 | 类型 | 含义与用法 |
| --- | --- | --- |
| `expert-cache` | string/number | 留在显存的专家 blob。`auto` 取权重、会话和预留之后放得下的量。给计数则精确 honoured，否则启动被拒并给一行说明（放得下的量、空闲显存、预留）；它从不被削减。 |
| `expert-profile` | string/number | 哪些专家从启动就在显存里。 |
| `expert-profile-save` | string/number | Qwen4-35B-A3B 和 Flash-Next。退出时和请求之间保存自适应层学到的摆放。下次启动读它。 |
| `expert-profile-save-every` | string/number | 两次保存之间最少几分钟。周期性保存会等最后一个活跃请求结束。0 表示只在退出时保存。 |
| `vram-reserve-mib` | string/number | 主卡上为 graph、scratch 和 head 保留的空闲显存。Flash-Next 和 Qwen4-35B-A3B 会把它们在专家缓存之后加载的东西（窗口缓冲和 graph、头几个请求分配的）算在旁边，于是引擎就绪后和请求之间这么多是空的，只有请求的 scratch 从中出。给值对所有模型含义相同并被保留，0 也是。唯一例外是模型需要的下限（Linux 128 MiB，Windows 和 WSL2 256，驱动会在其下分页；GLM 的延迟加载空间可以设得更高）：更小的值被抬到它，启动日志的 `VRAM reserve` 行会说明。 |
| `vram-elastic` | boolean | 仅 Flash-Next。分段持有专家缓存，好让 `POST /v1/vram` 在请求之间借出显存。 |
| `vram-segment-mib` | string/number | 仅 Flash-Next。`vram-elastic` 的段大小。 |
| `ram-reserve-mib` | string/number | 给系统其余部分留空的内存。专家层在引擎自己的主机缓冲之后拿走它之上的部分，服务期间的内存守卫 hold 住它。`0` 什么都不留并关掉守卫。 |
| `resident-experts` | boolean | 把 GPU 不持有的专家留在页锁内存里。内存不够时退回文件映射。 |
| `resident-budget-gib` | string/number | 内存里的专家最多 N GiB，热的优先。 |
| `resident-cpu-experts` | boolean | 配 `mmap-experts`：把内存常驻的专家留在普通内存里。 |
| `mmap-experts` | boolean | Qwen3.8-Flash-Next 和 Qwen4-35B-A3B。用文件映射代替内存副本。重启后的头几轮因为页缺页而更慢，基准测试要把它们丢掉。 |
| `shared-expert-arena` | string/number | Qwen3.8-Flash-Next 和 Qwen4-35B-A3B。跨进程共享常驻 arena 的同一个文件（放在 `/dev/shm`）。第一个引擎填它。后来的引擎在源文件不变时复用它。替换或修改 pack 之后要用新的 arena 文件。 |
| `peer-exclusive` | boolean | 配 `--resident-experts`：对等卡上的专家只留在那里，不再也在内存里（省内存）。对等卡从文件填；swap 通过主机内存在 GPU 和内存之间移动对等持有的专家。不设时自动（只有当它能让每个专家都离开 SSD 时才为 on）。 |
| `no-pool` | boolean | 跳过 CPU 专家池：纯 GPU 的下限。 |
| `pool-workers` | string/number | CPU 专家池 worker 数。不设时自动：除主机循环自旋那个核之外的每个物理核（混合 CPU 上配 `--pool-affinity auto` 时是 P 核减 1 加 E 核；`p-cores` 时是 P 核减 1），并下调到 worker 和主机线程能塞进一个 cgroup CPU 配额（容器 CPU 限制）。混合 CPU 上两个 pool flag 都不设时，多数模型的头几个解码窗口会拿这个数和 E 核减半的数比，留快的（相差 2% 内取小的）；介于两者之间的数不测。 |
| `pool-affinity` | enum auto/p-cores/all | 自动 pool 定尺寸时计入的核：`all`（物理核）、`auto`（默认，P 核和 E 核）、`p-cores`（只 P 核）。每种都排除一个核给主机。非混合 CPU 上三种模式计同样的核。若它们横跨多个 L3 缓存，即使给了显式 `--pool-workers`，pool 仍可能把每个 worker 限制在共享一个缓存的核上。 |
| `adapt-every` | string/number | Qwen3.8-Flash-Next 和 Qwen4-35B-A3B。每 N 个窗口一次自适应轮。 |
| `adapt-decay` | string/number | 同上。每轮之后施加到路由计数上的因子。 |
| `adapt-swaps` | string/number | 同上。一轮最多把多少个专家换进主 GPU。 |
| `peer-adapt-swaps` | string/number | 同上。一轮最多把多少个专家换进对等卡。 |
| `prefill-cpu-share` | string/number | 同上。流式 prompt 专家里由 CPU 计算的份额。固定，所以输出逐次运行相同。 |
| `plan-reclaim-mib` | string/number | 配 `--gpu-plan`：每卡按 `--gpu` 编号、以 MiB 计、算作额外空闲的内存，给一个要替换当前进程（它要重启的服务器）的启动用。 |

## n-gram 表（PLE）

| 键 | 类型 | 含义与用法 |
| --- | --- | --- |
| `ple-io` | string/number | Qwen4-35B-A3B、DeepSeek、Hy4-flash（有 n-gram 表的模型）。`direct`：行以 4 KiB 读从 SSD 读，所以这张表自己不占内存；`ram`：整张表在启动时锁进内存（在系统给的地方用透明大页），读它的行更快但占内存。旋转盘需要 `ram`。Linux 上 GPU 驱动持有这个锁，所以进程的 locked-memory 上限（`ulimit -l`、systemd `LimitMEMLOCK`）封顶不了它。 |
| `ple-row-cache` | string/number | Qwen4-35B-A3B。已取 n-gram 行的有界缓存，每行 90 字节。 |
| `ple-inflight` | string/number | Qwen4-35B-A3B。配 `ple-io direct` 时 n-gram 表在途的 SSD 读。 |
| `ple-delay-us` | string/number | 故障注入：每次 n-gram 行读不早于 U 微秒完成。 |

## 起草（drafting）

| 键 | 类型 | 含义与用法 |
| --- | --- | --- |
| `spec` | string/number | 最多 N 个 token 的验证窗口（Qwen3.8-27B：最多 16）。`0` 或 `1` 关掉。 |
| `drafter` | enum mtp/dflash2/dmtp | 同时有 MTP 和 DFlash 2 块起草器的 pack（Qwen4-35B-A3B）：用哪个起草。`dmtp`：MTP 起草第一个 token，后面由 DFlash 2 块起草；`dmtp` 不能和层 split 同跑。 |
| `dmtp-weights` | enum bf16/nvfp4 | dmtp 起草器的投影：`nvfp4`（默认）或 `bf16`（A/B 对照臂）。 |
| `mtp-window` | string/number | Flash-Next 和 Qwen4-35B-A3B。MTP 起草器注意最后 N 个 cell。 |
| `mtp-max-t` | string/number | 仅 Flash-Next。封顶 MTP 自己的窗口。 |
| `draft-vocab` | string/number | 起草器 head 打分的 token 列表。Inkling 2 Mini 和 Mistral 5 Nano：id 的文本列表（DFlash 2 起草器的、MTP 块的），`none` 打整个词表。Qwen4-35B-A3B：int32 id（转换器 `--draft-vocab` 的形式，启动时校验）代替 pack 的 `mtp/draft_vocab`；打整个词表的 head 拒绝它。 |
| `draft-experts` | string/number | DeepSeek 和 ERNIE-5.5-Flash。DeepSeek：每个起草器阶段保留的专家数（`0` = 全部 128）。ERNIE-5.5-Flash：每阶段在主卡缓存的热起草专家（`0`：无；更大的值是 128；负值是默认）。 |
| `relaxed-drafting` | boolean/string/number | 仅 Flash-Next。**改变输出。** 采样下保留模型给出概率 P 及以上的草稿。贪心、`logit_bias`、JSON 和工具调用保持精确。 |
| `suffix-draft` | string/number | 除 GLM 外所有模型。prompt lookup：从一个至少 N token 的更早重复填一个窗口。它的索引按 `max-context` 占主机内存：262,144 token 时每槽 64 MiB。 |
| `short-read` | string/number | 仅 Flash-Next。至多 N 个 token 的新部分通过解码窗口读。 |
| `draft-log` | string/number | 每个验证窗口一行（宽度、接受数、时间），以及每次 prompt lookup 跳过起草器启动时一行 `K`（匹配、提案、窗口）。 |
| `spec-corrupt` | string/number | 每第 N 个草稿换成一个错 token，用来测拒绝。 |
| `spec-oracle` | string/number | 在没有起草器的 pack 上配 `--spec N`：从一段期望的续写起草。验证精确性的测试。 |

## 有损路由

| 键 | 类型 | 含义与用法 |
| --- | --- | --- |
| `route-tail-skip` | boolean/string/number | Flash-Next、Qwen4-35B-A3B、DeepSeek、Hy4-flash、ERNIE-5.5-Flash。跳过任何 GPU 都不持有、且在每个窗口入口排名 R 及更低的专家；单独给时 R 为 k-1。Flash-Next 和 Qwen4-35B-A3B 需要设备 MoE 尾。 |
| `route-prior` | boolean/string/number | 同上的模型。给持有专家的 router 分数加 LAMBDA；单独给时 LAMBDA 为 0.5（DeepSeek 0.1、Hy4-flash 0.01、ERNIE-5.5-Flash 0.05）。Flash-Next 和 Qwen4-35B-A3B 需要设备 MoE 尾。 |
| `no-prompt-skip` | boolean | 仅 DeepSeek。每一行都过每一层。更慢；数学相同。 |

## 控制向量（仅 Flash-Next）

| 键 | 类型 | 含义与用法 |
| --- | --- | --- |
| `control-vector-scaled` | string/number | 带 scale 的向量。 |
| `control-vector` | string/number | scale 为 1 的向量。 |
| `control-vector-layer-range` | array | 它作用的层，含端点。 |
| `cvec-mode` | enum project/add | `add`：h += s v。`project`：h -= s (h.v) v。 |
| `cvec-dir` | string/number | 每层自己的方向，或 everywhere 用第 L 层的。 |

## 多卡

| 键 | 类型 | 含义与用法 |
| --- | --- | --- |
| `gpu` | string/number/array | 卡，按 `nvidia-smi` 编号。第一个是主卡；`all` 是按序的每张可见卡。可见卡多于一张而它未设时，启动时一条警告。 |
| `gpu-mode` | string/number | 这些卡一起做什么。`gpu` 指名两张及以上卡时**必填**，只有一张时是错误。 |
| `gpu-share` | string/number/array | 相对份额，按 `gpu` 的顺序每卡一个正数。 |
| `gpu-plan` | boolean | 把 `--gpu`、`--gpu-mode`、`--gpu-share` 的选择以 JSON 打印出来，附启动会在每张卡和内存里放什么，然后退出。 |
| `no-prompt-split` | boolean | Qwen4-35B-A3B peer 模式：长 prompt 完全在主卡上读。对等卡仍计算它专家的 those 行。 |
| `peer-reserve-mib` | string/number/array | 每张对等卡在其专家与 prompt 缓冲之后保留的空闲显存（数组按 `gpu` 顺序给每个对等一个值）。启动说对等的缓冲放不下时调高它。 |

## 采样与推理

| 键 | 类型 | 含义与用法 |
| --- | --- | --- |
| `greedy` | boolean | argmax 解码。 |
| `temperature` | string/number | 请求不写该字段时的默认值。 |
| `top-p` | string/number | 请求不写该字段时的默认值。 |
| `top-k` | string/number | 请求不写该字段时的默认值。 |
| `min-p` | string/number | 请求不写该字段时的默认值。 |
| `presence-penalty` | string/number | 请求不写该字段时的默认值。 |
| `frequency-penalty` | string/number | 请求不写该字段时的默认值。 |
| `repetition-penalty` | string/number | 请求不写该字段时的默认值。 |
| `penalty-last-n` | string/number | 请求不写该字段时的默认值。 |
| `seed` | string/number | 请求不写该字段时的默认值。 |
| `stop-eos` | boolean | 在一个 end-of-turn token 处停止。 |
| `eos-ids` | string/number | end-of-turn token。 |
| `reasoning-effort` | string/number | 不指名 effort、thinking 开关或预算的请求的推理强度。 |
| `reasoning-budget-tokens` | string/number | 不指名的请求的 thinking 预算。请求自己的值赢。 |
| `reasoning-wrap-up` | enum model/bare | 到 thinking 预算时，`bare` 只写收尾标记；`model` 在放得下时补上模型的收尾句。 |
| `thinking-loop-tokens` | string/number | 一个 token 连续重复这么多次就结束 thinking；`0` 关掉。 |
| `thinking-cycle-tokens` | string/number | 出现持续至少这么多个 token 的精确多 token 循环就结束 thinking（最小 64 且重复四次）。零关掉这个检查。 |
| `thinking-max-codeblocks` | string/number | thinking 完成这么多个围栏代码块就结束；`0` 关掉（例如 `6` 到 `8`）。 |
| `script-filter` | enum auto/ban-cjk/ban-latin/off | 在 `--serve` 下抑制跨文字系统的泄漏（CJK、谚文、假名、西里尔、泰语、阿拉伯、希伯来、天城文），且不动未命中的热路径（命中会产生一次带掩码的重画）：`auto` 对系统/最后一条用户轮里缺席的文字系统施加 `-10` logit 惩罚并带自适应解锁；`ban-cjk` 即使对中/韩 prompt 也硬禁（`-inf`）CJK/谚文；`ban-latin` 把拉丁文留在代码段和围栏内。可以每请求用 `script_filter` 覆盖。 |

## 视觉与视频

| 键 | 类型 | 含义与用法 |
| --- | --- | --- |
| `vision-external` | boolean | 服务器接受 embedding 来自 `basalt-vision --model FILE` 的图片（服务器的 `vision` 给 GPU 编号时会启动它）。 |
| `image` | string/number | 给一次性 prompt 的一张图：它的 embedding 块放在索引 N 的 prompt token 之前（每个 `--image` 都需要一个 `--image-at`；它们上升并留在 prompt 内）。 |
| `image-at` | string/number | 同上，放置索引。 |
| `image-pad-id` | string/number | 代表一张图那些行的 prompt token（`--serve`；默认是 pack 的）。 |
| `video-max-tokens` | string/number | 一段视频所有帧合计最多占的图片 token。视频需要 `vision` 和机器上的 FFmpeg 6/7/8/9。 |

## 服务与电源

| 键 | 类型 | 含义与用法 |
| --- | --- | --- |
| `serve` | boolean | 常驻并从 stdin 接请求（服务器的模式）。 |
| `fit-max-tokens` | boolean | 把 `max_tokens` 夹到剩下的上下文，而不是回 400。 |
| `grammar` | boolean | 在引擎内把工具调用和 JSON 格式（`json_object`、`json_schema`）约束到它们的 schema。没有它，别的 JSON 格式被 400 拒绝。 |
| `idle-sleep` | string/number | 空闲这么久后睡：显存释放，内存保留，几秒唤醒。仅 Linux。 |
| `idle-unload` | string/number | 空闲这么久后卸载。为别的程序释放显存。 |
| `stall-seconds` | string/number | 一个被服务的请求的心跳（一个 token、一个 prompt chunk、一个验证窗口）停这么久就结束引擎，好让服务器重启它，而不是让一个卡住的 kernel 占着 GPU。在 prompt 层从 SSD 读专家的 pack 上调高它：这样的层可能比一个解码步更久，默认值下它会在读的中途被结束（#1076）。 |

## 仅诊断

| 键 | 类型 | 含义与用法 |
| --- | --- | --- |
| `exp` | string/number | 诊断；`concur9_logit_hash=1` 在 stderr 打每个接受行的 logits hash；`beside_loan=1` 让卡有空间放缓冲时，解码槽旁的 prompt 读取也借缓存槽。 |
| `dump-residual` | string/number | 把残差或 head 输入写成 f32，供 bisect。 |
| `dump-mixed` | string/number | 把残差或 head 输入写成 f32，供 bisect。 |
| `dump-final-r` | string/number | 把残差或 head 输入写成 f32，供 bisect。 |
| `dump-routing` | string/number | 把残差或 head 输入写成 f32，供 bisect。 |
| `no-capture` | boolean | 直接跑层，不当 graph。需要 `--no-pool`。 |
| `stage-timing` | boolean | 按 kernel 计数的每阶段份额。需要 `--no-capture`。 |
| `graph-only` | boolean | 只计时每层的 `pre` graph。 |
| `gpu-only-full` | boolean | 重放每个 graph 和 head，不用 pool：每 token 的 GPU 下限。不能配 `gpu-mode split`。 |
| `gpu-stages` | boolean | 计时每层的三个 graph，打印，退出。不能配 `gpu-mode split`。 |
| `stats` | boolean | 每 token 墙上时间、主机阶段和 pool 的分解。 |
| `profile` | boolean | 每请求的 GPU 阶段时间。不用于 A/B 计时。 |
| `wait-stats` | boolean | 解码循环里的主机等待时间。 |
| `decode-timing` | boolean | Qwen4：解码窗口、主机阶段、自适应 swap 字节数，以及按阶段的到首 token 时间。 |
| `gap-warnings` | boolean/string/number | boolean/string/number。每个超过 N ms（默认 50）的解码间隙一行警告并点名原因；`all` 去掉 per-slot 上限；每小时最多 1000 行，之后一行封顶的。`basalt serve --debug` 打开它。 |
| `trace-ring` | boolean/string/number | boolean/string/number。飞行记录器：把最后 S 秒（默认 10，最多 60）的 trace 事件留在内存，由 `POST /v1/trace` dump 成 JSON 文件；dump 在 ui.perfetto.dev 打开。`basalt serve --debug` 打开它。 |
| `trace-dir` | string/number | trace dump 去哪（默认 `basalt-traces`）。 |
| `trace-gap-ms` | string/number | 一个 MS ms 及以上的解码间隙也自行 dump 飞行记录器，每分钟最多一次。 |
| `reproducible` | boolean | 让本来跟随实测时间的决策改用固定成本，于是同一起点逐个重放的贪心请求会重复它们的文本和专家摆放。改变的是哪个路径计算一个专家（GPU 还是 CPU），不是任一者的算术。用于基准；对照 `--diag-tier-frozen`。 |
| `force-zero-doorbell` | boolean | 在装不下每个专家的卡上做调度测试。输出按设计就是错的。 |
| `ppl-base` | string/number | `ppl=` 请求（wikitext KLD）的基文件，也是 `ppl=` 和 `score=` 请求写行的地方。 |
| `ppl-out` | string/number | `ppl=` 请求（wikitext KLD）的基文件，也是 `ppl=` 和 `score=` 请求写行的地方。 |
| `diag-batch-check` | boolean | N 个会话（2 个及以上）加一个 prompt 时：每个会话的窗口单独从新起点跑，对照同样窗口在同伴中从新起点跑，逐位比较。 |
| `diag-drafter-gpu` | string/number | DeepSeek：起草器跑在哪张卡。 |
| `diag-dump` | string/number | DeepSeek 和 Inkling 2 Mini：把起草器的块 dump 写进 DIR。 |
| `diag-fixed-experts` | boolean | Flash-Next：一个 prompt 的专家全在 GPU 上跑，一个窗口的验证器在显存里看不到任何专家，于是 CPU pool 计算每个窗口行。 |
| `diag-gpu-check` | boolean | 配 `--tokens-file`、`--max-new N` 和两张及以上卡：prompt 加 N 个贪心步，逐步记录 logits 或与参考运行比较。 |
| `diag-gpu-cut` | string/number | 配 `gpu-mode split`：第二张卡的第一层，代替份额算出的切点。 |
| `diag-gpu-ref` | string/number | 参考运行文件 / trace 文件。 |
| `diag-gpu-trace` | string/number | 参考运行文件 / trace 文件。 |
| `diag-gpu-same` | boolean | Flash-Next 配 `gpu-mode split` 和 `--diag-gpu-cut L`：split 的两个阶段都在 GPU 0，作为 split 的参考。 |
| `diag-logits` | string/number | 把每个解码行的 logits（f32）写到 FILE。 |
| `diag-main-card-bits` | boolean | Flash-Next：别的卡的阶段跑主卡的 cuBLAS 算法并按它的 SM 数规划，于是对等卡的 prompt 阶段和一个 split 与主卡逐位一致。代价是少量 prefill 速度。 |
| `diag-rows` | string/number | Hy4-flash 和 ERNIE-5.5-Flash：以恰好 N 行的窗口读 prompt。 |
| `diag-serial-prompt` | boolean | 一步一个 token 地走解码路径跑 prompt。 |
| `diag-teacher` | boolean | DeepSeek 配 `--spec-oracle`：teacher-force 文件里的 token 并计数不同的挑选。 |
| `diag-tensor-link` | enum host/p2p | enum `host`/`p2p`。配 `gpu-mode tensor`：两张卡 all-reduce 和 logit 交接用的链路。 |
| `diag-tier-frozen` | boolean | 专家层：不做未命中专家的总线取、不做提升，于是层的摆在加载后不被这两条路径移动。可重复性旋钮，不是多装或提速的办法。 |
| `diag-sleep-refuse` | boolean | 睡眠拒绝的诊断开关。 |
| `diag-tier-ram` | string/number | 内存层每层持有 N 个专家、显存层至多每层 N 个，不管放不放得下。用于复现和 bisect 摆放。 |
| `diag-tier-vram` | string/number | 内存层每层持有 N 个专家、显存层至多每层 N 个，不管放不放得下。用于复现和 bisect 摆放。 |
| `diag-tree-verify` | boolean | Qwen3.8-27B：把每个普通验证窗口也当作链状树窗口跑，并比较两者。 |
| `tokens` | string/number | 作为 token id 的 prompt。 |
| `tokens-file` | string/number | 作为 token id 的 prompt。 |

## models 段（31 个键，外加 `model` 和 `alias`）

| 键 | 类型 | 含义与用法 |
| --- | --- | --- |
| `model` | ? | 模型包路径。（不在 schema 的 `modelSettings` 里，但读取器认。） |
| `alias` | ? | 模型名。（同上。） |
| `max-running` | string/number | 同时最多跑多少个请求，即 vLLM 的 `max_num_seqs`。给 1 与不写在所有模型上等价。批处理窗口和槽的共享缓冲在启动时按它定尺寸，所以更多槽预留更多内存。槽来自模型的 KV 池，它建在旁边是一整个 `max-context` 的会话；装不下全部的卡拿到更少（启动日志说明），绝不是更小的上下文。GLM 和 ERNIE 只跑一个槽并拒绝它。 |
| `kv-pool` | True/string/integer | 有 KV 池的模型从同一个池给每个槽供 cell，每个槽都能用到整个 `max-context`。`true`：随会话增长收缩。计数（`300000`、`"300k"`、`"1M"`）：从启动起持有这么多 token 的 KV，作为下限。`"full"`：`max-running` 个槽各自持有整个 `max-context`，启动时全分配、从不削减。放不下的下限会被拒，并给出能放下的最大计数。 |
| `kv` | string/number | KV 存储格式。各模型接受的取值不同，不接受的会被拒并列出可用的；`/v1/models` 按模型列出 `kv`。常见：`fp16`、`fp8`、`int8`、`nvfp4`、`q4_0`、`k8v4`、`k8v5`、`f32`。 |
| `max-context` | string/number | 最长上下文。每个槽都到得了。KV 缓存随它增长。 |
| `gpu` | string/number/array | 卡，按 `nvidia-smi` 编号。第一个是主卡；`all` 是按序的每张可见卡。可见卡多于一张而它未设时，启动时一条警告。 |
| `gpu-mode` | string/number | 这些卡一起做什么。`gpu` 指名两张及以上卡时**必填**，只有一张时是错误。 |
| `gpu-share` | string/number/array | 相对份额，按 `gpu` 的顺序每卡一个正数。 |
| `expert-cache` | string/number | 留在显存的专家 blob。`auto` 取权重、会话和预留之后放得下的量。给计数则精确 honoured，否则启动被拒并给一行说明（放得下的量、空闲显存、预留）；它从不被削减。 |
| `vram-reserve-mib` | string/number | 主卡上为 graph、scratch 和 head 保留的空闲显存。Flash-Next 和 Qwen4-35B-A3B 会把它们在专家缓存之后加载的东西（窗口缓冲和 graph、头几个请求分配的）算在旁边，于是引擎就绪后和请求之间这么多是空的，只有请求的 scratch 从中出。给值对所有模型含义相同并被保留，0 也是。唯一例外是模型需要的下限（Linux 128 MiB，Windows 和 WSL2 256，驱动会在其下分页；GLM 的延迟加载空间可以设得更高）：更小的值被抬到它，启动日志的 `VRAM reserve` 行会说明。 |
| `ram-reserve-mib` | string/number | 给系统其余部分留空的内存。专家层在引擎自己的主机缓冲之后拿走它之上的部分，服务期间的内存守卫 hold 住它。`0` 什么都不留并关掉守卫。 |
| `resident-budget-gib` | string/number | 内存里的专家最多 N GiB，热的优先。 |
| `prompt-cache` | string/number | 一条会话保留的检查点数，Flash-Next 上每个约 118 MB 内存。`0` 表示每个 prompt 都从头读。 |
| `conversation-cache-mib` | string/number | 停放会话（含来自空闲槽的）的内存预算。 |
| `conversation-cache-disk-mib` | string/number | 停放会话的磁盘预算。 |
| `vision` | string/integer | 图片输入。GPU 编号在那张卡上跑一个 sidecar（占它专家缓存的一份切片）。`cpu` 很慢。需要一个有 vision projector 的模型。每张图 32 MiB 和 64 兆像素。`off`、`dynamic`、`cpu` 或编号。 |
| `vision-exe` | string | GPU 编号或 `cpu` 模式的 sidecar 编码器可执行文件。默认：引擎二进制旁边的 `basalt-vision`（带引擎后缀，Windows 上 `.exe`）。 |
| `media-cache` | boolean | 配 `vision` 为 `dynamic`：一张见过的图，在引擎支持时以它仍持有的 embedding 发给引擎，而不是重新编码。 |
| `vision-cache-mib` | string/number | 已编码视觉 embedding 的磁盘缓存保留预算（MiB），`dynamic` 和 sidecar 编码器都适用（temp 的 `basalt-vision-*` 文件夹下的 `SVE1` 文件）。调高它可以避免在长的多图历史里重新编码较早的图；开 `media-cache` 时保留的 embedding 也留在内存里。 |
| `video-max-tokens` | string/number | 一段视频所有帧合计最多占的图片 token。视频需要 `vision` 和机器上的 FFmpeg 6/7/8/9。 |
| `idle-sleep` | string/number | 空闲这么久后睡：显存释放，内存保留，几秒唤醒。仅 Linux。 |
| `idle-unload` | string/number | 空闲这么久后卸载。为别的程序释放显存。 |
| `temperature` | string/number | 请求不写该字段时的默认值。 |
| `top-p` | string/number | 请求不写该字段时的默认值。 |
| `top-k` | string/number | 请求不写该字段时的默认值。 |
| `min-p` | string/number | 请求不写该字段时的默认值。 |
| `presence-penalty` | string/number | 请求不写该字段时的默认值。 |
| `frequency-penalty` | string/number | 请求不写该字段时的默认值。 |
| `repetition-penalty` | string/number | 请求不写该字段时的默认值。 |
| `penalty-last-n` | string/number | 请求不写该字段时的默认值。 |
| `seed` | string/number | 请求不写该字段时的默认值。 |
| `min-free-vram-mib` | string/number | 只有空闲显存这么多以上才加载一个未加载的模型；否则 503。（此项 schema 归在 modelSettings，见下。） |
| `reasoning-effort` | string/number | 不指名 effort、thinking 开关或预算的请求的推理强度。 |
| `reasoning-budget-tokens` | string/number | 不指名的请求的 thinking 预算。请求自己的值赢。 |
| `reasoning-wrap-up` | enum model/bare | 到 thinking 预算时，`bare` 只写收尾标记；`model` 在放得下时补上模型的收尾句。 |
| `thinking-loop-tokens` | string/number | 一个 token 连续重复这么多次就结束 thinking；`0` 关掉。 |
| `thinking-cycle-tokens` | string/number | 出现持续至少这么多个 token 的精确多 token 循环就结束 thinking（最小 64 且重复四次）。零关掉这个检查。 |
| `thinking-max-codeblocks` | string/number | thinking 完成这么多个围栏代码块就结束；`0` 关掉（例如 `6` 到 `8`）。 |
| `answer-room` | string/integer | 为收尾 thinking 和答案保留的输出 token：`auto`，或一个固定数（`0`：无）。 |
| `fit-max-tokens` | boolean | 把 `max_tokens` 夹到剩下的上下文，而不是回 400。 |
| `grammar` | boolean | 在引擎内把工具调用和 JSON 格式（`json_object`、`json_schema`）约束到它们的 schema。没有它，别的 JSON 格式被 400 拒绝。 |

---

## 校验

```bash
basalt config check local-docs/basalt_config.example.json          # 构建之后
python -m serve.config_check local-docs/basalt_config.example.json --json   # 不构建时
```

不带 `--engine-bin` 时，[serve/config_check.py:44](../serve/config_check.py#L44) 跳过对 `engine` 段 flag 的核对；
构建之后用 `basalt config check` 才会带上。

