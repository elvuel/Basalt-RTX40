# 运行服务器

English: [running.md](../docs/running.md)

设置项：[configuration](configuration/index.md)。诊断参数：`bin/basalt --help`。引擎版本及它所基于的提交：`bin/basalt --version`。多个模型：[models and the router](configuration/models.md)。

## 启动

怎么判断模型已经加载完：顶栏显示 `· Ready`，控制台打印 `ready` 和 `loaded`，`/health` 返回 `"loaded": true`（带 [`--health-loading 503`](configuration/index.md) 时，在那之前它返回 503 和一个 `Retry-After`）。页面立刻可用，模型在它背后加载。顶栏用一行同时显示模型名和它的状态（`· Ready`、加载中的 `· 42%`、`· Offline`）；在选择器里挑一个模型就会加载它，那里每一行模型都有一个电源图标用来加载或卸载、一个睡眠图标用来休眠或唤醒；被拒绝的加载或卸载会把错误显示在栏里。`/health` 和 `/metrics` 显示加载进度：`load.percent` 和 `load.gib`，前者是百分比，后者是到目前为止已安放的 GiB，覆盖模型要加载的每一字节（一张卡、第二张卡、内存、以及用 `ple-io ram` 留在内存里的 n-gram 表）。带 [`--health-loading 503`](configuration/index.md) 时，加载进行中 `/health` 返回 503，并带上 `progress`、`message` 和 `Retry-After`，供前面那个把任何 200 都当作就绪的代理使用。启动加载失败会结束服务器。加载期间请求会等待，失败则拿到 503。

因设置而被拒绝的启动（KV 下限、上下文或槽放不下）以退出码 78 结束，服务器不会重试它：同样的参数还会被再拒绝一次。之后某次加载的其它失败启动（来自选择器的加载、一次换入、引擎死掉后的重启）会在 15 秒后重试：配置了多个模型时一次，只有一个模型时两次。

## 通过卸载把 GPU 让给外部

在 Windows 或 Linux 上发送 `POST /pause`，body 为 `{"unload":true}`。新的推理和加载请求会收到 503。即使 HTTP 200 也要检查 `unload`。`busy` 值意味着此前已准入的工作可能仍在使用 GPU 资源。等未完成的请求排空，并不断重试直到 `unloaded` 或 `not loaded`。在整个外部使用 GPU 期间保持 paused。发送 `POST /wake`，body 为 `{}`，恢复准入。权重按需重新加载。卸载会丢弃活的引擎状态。

## 并发请求

拥有多个槽的模型一次只跑一个请求，除非 `--max-running N`（配置 `"max-running"`）要求更多，上限是它的槽数（64）：即 vLLM 的 `max_num_seqs`。`--max-running 1` 与不写它等价。它从其 KV 池里做出 N 个槽，而这个池仍然装得下一整个 `--max-context` 的会话，单卡多卡都一样；当池能支撑某个请求的 prompt 时就准入它，后来的请求按到达顺序等待。启动要为给定的 N 付账：批处理窗口和各槽共享的缓冲区都按 N 个槽的行数来定尺寸，所以 8 个槽预留得比 64 个少，一个槽预留得最少（启动日志里的专家缓存或 KV 池那一行，会大出它省下的那部分）。一条很长的 agent 会话可以占住池的大部分，同时短请求在旁边跑；而单个请求能用到整个上下文，和一个槽时一样。启动日志的 `KV pool` 行给出池的大小和它所持的位置数。当池不够用时，空闲会话先被移到会话缓存（最久未用的先走），然后新请求等某个运行中的请求结束，而一个无法增长的运行槽会被抢占（它的 cell 转到内存，之后再原样回来）。`--kv-pool`（配置 `"kv-pool"`）设定从启动起就预留多少池。`on`（默认）让池随其会话增长和收缩。`--kv-pool N`（token 数：`300000`、`300k` 或 `1M`；k 是 x1000，M 是 x1000000）在启动时分配 N 个 token 的 KV 并保留到退出，这是一个下限：超过 N 时池照 `on` 一样增长收缩，但绝不会低于 N。`--kv-pool full` 保留池可能需要的全部，即 `--max-running` x `--max-context`，启动时全部分配且从不削减：没有槽会等空间或停放，代价是 N 倍的 KV，而进程的显存保持平稳。无论 N 是多少，`--max-context` 仍然封顶每一条会话。下限放不下的启动会被拒绝，并给出数字和能放下的最大 N（用那个 N 启动就能跑）。从启动就持有的下限是专家层拿不到的显存：小的下限放得进层给 prompt 和缓存留出的空间，别的都不变；大的下限会让层变小（启动日志会说明少了多少）。Qwen4 和 Qwen3.8-Flash-Next 在启动末尾、专家缓存安放完毕之后才持住这个下限：放得进缓存旁边空闲显存的下限不改变别的，更大的下限会拿走缓存最后的槽位，正如它所代表的会话那样（启动日志会说明有几个），放不下的话就在那里被拒绝。

当每个被路由到的专家都在同一侧计算时，一个请求的 token 在单独跑和批量跑时是一样的（贪心）：全在 GPU 上（Qwen4-35B-A3B 常驻），或全在 CPU 上。当专家分散在显存和内存之间（专家缓存、CPU 池、PCIe 份额）时，一个 token 的比特可能取决于它的专家跑在哪里，而这取决于缓存的历史，所以输出在最后一次 bit 上可能因运行而异、因单独与批量而异（[batching](architecture/batching.md#lossless-identity)）。

GLM 和 ERNIE 只跑一个槽，不接受任何槽参数。每个槽都能用到整个 `--max-context`；比这更长的请求会被 400 拒绝，并说明长度。

每个槽保留三个检查点（系统 prompt 结束处、最后两轮），所以共享同一段长系统 prompt 的请求只读它一次；而某轮如果接在客户端在同一槽里发出的旁路请求之后（对下一条消息的猜测，带着到当前的聊天一起发出），它就从那一轮之前恢复。带上 `--prompt-cache-every N`（默认关闭）并且专家缓存装得下每个专家时，qwen4exp 打包的模型（Flash-Next、Qwen4-35B-A3B）还会在一条长消息内部保留最多四个检查点，位置是 N 的倍数：同一份文档换个问题、或改了一行，只从改动之前那个检查点起重读。它们占用检查点池剩下的部分（`--prompt-cache 0` 时没有），并且最先离开它。在它们处切开的分段读取，取整方式与整读不同，所以回复可能在两个 token 几乎打平的地方出现分歧。单槽且没有会话缓存时（`--conversation-cache-mib 0`，默认），一个落在别的前缀上的请求会把它挤掉的会话逐个移到内存，前提是空闲内存仍高于 `--conversation-cache-min-free-mib`（默认 2560）和 `--ram-reserve-mib` 中较大的那个。该会话的下一轮从那里恢复。

内存层放不下的停放会先 shed 掉已停放的会话，按逐出策略挑，直到它自己的物理内存检查通过；只有连空层都剩不下多少空闲时才会被拒绝。同样的 shed 也服务于一个为腾出显存而离开的空闲槽的会话。写到磁盘层的会话，优先于 shed 掉内存里的一个 park。

两层会话缓存都没启用时，Qwen4 可以用旧 park 的完整主机 K/V 分配来喂它的替换分配，并在解码或空闲时间里预先备好缺失的分配。这份备用存储的上界由活镜像的需要和 park 的空闲内存下限共同决定。没有活镜像的空闲状态会丢掉这份备用存储；内存守卫也可以在不丢会话的情况下释放它。引擎在 prompt 读取和 park 之前通知 worker 停下，不等它。park 准入会计入 worker 在途的那一段。

启用内存会话缓存时，继续最新一轮不会把同一条会话再 park 一次。发生挤占时，内存缓存可以复用一个覆盖住 outgoing token、镜像和检查点的镜像。它成为最新的 park；恢复它时使用较早那次捕获的运行状态，而这个状态不必与 outgoing 状态逐位相同。

引擎对每个 prompt 做分词，并把它与各槽所持的内容、它们的检查点以及已停放的会话做匹配。客户端原样发回的回复，即使模型当初是用与分词器切分不同的片段写出的，也能续上（带图片的除外）。

### 会话亲和

有多个槽时，一个标明自己会话的请求会送到该会话所在的那个槽，于是下一轮接着已有的 K/V 继续。一个省略了上一轮回复中 thinking 的纯文本轮次，只要它保留了最新一轮的检查点，仍然偏好它自己会话的槽。只共享系统 prompt 不够。会话取以下 header 中第一个被设置的，然后是请求 body 里的 `session_id`：`x-llm-flow-id`、`x-claude-code-session-id`、`x-session-id`、`x-session-affinity`、`x-grok-conv-id`、`x-grok-session-id`。一个都没有的请求按最长共享前缀挑槽，其次挑最近最少使用的。一个会话可以占多个槽：客户端可以为一个会话和它的并行 subagent 发同一个 session id（Claude Code 的 `x-claude-code-session-id`，OpenCode 的 `X-Session-Id` 和 `x-session-affinity`，它们标出父会话），而每条会话都留在它 K/V 所在的那个槽。一个没续上该会话自己任何槽的请求，先取一个无人占用的；若所有槽都被占用，则该会话自己最近最少用的那个排在别的会话之前。

### 与解码中的槽并行的 prompt

最多 16,384 token 的 prompt 一次读完，各槽等上几秒。更长的 prompt 在它旁边读，用自己的线程，同时各槽继续解码。这期间到达的短请求在当前 chunk 结束时优先。当卡上有空闲内存放得下这次读取的缓冲区时，读取把它们放在专家缓存之外，这就让解码中的槽的专家留在原处，于是不改变它们的回复。在没有这块空间的卡上，读取会借走缓存最后的槽位，于是在它旁边解码的回复可能因近乎打平而不同。

## 控制台日志

每行都以 `[server]` 开头。值是 `key=value` 形式。启动时打印一份图例、每个模型一行、以及 `ready`、`loaded`、`kv`、`slots`。读 prompt 时，某个槽打印 `pp=<已读>/<总数>` 并附速率。请求生成期间，每 2 秒出现一条 `live` 行：每个槽的 `t/s` 是它从第一个 token 起的平均速率，`total` 是各槽速率之和。`kv` 行给出每张卡为其会话状态（KV 缓存和递归状态）所 backing 的量。槽从一开始就持有整个上下文的模型，会打印它的大小和 token 数。KV 随会话增长的模型打印 `elastic`：

```
[server] kv       0.1/10.6GiB cuda0 elastic slots=16 ceiling=936960
```

- `0.1/10.6GiB`：当前 backing 的量，比上上限：在某个请求被拒绝之前，这张卡为所有槽合计能 backing 的最大值。引擎在所有东西都加载完之后给出它，依据是卡真正能给的东西：预留之上的空闲显存，加上它从专家缓存一直拿到的下限。它绝不是各槽整个上下文加起来。
- `ceiling`：在那个上限上所有槽合计能持有的 token 数，也就是 `/v1/status` 给出的 `context.elastic_kv_ceiling`，并随其它分配占走或释放显存而保持更新。一个槽的首条会话还要 backing 该槽自己的状态，所以分散在很多槽上的会话，持有的 token 比一条长会话略少。
- 带 `--kv-pool` 时，这行读作 `held 4.0/4.0GiB` 而不是 `backed/ceiling`：第一个数是卡从启动起持有的下限，第二个是它的上限，而只有当上限高于所持下限时才出现 `elastic`。
- DeepSeek 的那行给出的是完整一条会话的缓存。

配置的 `--max-context` 限制一条会话，并不预留那么多 token。如果弹性 KV 上限更低，哪怕只有一条会话也可能在那之前就没空间。Qwen4 和 ERNIE 在估算不足时会在启动时警告。要给生成的 token 和其它活跃槽留出空间。降低上下文上限，或释放显存。更大的 `--kv-pool` 下限会预先 reserves 空间，代价是专家缓存容量。

每个请求结束时有一条 `done` 行：

```
[server] s1 done  pp=96/89c 0.1s  tg=1720 119.6t/s acc=65% dl=2.9  ttft=0.1s  end=stop  hit=89.7%  pcie=39.3%
```

- `pp=<prompt token>/<缓存数>c`：速率只计新读的 token。
- `acc` 用 `timings.draft_n_accepted` 除以 `timings.draft_n`。两个计数都覆盖每一个完成的 pass，包括 thinking 和 answering。报告的零也计入。若某个 pass 缺了其中任一计数，这一对就不可用。`dl` 给出 solo 与 batch 运行中每个窗口的 token 数。有多个槽时，一个窗口以固定的行数服务每个忙槽，所以槽越满 `dl` 越趋近 1.0。只有在给出过草稿时，日志才显示这两个速率。
- `end`：`stop`、`length`、`cancelled`、`disconnect` 或 `error`。
- `hit` 给出专家缓存命中率，`pcie` 给出经 PCIe 读取的被路由专家份额。日志和请求历史都按跨 pass 的合计来算每个比率，缺了必需的计数就省略它。

### 请求计时字段

API 的 `timings` 对象和对应的 `done` 行值是请求级的墙上时钟合计，不是单个窗口的 CUDA 计时。`prompt_ms` 覆盖 prompt 读取；`decode_ms` 覆盖 prompt 建立之后的解码，包括主机时间、以及属于该请求的解码窗口或引擎 pass 之间的空隙。一个在 solo 和 batch 执行之间移动的请求会累加适用于它的那些部分，所以请把这些字段和其它请求级测量做对比。需要每窗口或面向 kernel 的速率时，用引擎日志或 `basalt-bench` 的窗口指标。

引擎报告解码窗口时，`timings.decode_windows` 计数它们，`timings.decode_window_tokens` 计数那些 pass 产出的输出 token。后者除以前者，就是舍入前服务器日志里的 `dl`。这些计数包含 prompt-lookup 窗口，且与草稿接受无关。

引擎报告它的净读取时间时，`timings.read_ms` 是从引擎的 RESUME 到该次读取结束、剔去会话恢复时间的 prompt 读取，按该请求的引擎运行累加；`timings.read_per_second` 计它每秒新读的 token。不报告读取时间的引擎把两者都省掉。

引擎自己的 `basalt ...` 行写到 `~/.cache/basalt/<id>/engine.log`，每个模型文件一个文件夹（`<id>` 是从文件取的 16 位十六进制）；启动时 `[server] engine log: PATH` 给出它的路径。达到 10 MiB 的日志在下次启动时移到 `engine.log.1`。每行以服务器收到它的本地时间开头，`MM-DD HH:MM:SS`。内存准入关闭时，引擎以 warn 级别说一次，给出空闲内存、它需要的量和关闭的是哪一层；重新打开时再说一次，附上拒绝次数。统计页和 `/metrics`（`basalt_conversation_parking_refused_total`） 给出自启动以来的计数，而 `basalt_conversation_parking_decisions_total{decision=...}` 指明是哪个闸门挡下了每次 park，用引擎自己 `CONV` 行打印的措辞。`/metrics` 还给出页锁：`basalt_conversation_cache_locked_bytes` 是该层当前锁住的量，`basalt_conversation_cache_lock_skipped_bytes_total` 是自启动以来被上限或 OS 留在未锁状态的量 —— 锁被拒的 park 仍然 park 了，只是取回更慢。引擎因 fault 或未处理异常死掉时，会写一行 `basalt crash: error: ...`（fault、它所处的阶段），服务器的 warning 引用它并附上退出状态。该文件夹还放着会话缓存。没有东西从模型文件里解包：服务器从它的 section 读分词器，引擎和 `basalt-vision` 就地读里面的 vision projector。

## 统计页

服务器的地址提供一个页面。它的数字作为一个合并快照经 `/api/state/stream` 送来，每秒一次，并在观察到请求、队列或模型状态变化时（每 100 ms 检查一次）送来；一个共享 publisher 服务所有客户端，没有 per-client 快照队列，重连的客户端收到它最新的快照。这是一个合并视图，不是跨全部引擎和路由器状态的事务；`/metrics`、`/slots` 和 `/api/logs` 仍是给外部客户端的 JSON 端点。每个 SSE 端点最多允许八个并发客户端。Logs 标签从 `/api/logs/stream` 收实时控制台行，从它最后的游标重连，并报告服务器重启或有行从有界缓冲区丢失。两个日志端点在配置了 API key 时都要求它；页面把它放在 Authorization header 里。chat、Salty、Benchmark、Share card 和 Requests 页在[web 控制台](console.md)。页面顶部总是显示：

- Decode 和 prefill：实时速率配一张 60 秒图；空闲时，是上一个请求的 decode 和上一次至少 512 新 token 的 prompt 读取（缓存的后续请求没有有意义的读取速率）。生成期间，decode 数字是最后 2 秒的 token、按每个生成中的请求求和，header 用窗口和作用域标注它；日志的 `live` 行设计上就不同：它的 per-slot 速率是各请求从第一个 token 起的均值。decode 数字的 tooltip 有最佳 decode 和会话缓存；prefill 数字的有上一个 prompt、它的前缀缓存命中，以及最佳 prefill（服务器还没有时，是列出的最快那次读取）。
- Experts：上一个请求的专家查找在哪里被服务（显存、对等卡、CPU 和内存、SSD），以一张合计为 100% 的图例呈现（SSD 是该请求被路由的查找中、其专家必须从文件读出的份额，每次读计一次；之后对那份内存副本的查找计为 CPU 和内存），以及一张从每一层均匀采样 640 个专家的地图（`experts_map`）：它的颜色是专家现在住在哪儿，它的亮度是 decode 最近多久查找它一次，一圈余烬色的边表示上一秒有查找落在 GPU 之外。稠密模型按字节显示它的权重。SSD 上有专家时，标题变成琥珀色。
- 没有模型加载时，是一片自行缓慢流动的 basalt 柱状场（每秒 8 帧，标签页隐藏时暂停，reduced motion 下为一张静帧）。

它下面是各标签（数字键按顺序，`L` 是日志，或地址里写 `#tab=req|stats|slots|hw|logs`）：

- Requests：队列（每个等待请求的 API、prompt token 数和等待）以及最近的请求，每行一条：时间、id、模型（多个加载时）和槽（多槽时）、端点、时长、prompt token、来自缓存的份额、prefill 速率、首 token 时间、输出 token 和速率，以及有草稿器或被路由专家时的起草情况和专家在哪里被服务。
- Stats：每请求 token、上一个请求、服务器启动以来的最佳、会话缓存（`conversation`：`parked`、`bytes`、`evictions`、`refused`、`restored`、`restored_ms`）以及合计（`totals`），含开始计时的时间。保存的合计可以跨先前的运行。
- Slots：每个槽一张卡，显示它当前的请求，空闲槽则显示它上一个，还有它的上下文和它的起草情况；超过四个槽时为紧凑行。在 `gpu-mode pool` 下，它们上面还有每个副本一行，给出它的 GPU、实时状态、忙碌槽数和 decode 速率。没有模型加载时卡片仍留着，只是空的。
- Hardware：每张卡的负载、功耗、温度、显存和 PCIe 流量，以及 CPU、内存、磁盘读、显存中的专家、驱动和运行时长。
- Logs：控制台行，全部或只有 warning。引擎很长的缓存行显示为短版（`cache: restored 187k tokens in 912 ms`）；日志和 `/api/logs` 保留原始行。页脚总是显示最新一行，以及请求和 token 合计。

引擎自己的数字，服务器在引擎就绪后用 `STATS` 去要：

- `/metrics` 的 `experts_map`：`total` 个专家，以及每个被采样的专家的 `tier`（0 显存、1 对等卡、2 内存、3 文件）、`routed`（每秒 decode 查找，无运行时为 0）和 `recent`（它的查找，每秒按 0.85 衰减）。
- `/slots` 每槽：运行中请求的 `started`（epoch 秒）、`path`（端点）和 `prompt_ms`（读取时间）；对它当前或上一个请求还有 `accept_pos`（按草稿位置分的接受数对给出数）和 `accept_hist`（每个解码窗口的 token 数，60 秒内每秒一个样本）；对有被路由专家的模型还有 `hit`：它各窗口的查找按 `vram`、`peer`（总线副本或另一张卡）和 `cpu` 分，附 `lookups_s`、`peer_s` 和 `ram_s` 每秒值。多个槽共享的一个批处理窗口为其中每一个计它的查找；槽要穿过 `gpu-mode split` 各阶段的模型不计 per-slot。
- `/metrics` 的 `history.gpus[]`：每卡一条，序列为 `util`、`power`、`temp`、`mem_used`、`pcie_rx_mb` 和 `pcie_tx_mb`，60 个样本各 1 秒。
- `/metrics` 的 `engine`：`commit`（该构建的），以及 `expert_slots`，即每张卡现在持有的专家数（睡眠时更少）。
- `/metrics` 的 `hardware`：每卡的 `sm_clock` 和 `mem_clock`（MHz）、`throttle`（是什么压着时钟，无则为空）、`expert_slots` 和 `h2d_gbps`（启动测到的主机到设备链路；Flash-Next 会测，别的模型省掉）；`cpu_ccd`（每组共享 L3 缓存的核心的负载）、`ram_parts`（仅 Linux）和 `disk_hist`（读取速率的最后 60 秒）。在 `ram_parts` 里，`experts`（留在内存的专家权重）和 `other` 加总为 `ram_used`。单独的 `page_cache` 读数可能包含 OS 计为可用的内存。
- Flash-Next 对等卡的 `hardware.gpus[].peer_slots` 报告上一个请求边界上的 allocated、mapped、in-flight 和 loaned 专家槽。一次逐出仍可能处于 mapped，一次 refill 也可能在自己的 mapping 发布前就拥有一个槽。`unaccounted` 从分配中减去 mapped 与 transferring 槽的并集，再减去 loaned 槽。累计的 `skipped_refills` 计数覆盖 primary-to-peer 重新指派期间的拒绝，并随引擎重置。
- **Prometheus：** `GET /metrics` 在 `Accept` 要 `text/plain` 或 `application/openmetrics-text` 时，或带 `?format=prometheus` 时，返回 Prometheus 文本曝光格式（`text/plain; version=0.0.4`）；否则是 JSON，统计页因此不变。每个指标都命名为 `basalt_*`（请求、token、延迟直方图、草稿接受的整体和 per-position、按层的专家查找、会话缓存、引擎状态、GPU/显存部分和内存部分）；为别的引擎名字做的仪表盘可以用 Prometheus relabeling。[为服务器定容量的指标](metrics.md)列出了队列时间、KV 拒绝、抢占、KV 填充和高水标指标，并给出拿上下文对并发定容量的现成查询。

header 的词在恰好一个请求运行时读作 `Thinking`、`Answering` 或 `Tool call`（`live.phase`）。会话缓存的数字来自引擎的 `conversation cache:` 行，并在引擎卸载、睡眠或重启时清除；park 时不打印任何行的模型（DeepSeek）在它第一次恢复之后才显示这些数字，且没有 evictions。

## 页面单独占一个端口：`--web-port`

`--web-port N` 把页面放在一个自己的监听器上（`--web-host`，默认 `127.0.0.1`），于是 API 可以被发布（一条隧道、`--host 0.0.0.0`）而页面留在这台 PC 上。页面的端口服务页面本身、`/web/*`、字体、`/api-monitor`、`/status`、页面的数据（`/api/state/stream`、`/api/logs`、`/api/monitor`、chat 的 docs 路由）以及模型控制（`/load`、`/unload`、`/sleep`、`/wake`、`/v1/load`、`/v1/unload`、`/models/load`、`/models/unload`、`/v1/vram`、`/v1/trace`、`/v1/cache/clear`、`/api/pricing`、`/api/totals-reset`）。`--port` 服务其余一切：`/v1/*`、Anthropic 路径、Kobold、分词器路由、`/metrics`、`/props`、`/slots`。各自对对方的路由回答 404；`/health` 和 `/api/health` 两边都答。`--api-key` 在两个端口上都起同样作用：页面没有它也能加载，它的数据需要它。chat、Salty 和 Benchmark 用浏览器打开页面时那个 host 去调 `--port`（当 `--host` 是不同于 `--web-host` 的另一个地址时，就用 `--host`），而 API 端口通过 CORS 放页面进来，不需要 `--cors-origin`。`--open` 打开页面的端口。端口被占用会中止启动并点出它的参数，`--web-port` 等于 `--port`、以及没有 `--web-port` 却给了 `--web-host`，同样会中止。

## 停放的会话占住它们的内存

`--conversation-cache-mib` 用来停放会话的那一层是普通主机内存，而放着不管的话，OS 会在机器需要空间的那一刻把它压缩去换出：常驻的专家副本通过驱动做了页锁，检查点池为它的设备副本做了页锁，所以停放的 K/V 是这里唯一一块大主机区域，reclaim 可以自由拿走它。在一台 59 GiB 的机器上，一边服务一条 220k token 的聊天、一边放着 24 GiB 的常驻专家副本，引擎自己 10.64 GiB 里有 8.63 GiB 在 swap 中，而且是停放的 K/V；每次会话切换都带来几秒钟 0.45-0.81 GiB/s 的主缺页（峰值 212k 页/s），内存压力最高到 `full` 33%，旁边的音频守护进程也在缺页。默认情况下，停放的 K/V 在保持停放期间被页锁，上限是该层自身的大小减去内存预算不肯挤出的部分，而锁在那条会话被恢复、逐出或清除的那一刻就放开，所以锁住的总量跟着停放的集合走。OS 拒绝的一段（`RLIMIT_MEMLOCK`，或内存已在别处被 commit）就仍然保持 pageable：会话照样 park，只是取回更慢，而 park 行会在它 park 的字节数旁边点出该层页锁的总量。代价是明确的：reclaim 转到模型的 page cache，于是一次冷 prefill 要多等一会儿磁盘。用 `--conversation-cache-page-lock off` 可以让停放的 K/V 保持 pageable，同时不关掉内存缓存。

## 磁盘上的会话：`--conversation-cache-disk-mib`

为 0 时关闭。有预算时，至少 8,192 token 的会话在离开内存、离开一个会话、或退出时，被写到模型缓存文件夹里的 `conversations`。每条被保存会话的所有检查点都留在磁盘上直到被逐出。文件绑定到它们所用的模型和设置，并按 hash 校验；坏文件被删除。该文件夹受预算封顶（最近最少用的先走），而一次写入总在该卷上留下 4 GiB 空闲。重启之后，以某个已存会话开头的 prompt 会把它读回。要睡觉的模型先写它的会话。

磁盘预算和写队列各有独立的限制。`--conversation-cache-disk-queue-mib`（默认 4096）封顶所有排队快照（含正在写的那个）占的内存。一整个快照必须放得进队列，也放得进守卫之上的空闲内存。writer 在写完后释放那份内存。举例，一百万个 int8 KV 的 Qwen4-35B-A3B token 大约 12 GiB。16384 MiB 的队列在内存和磁盘空间都够时，能放一个这样的快照。这个限制不预留内存。

零关闭排队。受支持的会话在内存压力下仍可按下面所述直接写。要关掉磁盘缓存，设 `--conversation-cache-disk-mib 0`。查日志看是哪个限制挡住了保存。

Qwen3.8-Flash-Next 会把空闲内存准入不了、或镜像大于内存层整个预算永远装不下的会话，从一个会话每次几 MiB 地写到磁盘层；而一个空闲内存整读不下的，它把 K/V 从文件直接送进会话：两者都不需要为整条会话准备内存，只需要写缓冲或运行状态（一层 split 照旧复制整个镜像）。`--conversation-cache-park-mode` 选路线：`auto`（默认）就是上面那两种情况，`stream` 对磁盘层肯收的每次 park 都走它，于是内存层只留 streaming 装不下的，`image` 无论内存能装多少都走整镜像路线。这样的写不在 writer 队列里持镜像，所以上面队列的上限对它不适用；预算适用。为某请求做出的这样的写的各片段之间，批处理槽会解码（它的 park，或一条为腾空间而离开显存的空闲会话），除非它的某一层正读在它们窗口写的位置上（没有批起草的服务器上草稿层的 K/V）；每个槽都要等一个为它自己的窗口或为请求之间做出的写，也要等写之前腾出的空间。镜像被内存准入的会话会被捕获，由磁盘层的 writer 线程写它。当连写缓冲或运行状态都不在内存守卫下限之上空闲时，先腾空间：为下一次 park 留的 K/V 被丢掉，排队的镜像被写出去，停在内存里的会话离开它，停得最久的先走，直到有空间。其中至多一条在这一步被写到磁盘；其余的只在磁盘层已经持有它们时才离开。仍找不到空间的一步被拒绝。

## 睡眠：`--idle-sleep`

在给定的秒数没有请求之后，引擎释放它的显存（驱动把 GPU 状态移到主机内存）。进程和它的专家内存副本留下（稠密模型没有可以先交回的缓存：驱动移走它全部 GPU 状态，两张卡时是两张）。下一个请求在几秒内唤醒它。仅 Linux。当 GPU 状态放不进空闲内存、且要留 8 GiB 富余时，服务器保持清醒。`--idle-unload` 改为结束进程。同时加载多个模型时，各自按自己的空闲时间睡或卸载。

对于必须在内存满时也要释放显存的桌面，把两个定时器都设上。例如 `--idle-sleep 300 --idle-unload 600` 会在连续空闲五分钟时尝试睡、十分钟时卸载，即使睡成功了也一样。一次内存拒绝让 unload 定时器继续跑。卸载之后，下一个请求从存储重新加载这个包。内存里的会话可能丢失。

有多个模型时，[`--model-cache-mib`](configuration/models.md#parking-models-in-ram) 以同样方式把路由器换走的那个模型留在内存里睡着，于是它的下一轮是唤醒它而不是加载它。

### 外部 GPU 所有权：`POST /sleep` 和 `POST /wake`

发送一个空 JSON 对象（`{}`）来 hold 住每个已加载的模型（下面说的带模型名的则只睡一个），带 `Content-Type: application/json` 和配置好的 API key。这些控制和 `/load` 一样用 same-origin/trusted-origin 检查。`/sleep` 通过和空闲睡眠相同的 Linux driver suspend 路径给当前模型打检查点，并停掉它的 vision sidecar。`200 {"status": "asleep"}` 确认两者都已释放它们的显存。它的进程、内存和会话都留着。重复的 sleep/wake 调用是幂等的。

被拒的控制保持它的状态和码（`409 busy`、`501 unsupported`、`503 no ram` 或 `503 not loaded`），并加一个 `reason`。`no ram` 还返回 `ram_free_mib`（空闲主机内存）、`state_mib`（要 hold 的 GPU 状态）和 `keep_mib`（要留空的内存）。`/wake` 只在路由器忙时给 reason；`not loaded` 没有。

显式 sleep 之后，推理、自动模型换入和 `/load` 都返回 `503`，直到 `/wake` 成功。仅空闲睡眠则继续在下一个请求时唤醒。外部 GPU 所有者必须等到 sleep 的 `200` 才能拿走卡，并在唤醒前释放卡。`/wake` 在回复 `200 {"status": "awake"}` 之前恢复模型、它的专家缓存和它的 sidecar。如果进程已结束，它可以重新加载；失败的 wake 保留外部所有权 hold。配置了多个模型时，这个 hold 覆盖路由器，而 wake 回到被显式 sleep 的那个模型。带[多个同时加载的模型](configuration/models.md#several-models-loaded-at-once)时，`/sleep` 和 `/wake` 覆盖每个已加载的模型。

### 单个模型：带 `{"model": NAME}` 的 `POST /sleep` 和 `POST /wake`

指名一个模型就只睡或只醒它，照 `--idle-sleep` 的做法：它的显存被释放，它的进程、内存和会话留着，它的下一个请求唤醒它。没有 hold：别的模型继续服务，推理、换入和 `/load` 照常。一个 pooled 模型的每个副本都睡或醒。路由器在那个模型的请求之间运行它，绝不在换入、卸载、加载或另一次 sleep 期间。回答就是上面那些：`200` 带 `asleep` 或 `awake`，模型有请求在跑或排队时（或别的模型在换入或卸载时）`409 busy`，它的引擎不能睡时 `501 unsupported`，模型没加载时 `503 not loaded`（wake 不加载它；停在内存里的模型通过 `/v1/load` 或它的下一个请求醒来），名字没有模型应答时 `404`。Console 的模型菜单发的就是这些。

`409 {"status": "busy"}` 意味着有请求或转换在进行中；等它结束后重试。`501` 意味着 suspend 不受支持；`503` 意味着内存不足、模型未加载，或引擎操作失败。两者都不确认释放。丢掉的 HTTP 响应让所有权变得不确定：在用卡之前重试同一个控制。`/v1/status` 报告 `external_sleep`，并在 hold 期间禁用 `auto_load`。卸载、空闲卸载和 shutdown 丢弃一个被外部 suspend 的进程，而不恢复它的 GPU 状态；卸载之后只有显式 wake 才允许再加载它。这些路由不运行任何外部命令。

## 停止：`POST /shutdown`

发送一个空 JSON 对象（`{}`），带 `Content-Type: application/json` 和配置好的 API key。这些控制和 `/load` 一样用 same-origin/trusted-origin 检查。`200 {"status": "stopping"}` 确认请求，随后服务器走 Ctrl+C 自己的退出路径：路由器停下，每个引擎收到它的 QUIT 并被 join，进程以 `[server] stopped` 结束 —— 和控制台 Ctrl+C 或 SIGTERM 产生的优雅停止相同，所以没有引擎比服务器活得久。非空 body 是 `400`。和 `/sleep` 不同，这结束进程：显存、内存和监听 socket 都随之而去。没有配置 API key 时，`/shutdown` 只应答回环客户端（来自本机的请求，带回环 `Host` 且没有转发 header）：能从别处访问这个端口的客户端结束不了服务器。web 控制台的 `...` 菜单提供同一个控制，名为 **Stop server**，后面跟一次确认点击；页面随后显示一个已停止的画面。

## 借出显存：`POST /v1/vram`

带 `--vram-elastic` 时，`POST /v1/vram` 带 `{"reserve_mib": N}` 调整专家缓存以留下 N MiB 空闲（`null`：启动时的预留）。一次调整需要请求之间的间隙。空闲时它立刻生效并回答 `200` 带新数字。有请求在跑时它被排队并回答 `202 {"status": "pending"}`：它在运行中的请求结束后生效，而这期间到达的请求等它，所以稳定流量挡不住它。后来的 POST 替换掉排队的（`"replaced": true`）。畸形的 body 是 `400`。模型睡眠期间，预留被保留并在 wake 时应用（`200 {"status": "asleep"}`），未加载时同样。`GET /v1/status` 显示 `vram.pending`（排队中的预留，或 `null`）、`vram.applied` 和 `vram.error`（引擎拒绝了排队的那个）。带[多个同时加载的模型](configuration/models.md#several-models-loaded-at-once)时，每个已加载的模型都应用这个预留，回答在 `models` 里列出每一个。

## 飞行记录器：`POST /v1/trace`

带 `--trace-ring` 时，引擎把最后几秒的 trace 事件留在内存里。`POST /v1/trace` 带一个 JSON body（`{}`；和其它控制路由一样需要 `Content-Type: application/json`，否则 `415`）要求一次 dump，并回答 `200 {"path": FILE}`：那个 JSON 文件在 [ui.perfetto.dev](https://ui.perfetto.dev) 打开。

```bash
curl -X POST -H 'Content-Type: application/json' -d '{}' http://127.0.0.1:8080/v1/trace
```

这个 dump 在请求解码期间也有效；它不需要请求之间的间隙。拒绝回答 `409` 带原因（没有 `--trace-ring` 时记录器是关的，或还有 dump 正在写），引擎问不到时 `503`，它没及时应答时 `504`。`basalt serve --debug` 为每个模型打开记录器；`--trace-dir` 指定 dump 去哪，`--trace-gap-ms` 让一次长的解码间隙自行 dump 它（[diagnostics](configuration/diagnostics.md)）。

## 清空会话缓存：`POST /v1/cache/clear`

[会话缓存](configuration/index.md#conversation-cache)把停放的会话留在内存里（`--conversation-cache-mib`），并在带 `--conversation-cache-dir` 时留在磁盘上（`--conversation-cache-disk-mib`），于是一条回来的聊天不必再读它的 prompt。`POST /v1/cache/clear` 带一个 JSON body（`{}`、`Content-Type: application/json`）清空每个已加载模型的两层，而不停引擎，并回答合计和每个模型的数字：

```bash
curl -X POST -H 'Content-Type: application/json' -d '{}' http://127.0.0.1:8080/v1/cache/clear
# {"status": "ok", "conversations": 3, "ram_mib": 120, "disk_conversations": 2, "disk_mib": 900, "models": [...]}
```

路上不往磁盘写东西。引擎在请求之间清空缓存，所以在途的请求不受影响、先跑完（各槽解码时在两个批处理窗口之间）：这个调用等它。一条离开缓存的会话，由本来要续上它的那一轮重读。缓存没持有的部分留着：某个槽自己的会话，为它的下一轮留在显存里，以及活会话的检查点。同一个 `--conversation-cache-dir` 里属于别的设置的文件也留着。同一模型的多个服务器可以共享该文件夹：每一个都续上别的存在那里的。`409` 表示模型未加载或在睡、或没有缓存；`503` 表示引擎问不到；`504` 表示它没及时应答（随后它轮到那条命令时会清）。

## 内存下限

Basalt 拒绝会让机器没有内存的设置，也从不缩小你要的量：

- 低于 256 的 `--vram-reserve-mib` 在 Windows 和 WSL2 上被抬到 256（Linux 上 128），启动日志会说明：空闲显存太少会让驱动为显存分页。
- `--ram-reserve-mib`（默认 2048）是给系统其余部分留空的内存。在 Linux 上，整个预留适用于主机内存和共享的祖先 cgroup。只有进程自己可见的 cgroup 把它的预留封顶在 2048 MiB。引擎先分配它的主机缓冲，或事后页锁它们时 hold 住它们的内存；专家层随后拿走空闲内存减去预留、再减去驱动为它们 pin 的页所做的记账（启动日志里的 `RAM floor ...`）。Flash-Next 的副本在预留之外还留 2 GiB，给引擎在读完空闲内存之后取用的主机内存（CUDA graphs、第一个请求），所以空闲内存稳定在守卫之上，而不是正好在守卫上。在 Windows 上，超出 pin 配额的 top-up 作为普通内存被锁、并经 CUDA staging 复制，所以 top-up 也留下那个配额，外加 load-check 看门狗的 1 GiB 下限，再加上预留；别的平台只保留计划里的预留。当部分专家留在文件里时，各层还给它们借以被读的 OS 文件缓存留下一个下限：一个 prompt chunk 的文件读，加上那些专家的两层的份额，至少 4 GiB，且绝不超过专家所缺的内存。在小预留旁边闲置的程序可能被换出。
- 服务期间，内存守卫 hold 住预留：低于它，它把会话 park 到磁盘或丢掉。一个请求最多等 30 秒等内存回来；若整个等待期间它一直低，后来的请求就不再等待，直到它回到预留之上。运行中的请求只在内存临界时才带错误停下（空闲低于 1 GiB，或更小时为预留的一半，或内存压力下低于预留：Linux 上按 `/proc/pressure/memory` 看在内存上停滞的任务；Windows 没有这种读数，改为连续 10 秒低于预留）。这个停止点出自引擎就绪以来是什么长了：别的程序，或引擎自己的内存（那就调低 `--resident-budget-gib`）。`--ram-reserve-mib 0` 关掉守卫。
- 加载期间，被服务的启动在空闲内存少于 1 GiB、或少于更小的 `--ram-reserve-mib` 时停下；`0` 也关掉这个检查，于是一次耗尽内存的加载可能让机器 swap 或在某次分配上失败。在 Windows 上，同样的检查和守卫盯的是 commit charge（[platforms](platforms.md#windows-limitations)）。
- SSD 上的专家给一次警告，对所有模型相同：`N experts on SSD (X GiB) · free X GiB RAM`。控制台重复它，统计页加一个 SSD 层并把它的 Experts 标题变成琥珀色。
- 磁盘层把它的下限定在预留之上一 GiB。
- 会留下少于该下限的 `--resident-budget-gib` 被拒绝，并给出最大的安全值。
- 自动的内存副本在专家旁边给自适应 swap 的空位留出空间，所以它们不需要自己的设置。一个显式的 `--resident-budget-gib`，若在这些空位自身大小的范围内就着内存空间，会为它们交回最冷的专家：一个无处可去的被逐出专家根本不被逐出，而该层什么都不搬。
- 在 Windows 和 WSL2 上，页锁的内存副本按机器肯 pin 的量来规划，而不只是空闲内存：自动副本（没有 `--resident-budget-gib`）还把它的整个 arena（专家、自适应 swap 的空位、以及 prompt 路径的 lend region）封顶在机器总内存的 45%。当这个上限装得下整套专家集合和那些空位时，lend region 留在上限剩下的部分里，且只在单卡上（带 `--gpu-mode peer` 或别的卡的专家时，complement 和那些空位单独被 pin 在上限之下，没有 lend region）；否则最热的专家被保留到上限，其余从 mapped 的文件读，就没有 lend region。启动日志点出这个界（`page-locked complement bounded to ... GiB`）。显式的 `--resident-budget-gib` 不被那个屋顶压低；它仍受预留之上的空闲内存限制。

## Vision：`--vision`

`--vision off | dynamic | cpu | <GPU 编号>`（配置：模型条目里或顶层 `engine` 里的 `"vision"`；不在 `server` 里）。编码器是 Basalt 自己的，所有模式给出逐位相同的 embedding。它们全都就地从模型文件的 `vision/mmproj` section 读 projector。文本仍可能在模式之间不同：sidecar 的显存开销缩小专家缓存，而专家跑在 GPU 还是 CPU 上会移动 logits 的最后几位，所以一个贪心答案可能在若干 token 后分叉（`dynamic` 用不同的缓存大小做同样的事）。

| 模式 | 编码器跑在 | 显存开销 | 新图延迟 |
| --- | --- | --- | --- |
| `off` | 无 | 无 | |
| GPU 编号 | 那张卡上的 sidecar `bin/basalt-vision` | 它专家缓存的一份切片 | GPU 编码 |
| `dynamic` | 引擎内部，在主 GPU 上 | 静止时无（一些 pinned 内存） | GPU 编码 |
| `cpu` | CPU 上的 sidecar | 无 | 慢得多 |

`--vision-exe PATH`（配置：模型条目里的 `"vision-exe"`）指名 GPU 编号或 `cpu` 模式的 sidecar 可执行文件；默认是引擎二进制旁边的 `basalt-vision`（带引擎的后缀，Windows 上 `.exe`）。

`dynamic` 每张图借走缓存最后的槽位，之后再填回，所以缓存事后是相同的。在层 split（`gpu-mode split`）上它借主卡的槽，后面的卡保留自己的缓存；于是图片的行走 split prompt 路径。Hy4-flash 只用 `dynamic` 读图：它主卡的专家槽为这次请求的图片交回去，并在 prompt 之后照例填满。Gemma 4 只用 `dynamic` 读图，用它缓存旁边留空的地方。Mistral 5 Nano 只用 `dynamic` 读图，用它编码图片时借出的专家副本。Muse Glimmer 1.5 30B 只用 `dynamic` 读图和视频：塔的权重留在页锁内存里，一个请求的图片占用 prompt 路径的缓冲和它缓存旁边留空的地方。一个请求可以指名哪些图片：[image sources](configuration/image-sources.md)。图片不能放在系统 prompt 里。

## 视频

开了图片输入后，Qwen4-35B-A3B、Qwen3.8-Flash-Next、Qwen3.8-27B 和 Muse Glimmer 1.5 30B 读视频（DeepSeek、Hy4-flash、Inkling 2 Mini、ERNIE-5.5-Flash、Gemma 4 和 Mistral 5 Nano 不读）。用户消息指名视频的方式和指名图片一样，来自同样的[sources](configuration/image-sources.md)：

| API | Part |
| --- | --- |
| OpenAI chat | `{"type": "video_url", "video_url": {"url": "..."}}`；llama.cpp 的 `{"type": "input_video", "input_video": {"url": "..."}}` |
| Responses | `{"type": "input_video", "video_url": "..."}` |
| Anthropic | `{"type": "video", "source": {"type": "base64", "media_type": "video/mp4", "data": "..."}}`，或一个 `url` source |

帧按模型自己的 processor 采样：每秒 2 帧，4 到 768，均匀间隔。一个 part 可以设 `fps`（最多 60）和 `max_frames`（4 到 768）。所有帧缩放到一个尺寸，让整段视频放得进 `video-max-tokens`（默认是模型自己的视频预算，Qwen4-35B-A3B 为 12,288 图片 token，其余 8192），而每一对帧作为一张图读，并把时间写进 prompt。Muse Glimmer 读视频照 Meta 的 vLLM port：每秒 2 帧（最多 600），每帧缩放到最多 256 个 56 像素的 cell，而一对帧的 patch 中每 2 x 2 的方块取平均（该发布的视频压缩比为 4），所以一对最多 256 token；`video-max-tokens` 对它不适用。音频和旋转 metadata 不读：手机的竖拍片段会横着到。

解码用机器上的 FFmpeg 6、7、8 或 9（[platforms](platforms.md#ffmpeg-for-video)）。启动时服务器打印 `video  on, FFmpeg 8 (...)`，或 `video  off` 带原因，之后视频就以那个原因被拒。视频可以 1 GiB，装在一个容纳整段视频的容器里（MP4/MOV、Matroska/WebM、AVI、MPEG-PS/TS、Ogg、FLV、WMV、MXF、裸 H.264/HEVC/AV1 及类似的）；播放列表、manifest 和脚本被拒。

Qwen3.8-Flash-Next 的帧用 NVDEC 在编码器的 GPU 上解码（H.264、HEVC、AV1、VP9 以及 FFmpeg 的 NVDEC 收下的更老编码）；NVDEC 拒绝的流在 CPU 上解码，像素相同。Qwen3.8-27B 的帧总在 CPU 上解码。带 `dynamic` 时，专家缓存在没有回复运行时把解码所需的内存借给 NVDEC；有回复在跑时视频在 CPU 上解码，而回复继续跑直到帧被编码。对同一段视频的另一个问题，无论在同一条聊天还是新的一条，都从已经读过的视频开始。