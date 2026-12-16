# Agice Edge 提交规范

标题采用 `type(scope): 简短中文说明`。类型与范围使用小写英文，标题独占一行。每次提交聚焦一件事。

| 类型 | 适用范围 |
| --- | --- |
| chore | 仓库初始化、模板和日常维护 |
| feat、fix | 新功能、缺陷修复 |
| docs、refactor | 文档、重构 |
| test、build、ci | 测试、构建、持续集成 |
| perf、revert | 性能优化、回退 |

范围用 repo、readme、docs、config、scripts、tools、build、ci 或具体模块名。涉及设备行为、协议格式、停止语义、会话元数据、退出码、实测流程或关键验证结果时，正文需写明核心改动、原因或影响、测试配置和结果。分段之间空一行，同一组列表保持紧凑。

仅在确有关联任务时写 `Refs: #编号`。确认提交应关闭对应 Issue 时才使用 `Closes: #编号`。

仓库提供 `.gitmessage`，可用 `git config --local commit.template .gitmessage` 启用。多行消息可通过 `git commit -F <文件路径>` 提交。
