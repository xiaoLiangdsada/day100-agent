# Day100 动态教学和本机合成

## 使用入口

用真实模型账号打开 AI 助手，点「我的微课 · 创建与播放」。输入学习主题，必要时修改起点、学习偏好与语速，再点「生成图文和视频」。已生成的课从下拉框切换。也可以在每日行动详情、今日任务和最新助手讲解中点「开始学习」。为任务生成时，服务端核对目标、日期、版本和动作归属，并使用当前任务资料。个人问题相关的回答可将主题带到生成表单。只在用户点击生成后入队，打开页面、播放和追问均不会重复发起合成。

课程包含八节。脚本检查通过后即可阅读图文。合成完成后，点击播放按钮加载个人视频，再用原生播放控件播放。切换章节会定位到该段开头。展开完整图文可读旁白和代码。追问携带本人课程、当前章节、播放秒数、章节脚本、能力与对应会话。练习成果仍写回该行动的说明、用时及成果链接，训练按原有组记录保存。

## 实现与边界

- POST /api/v1/teaching 接受主题、目标或任务和动作选择。课程管理代码在 backend/app/teaching，HTTP 边界在 backend/app/api/teaching.py。沿用 agent_runs、Celery、Redis、LLM Gateway 和事件计量。Teaching 的持久状态由 teaching_jobs 管理，区别于对话使用的 LangGraph 检查点。
- 服务端组合当前水平、目标、阶段、步骤、优先级、可用时间、资源、偏好、困难、已完成任务的反馈及检索到的确认记忆。只把已上架资料的摘要作为候选参考。任务没有这些记录时不会补造历史。任务难度依照起点、步骤和验收要求描述，尚无独立难度测验。
- 分镜依次覆盖目标、准备、原理、演示、细节、纠错、练习和验收。通用课由 Teaching 生成结构化内容，LessonCheck 进行独立模型复查。按事实、任务约束、前后一致、结构和安全五项复查。不安全的结果直接阻断，其余问题允许一次自动重写，仍不合格则停止合成。模型复查可能漏错。脚本拒绝可疑外链、敏感信息、危险建议和重复章节。英语初次见面加入校对过的问答对，按起点、练习对象、姓名卡、时间编排。其他知识点缺少可信教材时准确性依赖模型。
- Python 支持装饰器、变量和赋值。内置的两个受控程序在应用容器中的隔离解释器子进程实跑，使用临时目录、最小环境、超时、禁用用户站点与缓存。核对标准输出，装饰器额外断言自由变量和捕获函数。画面使用代码、分步高亮和实跑输出。这里没有执行模型生成的任意代码，也没有开放公共代码沙箱。原理和示例主体由核验代码约束，起点、时间、练习和语速可变。
- 动作课使用 CMS 指定动作的步骤、安全提示、器材、训练部位及对应的连续片段。适用范围限标准俯卧撑、死虫式、臀桥和高脚杯深蹲四个素材键，其他动作保留既有分解图和站内基础微课。合成片包含慢速观察段、字幕和旁白。视频为动作教学草案，画面持续标注待专业复核。没有新增多机位拍摄、错误动作实拍对照、自动姿态判分或计时跟练。动态发布需要动作上架且版本一致、素材有有效授权及专业审核、单课独立通过。AI 自评和开源许可都不能替代专业审核。样片仅供检查合成流程，请勿跟练。
- VideoGateway 使用 Pillow、FFmpeg、MeloTTS 与 eSpeak NG，本地生成 1024 × 576、20 fps、H.264 Main、yuv420p、AAC、faststart MP4。中文与英文按片段合成，语速范围 0.75 至 1.3，首尾和语句间加停顿。使用实际音长安排字幕和章节，属于分镜级同步。生成后完整解码、扫描黑屏与长时间冻结、核对音量、编码、时长、章节和文件大小。没有逐字对齐或自动判断每个发音的准确性。
- GeneratedVideo 保留未来模型接口，未启用文生视频、图生视频或人体动作生成。请求该策略时返回降级说明，改用可用分镜策略。没有购买云端服务。
- GET /teaching、/teaching/{id}、/teaching/{id}/video，POST /teaching/{id}/ask、/feedback、/retry、/cancel 均在 /api/v1 下。视频请求按当前登录主体和审核结果判定，支持 HTTP Range，返回 no-store。App 用 Bearer 凭据 POST /teaching/{id}/playback，取得只对该节课有效的 30 分钟 HttpOnly、SameSite=Strict 播放 Cookie。原生播放器 GET 或 HEAD /auth/media/{id}，每个分段请求均要求签名、课程编号、同一用户的有效登录会话、归属及上架状态同时通过。优先使用不带参数的地址。若原生媒体进程没有携带 Cookie，App 可以在已经验证的播放会话内申请一条只读的临时地址，有效期四分钟，绑定原登录会话、课程和请求来源地址。它不包含登录或刷新令牌，禁止将播放地址记入访问日志或外发。在相同来源地址拿到临时链接的无 Cookie 客户端也能在时限内播放，应按私密链接保护。退出登录、原会话失效、跨账号带入其他 Cookie 或课程下架后会拒绝访问。授权过期后重新点播放。正式服务请使用 HTTPS。Service Worker 不缓存私人课程。
- 管理后台「教学与审核」可看进度、策略、模型、脚本和素材版本、耗时、占用、内容检查、错误举报和反馈。运营角色只看脱敏记录。管理员可复核素材、预览待审动作、调整授权、重新生成和下架。非动作私人课程不提供员工播放权限。下架阻止新的播放请求，已下载至内存的副本无法远程撤回。公共基础素材和私有合成视频分开保存。任意视频文件上传和通用素材剪辑器尚未开放。

## 任务、容量与恢复

生成依次经过 WAITING、ANALYZING、SCRIPT_GENERATING、SCRIPT_VALIDATING、STORYBOARD_GENERATING、MATERIAL_PREPARING、AUDIO_GENERATING、VIDEO_RENDERING、QUALITY_CHECKING、SUCCESS，另有 FAILED 和 CANCELLED。每次更新落库并产生进度事件。App 仅在存在进行中任务时轮询。重复请求按用户、目标、个性化参数、模型及提示版本、内容和素材修订计算摘要，缓存命中时沿用已有任务。当前用户最多三个活动任务，累计至多 120 条生成记录和 512 MiB 视频，单片上限 80 MiB。可用空间少于 512 MiB 时停止合成。达到累计上限后尚需运维清理，未做自动删除历史成片。

脚本、任务内音频和已完成分段可复用。失败时保留检查点，取消按步骤边界响应，完成后移除临时目录。失败和取消的临时目录在两天后由定时任务清理。失联工作流沿用 16 分钟恢复检查。崩溃前没有提交的耗时不计入 active_ms，应同时查看创建和结束时间。此电脑同时运行两套服务，默认每套一个 Celery 执行进程，超过内存阈值的子进程在任务结束后回收。可用 DAY100_WORKER_CONCURRENCY 调整并发。单进程执行长视频时同实例问答会排队。

## 复现环境与素材来源

源码包包含 Dockerfile、锁文件、数据库迁移、44 个基础 MP4 和图解。运行时模型、数据库、密码、签名和用户成片不打进源码。按仓库 README 配置本机模型及部署环境。当前电脑的中文语音包在 .local/feedback/vits-melo-tts-zh_en，Compose 只读挂载至 /opt/melo。迁移到新机器时需另行提供已授权语音包，至少包含 model.onnx、tokens.txt、lexicon.txt。缺少时图文可以先读，安装后重试视频。课程卷 courses 按 Compose 项目独立，与 PostgreSQL 一起备份。切勿删除卷或清空已有数据库。

- 中文语音使用 [MeloTTS 中文模型](https://huggingface.co/myshell-ai/MeloTTS-Chinese) 的 [sherpa-onnx 转换包](https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-melo-tts-zh_en.tar.bz2)，附[原许可](MeloTTS-LICENSE.txt)。英文使用系统安装的 [eSpeak NG](https://github.com/espeak-ng/espeak-ng)。合成示例中的语音为机器配音。
- 连续动作素材来自 [workout-free-videos 固定版本](https://github.com/namnq/workout-free-videos/tree/723c84faac2cb6e09c3d3efda4e2b64753c3bd29)，上游标注 CC0。对应 push-up、dead-bug、bodyweight-glute-bridge 和 dumbbell-goblet-squat。仅使用其素材进行重新编排，未声称上游有教练认证。
- 动作图出自 [Open Exercise Illustrations 固定版本](https://github.com/hitmanrepo/open-exercise-illustrations/tree/2786aefa4b36a08faeca8114e0d1eb0af3ef6732)，附 [CC0 文件](../frontend/app/public/movements/LICENSE.txt)。属于示意图，无法验证所有人体姿态。原始外部链接仅保留为历史资料。
