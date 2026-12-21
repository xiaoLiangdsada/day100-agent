# 训练中心与目标助手

## 从提问到周复盘

1. 在 App 的「训练」页创建健身目标。选择全身均衡、上肢、下肢或核心，指定徒手、哑铃或长弹力带、每周 2 或 3 次和训练姿势。现有普通目标继续按任务展示。用户先核对阶段和首周清单，确认后才开始。
2. 进入「AI 助手」，发送“我今天训练到哪里了？”表格中每个动作有目标、实绩、组数和状态。下一项指向尚未完成的第一组。可以追问“这个动作怎么做？”“上次深蹲做了多少次？”“明天练什么？”“最近一周训练怎么样？”。
3. 选择动作名查看分解图、中文要点、注意事项和相关视频。点「继续训练」查看目标与计时器。计时是参考，结束时仍需手动提交实际次数或秒数。交替动作按两侧合计，哑铃负重按单只公斤数填写。最后一组填写全程实际分钟数。
4. 记录过的组会同步到「今天」、「训练」和最新回答下方。历史回答保留当时的快照。填写有误可在当天打卡前撤销最后一组，提前结束则保留实绩，剩余项目标为跳过。组数完成按记录条数计算，即使实际次数低于目标也按原值展示。
5. 打卡时自动带入组数和实际时长，可以补充困难、体感和次日时间。恢复日可以勾选同时完成当天的恢复任务。训练记录可以查近 7、30、100 天。周复盘展示完成次数、实记组数、吃力组数和实际投入。明确提出“帮我调整未来一周的计划，每天改为 15 分钟”时可查看提案与差异。确认后才替换未来未开始的任务。

## 计划和执行

- 百日路线图分为入门、节奏、稳定和复盘。只细化接下来的七天。每周从目标开始日计数，2 次安排在第 1、4 天，3 次安排在第 1、3、5 天。其余为恢复日。A、B 两组动作按周和训练日轮换。训练需要稳固墙面，选择只做站姿会移除地面动作。
- 单次模板预算为 10 至 24 分钟。低于 10 分钟仅安排恢复记录，0 分钟留空。额度遵守目标、工作日或周末偏好、次日打卡可用时间、已批准的上限。首次计划和以后的行动均按数据库中匹配的上架模板选择上架动作，模型不能写入动作 ID、组数或视频地址。
- 近七天实记两组以上（含两组）感觉吃力时，复盘会建议减量。填充空白日期或重排未来行动时采用至多两个主练动作、每个一组的轻量模板。已经生效的行动只有在用户批准调整后才能替换。模板是一般运动习惯示例，未做个体医学或体能评估。
- 同一任务以 revision 做并发校验，按当前动作和下一组号校验顺序。nonce 相同且内容相同的正常重试不会重复记组。服务端从登录身份寻找今天的有效任务，不能给未来日期、其他账号、旧版本或已经结束的任务添加组。训练结束后再打卡。跳过某天不自动将负荷叠加到次日。

## 无 Key 和模型接入

默认 LLM_PROVIDER=mock。系统实际读取当前用户和目标的计划、阶段、周目标、每日行动、打卡和训练组，使用规则解释进度和推荐下一项。界面持续标明运行模式。自由对话、复杂语义分析和开放式建议需接入模型。演示用户仅允许 Mock。

模型模式在本地未提交的 .env 内填写 LLM_PROVIDER=openai、LLM_BASE_URL、LLM_MODEL、LLM_API_KEY。使用兼容 Chat Completions 且支持 JSON 对象的服务，重新创建后端和 Celery 服务，使用普通账号发起新对话。切换前先完成原模式下的审批。配置后会向所选服务传输回答所需的用户目标、偏好、对话、训练及打卡摘要等信息，请先评估数据处理范围和费用。

```sh
docker compose up -d --force-recreate backend celery-worker celery-beat
```

Select 根据问题和同目标最近三轮对话返回结构化意图。ReadPlan 绑定已认证的账号和目标调用只读工具。Assistant 使用当前计划、真实执行和记忆生成文字。动作表、下一项、链接、改计划的审批入口都由服务端提供。用户问到疼痛或不适时建议停止，隐藏动作推荐。测试用替身校验了模型请求中的表格事实和对话上下文，未使用付费凭证。

## 演示数据和素材

已有 Mock 演示账号时运行以下命令，可增加一个单独的体验目标和三组样例。该命令不会更新其他目标，重复执行保留原样。演示日期随当地日历变化，次日可能是恢复日。

```sh
docker compose exec -T backend python -m app.seed_training
```

管理员可以编辑动作、调整模板顺序和替换下架动作，见[内容管理](content.md)。动作库和常规助手查询使用当前上架版本。训练记录读取用户确认时的快照，已下架动作仍能在原计划中打开。App 的「训练 → 教程」显示已发布文章。

初始动作库提供 36 个动作，68 张内置 WebP 来自 [Open Exercise Illustrations 固定版本](https://github.com/hitmanrepo/open-exercise-illustrations/tree/2786aefa4b36a08faeca8114e0d1eb0af3ef6732)，许可为 [CC0 1.0](../frontend/app/public/movements/LICENSE.txt)。上游说明为 AI 生成、未经专业教练或医务人员审阅，手位和姿态等可能存在误差。中文动作提示单独编写。请以合格专业人士的指导为准，疼痛或不适时停止。

内置图片随前端发布。管理员上传的图片由当前环境的数据库保存。执行 `python scripts/sync_exercises.py` 可按 [素材清单](../backend/app/fitness/frames.json) 核对 Git blob 哈希并恢复缺失或不一致的文件。只下载清单内图片。

以下链接为旧版资料出处。当前 App 的任务、助手与动作详情改为站内播放器和图解，私有课程与审核限制见[动态教学文档](lessons.md)。

旧版视频链接前往 [NHS 力量练习视频](https://www.nhs.uk/live-well/exercise/strength-and-resistance/) 或 [NHS 动作示范](https://www.nhs.uk/live-well/exercise/strength-and-flex-exercise-plan-how-to-videos/)，图文入口包括 [力量练习](https://www.nhs.uk/live-well/exercise/strength-exercises/) 和 [运动后拉伸](https://www.nhs.uk/live-well/exercise/how-to-stretch-after-exercising/)。另有 Mayo Clinic 的单项示范，包括 [徒手深蹲](https://www.mayoclinic.org/healthy-lifestyle/fitness/multimedia/squat/vid-20084663)、[跪姿俯卧撑](https://www.mayoclinic.org/healthy-lifestyle/fitness/multimedia/modified-pushup/vid-20084674)、[哑铃弯举](https://www.mayoclinic.org/healthy-lifestyle/fitness/multimedia/biceps-curl/vid-20084675)、[弹力带弯举](https://www.mayoclinic.org/healthy-lifestyle/fitness/multimedia/biceps-curl/vid-20084666) 和 [哑铃划船](https://www.mayoclinic.org/healthy-lifestyle/fitness/multimedia/bent-over-row/vid-20084680)。臀桥、鸟狗式和跪姿平板支撑有 [核心训练图文](https://www.mayoclinic.org/healthy-lifestyle/fitness/in-depth/core-strength/art-20546851)。视频需联网、为英文，部分按部位或主题匹配。这些网站的原视频不在本项目托管范围。
