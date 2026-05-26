# Privacy Notice

## What This Tool Does

这个工具通过复用本机已登录的 `网易灵犀办公.app` 会话来读写企业邮箱。
它不是 OAuth 集成，也不会自己弹登录页。

## Local Data It Reads

脚本默认会读取这些本地数据：

- `~/Library/Application Support/sirius-desktop/Partitions/sirius/Cookies`
- `~/Library/Application Support/sirius-desktop/logs/*.log`
- `~/Library/Application Support/sirius-desktop/download`

这些数据可能包含：

- 登录态 Cookie
- 账户标识
- sid 和接口调用痕迹
- 邮件正文缓存
- 附件缓存

## Network Requests

脚本会向网易灵犀/企业邮箱相关接口发请求，例如：

- `mailh.qiye.163.com`
- `lingxi.office.163.com`

请求可能包含：

- 当前登录态 Cookie
- 邮件 ID、文件夹 ID
- 发信/回复正文
- 已读、移动、删除等操作参数

## What This Repository Does Not Intend To Collect

这个仓库本身不包含任何主动遥测、统计上报或第三方分析代码。

默认设计目标是：

- 不额外收集你的邮箱数据
- 不把本地邮件内容上传到维护者控制的服务器
- 不持久化超出灵犀客户端本来就已存在的本地数据

## Your Responsibilities

使用前你应该自己确认：

- 当前机器是你信任的机器
- 灵犀客户端当前登录的是正确账号
- 你理解 `send`、`reply`、`move`、`delete` 会真实修改邮箱状态
- 你不会把包含真实邮箱、真实 message id、真实业务内容的示例直接公开发布

## Publishing And Sharing

如果你基于这个仓库再发布二次封装：

- README、SKILL、脚本注释、测试命令都要先脱敏
- 不要公开真实 Cookie、真实 sid、真实邮件 ID、真实联系人邮箱
- 不要把本地日志或缓存目录直接上传到公开仓库
