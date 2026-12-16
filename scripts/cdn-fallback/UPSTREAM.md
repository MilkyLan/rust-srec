# Rust-Srec 维护版上游适配手册

本手册覆盖 MilkyLan/rust-srec 的累计功能。已验证基线为 [rust-srec-v0.9.1](https://github.com/hua0512/rust-srec/releases/tag/rust-srec-v0.9.1)，提交 `8c644f876529ee0d541d5ec2018c36b3e06469a3`。当前补丁涉及 127 个上游文件。升级后请更新基线、行为差异和验证记录。

**维护入口为 [apply.sh](apply.sh) 和 [patches](patches/)。** 仓库根目录的源码来自较早的上游版本，直接修改它不会进入镜像。脚本按编号检查九个补丁，再统一应用到上游源码和索引。每个文件只归属一个补丁，跨功能的文件按主要用途归类。构建时需要整套补丁，不能按编号独立开关功能。

| 补丁 | 主要内容 |
| --- | --- |
| 01-douyin-cdn | 抖音提取和 CDN 检测 |
| 02-session-cdn | 会话、录制和 CDN 历史 |
| 03-browser-title | 浏览器标题 |
| 04-ass-burnin | 弹幕压制 |
| 05-execute-category | 自定义执行和任务池 |
| 06-baidupcs | 百度网盘上传和清理 |
| 07-biliup | B 站投稿、账号和共享后端接口 |
| 08-frontend | 其余前端界面、构建步骤和双语更新日志 |
| 09-build | 后端镜像及 Cargo 并行构建入口 |

[frontend/build.sh](frontend/build.sh) 在前端镜像内执行 Lingui 提取、合并 [中文增量](frontend/zh-CN.po)、编译和 Vite 构建。路由树由 Vite 插件生成。无需维护两种语言的完整目录和编译产物。新增中文翻译时从提取结果复制对应条目，保留上下文。原文、标识不匹配或译文为空时构建停止。

## 1. 构建和分支

- 本地 `origin` 指向 `hua0512/rust-srec`，用于读取上游。`fork` 指向 `MilkyLan/rust-srec`，维护分支为 `fork/main`。换机器后先用 `git remote -v` 核对。
- [CDN fallback](../../.github/workflows/cdn-fallback.yml) 读取上游 GitHub Releases，排除草稿和预发布，按版本号选最高的 `rust-srec-vX.Y.Z`。检出对应标签后比对根目录 `Cargo.toml` 的工作区版本，再依次检查补丁、应用补丁、检查空白和运行回归测试。工作流没有锁定本手册的基线。
- `main` 或 `codex/cdn-fallback` 上对工作流及 `scripts/cdn-fallback/**` 的推送会触发检查，目录内只修改文档也会触发。手动运行可指定分支。只有 `main` 会发布镜像。`codex/cdn-latest` 不在自动触发名单内。
- 每天 UTC 03:23（北京时间 11:23）巡检。只有定时运行且前后端的版本标签都与各自的 `latest` 摘要一致时才跳过。推送和手动运行会重建同版本镜像。
- 构建目标为 `linux/amd64`。确认上游提交后，回归测试、后端镜像和前端镜像由独立任务并行执行。构建任务使用各自的 BuildKit 缓存，按摘要暂存镜像。版本标签为 `X.Y.Z-cdn-fallback`。测试和两个构建均成功后更新并核对两组 `latest` 和版本标签的摘要。前端构建参数 `VITE_UI_BUILD` 使用相同版本标识。
- [deploy-docs.yml](../../.github/workflows/deploy-docs.yml) 跳过 fork 的自动 Pages 部署，保留手动入口。[.gitattributes](.gitattributes) 允许补丁上下文空行保留前导空格，应用后的源码仍须通过 `git diff --check`。维护仓库根目录的早期双语更新日志仅作历史记录，镜像对应的更新日志随补丁维护。

### 本地并行构建

在已应用补丁的上游根目录执行以下命令。脚本按当前 CPU 亲和性和容器 CPU 配额计算 Cargo 的并行任务数及 Release 代码生成单元数，启用 ThinLTO。Docker 依赖层和应用层使用同一脚本。直接执行原生 `cargo build` 仍会采用上游配置。

```bash
sh rust-srec/scripts/cargo-parallel.sh build --locked --release --features tls-native-fallback -p rust-srec --bin rust-srec
```

同时构建两个镜像时可以并行启动两个独立的 Docker 构建，并分别核对退出状态。Actions 三个任务各自检出同一标签，校验提交并应用同一套补丁。测试失败或任一构建失败时不会更新版本标签和 latest。发布多个标签时若网络中断，仍需核对四个摘要。

## 2. 累计修改和升级检查点

以下路径相对于已应用补丁的上游源码。Rust 内部包位于 `rust-srec/crates/`，前端路径相对于 `rust-srec/frontend/src/`。

### 抖音线路选择、重试和通配符

- `srec-recorder/src/downloader/stream_selector.rs` 负责匹配和排序。抖音偏好和黑名单只检查拉流主机名，忽略大小写，避免路径、签名参数误命中。其他平台优先使用 CDN 字段，缺失时使用完整 URL。普通黑名单规则匹配子串，含 `*` 时匹配整个目标，每个星号匹配零个或多个字符，其他字符按字面处理。保留上游画质排序，偏好画质缺失本身不触发回退。
- `srec-recorder/src/monitor/detector.rs` 先正常提取一次。抖音仍在直播、允许录制、没有合格的非黑名单候选时，每隔 10 秒重新提取，最多 **额外 5 次**。提前发现合格线路立即结束。最后一次才允许从当次满足其他约束的黑名单候选中选择。下播、不可录制、鉴权失败和限流等情况按对应状态或错误处理。其他平台保持严格黑名单。
- 升级时同时检查内置提取和 Streamlink，保留上游 SDK 参数解析、原画归一化及以 bps 表示的码率。历史提交 `11a5a354` 已撤回早期的画质选择改动，不要从旧补丁重新引入。

### 录制会话 CDN 历史

1. `crates/platforms/src/extractor/platforms/douyin/{models,request,streams,builder}.rs` 处理传统 FLV/HLS、SDK 主备、多画面及其他协议地址。`crates/platforms/src/media.rs` 和 `media/media_info.rs` 传递额外域名。历史范围包括没被选中的候选，不能把所有备用地址都变成实际录制候选。
2. 检测器汇总去重后的主机名。首次检查保存域名，重试使用 `try1：域名` 至 `try5：域名`。同一域名可在不同轮次出现。仅存域名和轮次，避免写入带签名的完整地址。
3. `srec-recorder/src/recorder/` 下的 `prober.rs`、`ports.rs`、`fsm/{probe,attempt}.rs` 和 `store` 负责新会话写入及重连合并。`srec-sqlite/src/models/session.rs` 与 `repositories/session*.rs` 负责读写，事务写入还涉及 `repositories/session_tx/writes.rs`。检查初次开播、同场重连、重复候选及会话删除。
4. `srec-api/src/api/{models,queries/sessions,routes/sessions}.rs` 和前端 `api/schemas/session.ts` 传递 `cdn_hosts`。`components/sessions/session-card.tsx` 的 **CDN** 弹窗显示记录，直播中打开时查询详情。没有记录的旧会话显示空列表。升级要同时检查列表、详情、前端以及服务和维护任务的会话测试数据。

### SQLite 兼容和回滚

- `srec-sqlite/src/cdn_schema.rs` 和 `lib.rs` 负责启动顺序。先运行 `adopt_legacy_hosts`，再执行上游迁移，随后 `ensure_table` 确保独立表存在。`session_cdn_hosts` 的主键为 `(session_id, host)`，外键随 `live_sessions` 删除级联清理。
- 旧维护版使用过 `20261121120000`、`20261207120001` 两个版本号，前者与上游通知代理迁移冲突。只有版本号、成功状态和旧 SQL 的完整校验和都符合时，才在同一事务中移除旧维护版记录、迁移 `live_sessions.cdn_hosts` 的 JSON 字符串并删除旧列。校验和见 `adopt_legacy_hosts`。不要按版本号直接删除迁移记录或改写已发布的 SQL。
- 适配上游重建 `live_sessions` 的迁移时，用数据库副本确认级联删除没有清空历史。覆盖空库、上游库、两种旧维护版库、重复启动及通知代理迁移。开发版可能有正式版未包含的迁移，切换前先比对 `_sqlx_migrations`。
- 部署前保存一致的 SQLite 备份、Compose 配置和两张旧镜像的摘要。可在停写后备份或使用 SQLite 在线备份。回滚时检查数据库与旧程序的兼容性，尤其是新任务类型还在排队的情况。恢复旧备份会丢失备份之后的写入。

### 浏览器标签页标题

`lib/browser-title.ts`、`routes/__root.tsx`、`components/config/appearance/browser-title-settings-card.tsx`、`routes/_authed/_dashboard/config/theme.lazy.tsx` 提供 **外观与语言** 中的标题设置。按站点使用 `localStorage` 的 `rust-srec:browser-title`，去除首尾空白，最多保留 120 个 UTF-16 码元。清空后恢复 `Rust-Srec`。检查刷新、当前页更新、同源多标签同步及不同域名隔离。

### ASS 弹幕压制

- `srec-processors/src/processors/ass_burnin.rs` 和 `processors.rs` 负责参数、探测、文件命名与输出。`srec-pipeline/src/manager/preview.rs` 负责预览。前端同步检查 `components/pipeline/` 下的 `presets/processor-schemas.ts`、`presets/processors/{registry.ts,ass-burnin-config-form.tsx}`、`preset-summary.ts`、`pipeline-outcome.ts` 和 `workflows/flow-editor/file-flow.ts`。
- `rate_control` 为 `quality` 时保留旧画质逻辑，旧配置缺省此模式。`fixed` 要求填写 `video_bitrate`。`source` 对每个视频使用 `FFPROBE_PATH` 或 `ffprobe`，读取首个视频流 `v:0` 的 `stream=bit_rate`，换算成 kbps 后取与 `max_bitrate_kbps` 的较小值。探测超时 15 秒或读不到有效值时记录警告并使用上限。后两种模式不自动添加 CRF。手填 `output_options` 仍会追加。
- **已知限制**　FLV 声明码率可能高于实际平均值，目前没有按 `videosize` 或逐包统计修正。上限限制目标平均码率，不能保证峰值和输出文件大小。画质模式仍可能传递旧的码率字段。
- `srec-sqlite/src/lib.rs` 在迁移后只更新 `preset-default-ass-burnin` 中使用默认或显式 libx264、没有 `rate_control` 且没有非空手填码率的对象配置。写入跟随源、21000 kbps、13 个编码线程、`superfast`、MP4、空后缀及原视频和 ASS 透传。保留字体目录等其他字段。已有模式的配置再次启动不会覆盖。新建或重置表单也采用新默认值。
- 输出格式支持 MP4、MKV、FLV 和跟随输入。旧配置缺少后缀时沿用 `_burnin`。后缀留空且扩展名相同（忽略大小写）时自动加 `_burnin` 保护原文件。检查预览和实际输出一致，确认下游拿到原输入及新文件。

### 自定义执行按分类调度

| 预设分类 | 保存的任务类型 | 使用的并发额度 |
| --- | --- | --- |
| 上传 `upload` | `execute_upload` | Upload |
| 文件操作 `file_ops`、清理 `cleanup` | `execute_io` | I/O |
| 其他、未分类、普通内联命令 | `execute` 或旧别名 `command` | CPU |

- `srec-pipeline/src/manager/dag.rs` 在解析命名预设时确定任务类型，把结果保存在本次工作流里。仅处理 `execute` 和 `command`。改分类影响新建运行，重试和恢复沿用原分配。旧队列中的普通命令继续用 CPU。无需新增数据库列。
- `srec-processors/src/processors/execute.rs` 共用命令执行逻辑，`srec-pipeline/src/manager.rs` 按三个池注册实例，保持相同超时。每种任务只允许一个池领取。`dag_scheduler/creation.rs` 中的 `runs_without_inputs` 需要覆盖全部别名，否则删除、移动后没有输出的通知脚本会被跳过。
- 处理器目录仍只展示一个 **运行命令**，新增任务类型作为别名。前端 `components/pipeline/constants.tsx` 解析别名，`presets/editor/preset-meta-fields.tsx` 按分类显示并发额度。检查任务详情、预设筛选、工作流验证、无输入执行、自动及手动重试、重启恢复和内置处理器不受分类影响。

### 百度网盘循环清理

- `srec-sqlite/src/lib.rs` 在迁移后用 `INSERT OR IGNORE` 添加 `preset-default-baidupcs-cleanup`。保留同名预设、用户编辑及现有上传配置。该步骤属于**清理**，使用上传并发额度，可在上一步无输出时执行。默认透传本地输入，关闭透传也不会删除本地文件。
- 每次触发读取一次指定目录。若希望每场运行一次，可放在整场录制结束阶段。跨阶段不会自动等待所有排队的上传。如需严格等待指定上传成功，将其设为同一工作流中的上游依赖。上传路径应采用 `/rust-srec/{streamer}/%Y-%m-%d` 等按日分目录的格式。按月目录不参与清理。
- 上传与清理都使用 BaiduPCS-Go 默认配置，容器内为 `/app/config/BaiduPCS-Go/pcs_config.json`。应用内同一实例的任务串行执行，切换前持有独占锁，执行 `su UID` 后用 `who` 校验，再降级为读锁保护执行过程。不能仅根据退出码判断切换成功。每次删除前再次确认 UID。
- `srec-processors/src/processors/baidupcs/cleanup.rs` 仅处理 `/rust-srec/` 下至少一层子目录内的直接日期子目录。识别有效的 `YYYY-MM-DD` 和 `YYYYMMDD`，同日两种格式只计一天。按日期从早到晚清理，默认保留最近 7 个录制日，单次最多删除 3 个录制日。每次重试重新计算。默认仅预览。关闭预览后会整目录删除，目录内其他文件也会被移除。
- **投稿及备份** 的默认行、分组、未分组主播通过原有齿轮弹窗编辑 `backup_path`。后端从同一份数据库快照读取账号和路径，组内只查分组，未入组只查个人。路径为空时查无成员的默认行，再回退到各自预设。默认路径不批量写入个人配置。上传使用原预设的时间基准，路径覆盖任务输出目录。
- 自定义路径的循环清理只接受 `/rust-srec/` 下末级为 `%Y%m%d` 或 `%Y-%m-%d` 的模板，分组或默认路径可用独占一级目录的 `{streamer}` 或 `{streamer_id}`。没有占位符时，需有一级目录名与当前分组名或同组有效主播名完全一致，不匹配根目录和日期层。个人路径可用固定目录。共享目录串行清理，保留天数按目录内的录制日计算。路径校验失败时记录警告，按透传设置成功结束，不执行网盘命令。账号、列表或删除回执异常仍然报错。升级时运行 `cargo test --locked -p srec-processors -p srec-pipeline --lib -- baidupcs netdisk backup_group`。
- 清理任务先读取路径设置并校验远端目录，再探测账号和调用 BaiduPCS-Go。无输入或未安装工具时也必须拒绝清理根目录。
- 升级时核对 BaiduPCS-Go 的 `who`、`ls -name` 和 `rm` 输出，特别是中文表头、总数、退出码为零的失败响应和删除回执。检查 `srec-pipeline` 的处理器注册、无输入执行、工作流预览和上传统计排除规则。上传与清理在同一实例内共享串行执行限制，其他服务器和外部工具不受该限制。前端应同步检查账号选择、路径、预览日志和下游文件流。

### B 站投稿

- 在 `src/lib/menu-list.ts` 将投稿及备份、操作预设和处理任务提升为一级菜单。网址仍在 `/pipeline/` 下，升级时同步核对 `src/components/layout/site-header.tsx` 的面包屑和侧边栏高亮。分组列表和主播列表由 `src/components/pipeline/presets/processors/biliup-tables.tsx` 渲染，复用同一份表单数据。点击分组成员单元格即可关联直播间，操作列可编辑组内投稿设置。主播列表通过项目的 Select 组件直接选择所属分组和投稿账号。未入组时用操作列设置合集、分区、标题、标签、水印和免打扰，和分组共用设置面板。入组后个人设置暂停生效且无法单独修改，退组后恢复，底部统一保存。回归测试包括 `menu-list.test.ts` 和 `biliup-groups.test.tsx`。

- 在上传分类中编辑 **上传 (哔哩哔哩)** 或复制预设。在投稿及备份的 B站账号页通过弹窗扫码登录、直接导入本地 Cookie 文件或扫描 config 目录。表格行内可检查登录。后端 Dockerfile 将 biliup-cli 1.3.8 安装到 `/usr/local/bin/biliup`，升级时核对各架构 SHA-256 和 upload、append 的参数。非容器环境需将 biliup 加入 PATH。自动封面还需支持 drawtext 和 librsvg 的 FFmpeg、ffprobe 和中文字体，启用上传限速需要 trickle。容器中填写容器内路径。
- 本地文件入口接受小于 2 MB 的 biliup JSON，需要完整的 Cookie、访问令牌及刷新令牌。确认后通过已登录的会话提交，服务端校验 UID 和昵称后写入平台账号。关闭弹窗清除选择。请通过 HTTPS 或可信的本地连接传输登录凭证。
- `BILIUP_CONFIG_DIR=/app/config` 指定扫描目录。点击扫描后，只检查根目录中小于 2 MB 的普通 JSON 文件，跳过子目录、符号链接和无效凭证。打开列表或执行任务不会自动导入文件。扫描结果显示文件名与 UID，已有账号标注为更新登录凭证。
- 点击确认后，后端重新核对文件内容指纹和 UID，调用 B 站获取实际昵称并校验登录状态。校验通过才写入平台账号。确认更新同一 UID 会替换共享的登录凭证和账号名称，保留启用状态、代理及录制关联。扫码重新登录保留已有平台标签。导入后原文件不动，可自行移走。老版本放在 `config/biliup` 的文件要移到 `config` 根目录才会被扫描，已入库账号无需迁移。
- `srec-pipeline/src/biliup/accounts.rs` 通过录制服务共用的 CredentialProfileRepository 读写 `credential_profiles`。只列出启用且有完整 Cookie 和双令牌的 B 站账号，同一 UID 只显示最近更新的可用记录。旧表 `bili_accounts` 的空路径表示已导入，空路径加空名称表示仅隐藏投稿入口，扫码可恢复。移除不影响录制。每次执行 biliup 前生成 BiliTV 临时 JSON，退出后按原生版本检查回写刷新结果，再清理文件。升级需核对 CLI 的 LoginInfo、TokenInfo、刷新文件行为和平台账号更新通知。
- 更新上游时检查 `srec-sqlite/src/models/job_preset.rs` 的 `VALID_PROCESSORS` 同时包含 `baidupcs_cleanup` 和 `biliup`。内置预设由 SQL 写入，只有走创建和更新 API 才会触发此项校验。运行 `cargo test --locked -p rust-srec --test e2e -- job_presets_resolve_by_exact_name_and_validate_their_writes` 覆盖这两种预设的新增及更新。
- **投稿及备份** 共用主播与分组。百度网盘页从默认配置读取账号名、UID 和当前账号标记。新增登录合并到共享配置，保留全局上传参数。旧表 `baidu_backup_accounts` 只用于把已记住的登录记录从目录键迁移到 `baidupcs:uid:<UID>`。旧独立目录不会自动合并或删除，未出现在默认配置中的账号需重新登录。
- `srec-pipeline/src/biliup/backup.rs` 以录制会话和主播 ID 解析 `backup_account`。组内使用组设置，未入组使用个人设置。未指定时仅允许自动使用唯一账号。升级时核对处理器注册、队列互斥、重试与自动登录、清理预览及实际清理路径。
- 投稿列表以 BV 号分页并聚合录制会话、主播与已完成分 P 数。未获 BV 号的稿件按内部稿件标识分别展示。会话详情保留合集和投稿记录操作。
- 主播和分组可分别设置默认投稿账号和默认备份账号，默认备份路径仍共用。已入组主播使用分组设置。旧数据的两套默认账号初始相同，分开设置后在继承记录的 `defaults:groups` 键中保存分组默认值，允许单独清空。两套设置存入没有成员的专用分组 `@rust-srec/default-accounts/v1`。前端 `biliup-defaults.ts` 将继承的 UID 记录在该行的 `tag` 中，并在同一保存请求内写入实际账号。保留手动选择及离组前的个人配置。网页新建主播后会单独应用默认账号。直接调用后端创建主播需另外保存账号。升级时验证同值显式选择、切换默认、移出分组和并发保存。
- 在 **投稿及备份** 下分别管理账号、主播分组和投稿记录。分组页按名称或直播间地址搜索并多选成员，核对后保存。主播编辑页的分组选择会单独立即保存。将登录 JSON 放入账号目录后重新扫描即可导入。
- 所有投稿步骤按录制主播 ID 在 `srec-pipeline/src/biliup/groups.rs` 查找全局分组。组内可覆盖账号、标题模板、分区、标签、合集、水印和免推送。同一主播只能属于一个组。已入组时只能在分组中设置账号，未入组时可以在主播列表指定已保存的账号。退组后恢复已保存的个人设置。未设置或缺失账号时停止投稿，不从上传步骤继承账号或文件路径。按组按日的稿件标识包含账号 UID、固定组 ID、录制日期和版本，未分组时使用主播 ID。改名不会创建新稿。换账号、调组或切换合并规则前请检查在途任务和已有投稿，停用同一批文件的旧投稿步骤。历史稿件保留原账号 UID 和组名。
- `migrations/20261214183000_bili_upload_groups.sql` 创建 `bili_upload_groups` 和 `bili_upload_group_members`，关联 `job_presets.id` 与 `streamers.id`。旧投稿预设中按名称保存的成员在升级时迁移。重复或缺失的名字保留在未匹配列表，避免误选账号。后续迁移 `20261215100000_global_bili_groups.sql` 保留组 ID，解除预设外键，增加 `bili_streamer_accounts` 保存个人账号。迁移 `20261215110000_bili_streamer_settings.sql` 将个人账号 UID 转入 `bili_streamer_settings`，可按主播保存额外投稿设置，不导入旧文件路径。跨预设同名组追加组 ID，重复归属的主播需手动确认后再投稿。删除预设不影响分组，物理删除主播会解除成员关联并清除其个人设置。升级前备份整个 SQLite 数据库。迁移已应用后不要修改原文件，后续调整使用新迁移，并核对上游的迁移版本和外键。
- 自动模式将 FLV 分到清屏版、MP4 分到弹幕版。若原片和压制结果都是 MP4，请用文件名正则或在各自的工作流分支固定版本。按组按日追加时，用会话开始时间计算日期，默认上海时区。首投使用标题等元数据，追加只指定稿件和传输选项。默认保留本地文件。
- 仅在明确填入基础合集 ID 后管理合集。没有年份后缀的基础合集会改为当年名称，跨年时可创建新合集。按录制日期分节，1 至 8 月每月一节，9 至 10 月和 11 至 12 月各一节。加入后读取章节核对。合集失败在会话概览中单独重试。同一稿件在进程内串行投稿。仅 `done` 分段参与去重，`inflight`、`unknown` 和 `retry` 都可直接重试，也不阻止后续分 P。重试不查询创作中心。工作流配置了步骤重试时由工作流负责，否则按预设次数和间隔重试。取消任务时停止重试。若远端已受理但本地未记录成功，重试可能重复投稿。
- 默认预设 ID 为 `preset-default-upload-biliup`，处理器 `biliup` 使用上传任务池。通用参数保存在 `job_presets.config`，分组在独立表中保存。内联步骤也按全局分组和个人设置覆盖自身的通用参数。`srec-sqlite/src/biliup.sql` 幂等创建 `bili_accounts`、`bili_submissions`、`bili_submission_parts`、`bili_season_tasks`，分别记录账号索引、稿件、分段和合集状态。平台登录凭据随数据库备份，备份文件应限制访问权限。
- `srec-pipeline/src/biliup/store.rs` 只依据内置投稿表去重和追加分 P。切换前停用旧脚本并核对在途任务，避免重复上传或同一天创建多个稿件。旧记录留在数据库中，内置投稿不读取这些记录。
- Linux 后端通过 `srec-pipeline/src/biliup/progress.rs` 将官方 biliup 的标准错误接到 PTY，标准输出单独捕获。容器要有可用的 `/dev/ptmx` 和 `/dev/pts`。无法创建 PTY 或在其他系统上运行时仍可投稿，只显示文件和阶段进度。版本升级需核对 `crates/biliup-cli/src/uploader.rs` 的进度模板、字节单位、上传完成提示和 BV 号输出。
- `ProgressKind::Biliup` 通过任务队列广播，与网盘共用上传面板、速度、预计剩余时间和文件计数。百分比按匹配的视频总字节估算，终端显示值有舍入，服务端确认后才记录成功。前后端接口枚举和上传任务识别规则需同步核对。日志以 `[bili-upload]` 开头，记录会话、首投或追加、脱敏命令、封面、合集与汇总，禁止透传含 Cookie、令牌或代理密码的原始响应。
- 在 Linux 运行 `cargo test --locked -p srec-pipeline --lib -- biliup progress_flows_while`。测试用相同版本的 indicatif 输出终端进度，同时覆盖首投、追加、去重、失败与取消。前端运行 `pnpm test upload-status-indicator.test.tsx uploads.test.ts`。
- 升级核对 `srec-api/src/api/routes/biliup.rs` 权限、平台扫码响应、biliup 返回的 BVID 和创作中心合集接口。前端入口包括 `routes/_authed/_dashboard/pipeline/biliup.lazy.tsx`、`components/pipeline/biliup-groups.tsx`、`components/pipeline/presets/processors/biliup-config-form.tsx` 和 `components/sessions/biliup-history.tsx`。运行 `cargo test --locked -p srec-pipeline --lib biliup` 和 `cargo test --locked -p srec-sqlite --lib`。在设置了 COVER_FONT 和 COVER_VIDEO 绝对路径的环境执行前一条命令并追加 `-- --include-ignored`，可用真实 FFmpeg 测试两种封面。模拟命令测试不向 B 站提交视频。

## 3. 适配新版上游

在维护仓库根目录用 Bash 执行。将标签改为待适配版本，核对提交和工作区版本。

```bash
repo=$(git rev-parse --show-toplevel)
tools="$repo/scripts/cdn-fallback"
tmp=$(mktemp -d)
tag=rust-srec-v0.9.1
git clone --depth 1 --branch "$tag" https://github.com/hua0512/rust-srec.git "$tmp/src"
bash "$tools/apply.sh" "$tmp/src"
git -C "$tmp/src" diff --cached --stat
```

若预检失败，在新的干净临时检出中逐个使用 `git apply --reject`，检查所有拒绝块并解决冲突。核对新上游是否已覆盖相应功能。手工应用时还需复制 `$tools/frontend` 到源码的 `rust-srec/frontend/cdn-fallback`。

在源码中编辑并逐个暂存业务文件。不要暂存构建输入目录、翻译产物和路由树。维护版中文增量直接编辑维护仓库的文件。新文件用可重复的 `--add NN=路径` 指定归属，路径相对上游根目录。生成器只读取已暂存的修改，遇到未分配的文件会报错。

```bash
git -C "$tmp/src" diff --cached --check
python3 "$tools/refresh.py" "$tmp/src" "$tmp/next"
mkdir "$tmp/bundle"
cp -R "$tools/apply.sh" "$tools/frontend" "$tmp/bundle/"
cp -R "$tmp/next" "$tmp/bundle/patches"
git clone "$tmp/src" "$tmp/verify"
bash "$tmp/bundle/apply.sh" "$tmp/verify"
test "$(git -C "$tmp/src" write-tree)" = "$(git -C "$tmp/verify" write-tree)"
cd "$tmp/verify/rust-srec/frontend"
pnpm install --frozen-lockfile
sh cdn-fallback/build.sh
```

### 验证和交付

在 `$tmp/verify` 执行 [工作流](../../.github/workflows/cdn-fallback.yml) 中验证步骤的全部 Cargo 测试。每个过滤器都要实际命中测试。上游改名时同步更新过滤器和通过数量。以下命令用于补充验证，范围按本次变更选择。

```bash
cd "$tmp/verify"
cargo fmt --all -- --check
cargo clippy --locked -p srec-processors -p srec-pipeline --all-targets -- -D warnings
cargo test --locked -p srec-pipeline -p srec-processors -p srec-sqlite --lib
cargo test --locked -p rust-srec --test e2e --features tls-native-fallback -- execute_category the_processor_list_declares a_step_left_without_inputs execute_steps_settle
# 本项需要 ffprobe 以及带 libx264、subtitles 滤镜的 ffmpeg
cargo test --locked -p srec-processors --lib burnin_source_rate_produces_mp4_and_keeps_paired_inputs -- --ignored
cd rust-srec/frontend
corepack pnpm install --frozen-lockfile
corepack pnpm fmt:check
corepack pnpm lint
corepack pnpm typecheck
corepack pnpm test --maxWorkers=1 biliup-groups.test.tsx browser-title.test.tsx preset-editors.test.tsx job-progress.test.ts pipeline-outcome.test.ts file-flow.test.ts
```

验收通过后再替换维护仓库中的补丁。只更新本次相关文件。

```bash
cd "$repo"
cp "$tmp/next/"*.patch "$tools/patches/"
git diff --stat
git diff --check
git status --short --branch
```

合入维护版 `main` 前确认远端提交没有分叉。推送后在 [Actions](https://github.com/MilkyLan/rust-srec/actions/workflows/cdn-fallback.yml) 核对实际选中的上游版本、补丁校验、回归测试、两个镜像和四个标签的摘要。若仅后端构建成功，先检查两张镜像是否来自同一维护版提交，避免混用。记录维护版 SHA、上游 SHA 和两个镜像摘要，按 [部署说明](README.md) 单独安排升级。
