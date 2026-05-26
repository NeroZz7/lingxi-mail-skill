# Lingxi Mail Skill

通过复用本机已登录的 `网易灵犀办公.app` 会话，直接管理企业邮箱。

当前仓库包含两部分：

- `tools/lingxi_mail.py`
- `.claude/skills/lingxi-mail/SKILL.md`

## 能力

- 列文件夹
- 查看最近邮件
- 按关键词筛邮件
- 查看邮件头信息
- 读取邮件正文
- 标记已读/未读
- 移动邮件
- 删除邮件
- 发新邮件
- 回复邮件
- 列附件记录
- 定位和导出本地缓存
- 解析已缓存 `.eml`

## 依赖

- macOS
- 已安装并登录 `网易灵犀办公.app`
- 本地存在灵犀客户端 Cookies 和日志
- Python 3
- `requests`

默认读取这些路径：

- `~/Library/Application Support/sirius-desktop/Partitions/sirius/Cookies`
- `~/Library/Application Support/sirius-desktop/logs`
- `~/Library/Application Support/sirius-desktop/download`

## 快速开始

```bash
python tools/lingxi_mail.py status
python tools/lingxi_mail.py folders
python tools/lingxi_mail.py list --limit 10
python tools/lingxi_mail.py body <message_id>
python tools/lingxi_mail.py mark <message_id> --read
python tools/lingxi_mail.py move <message_id> --folder-id 4
python tools/lingxi_mail.py delete <message_id>
python tools/lingxi_mail.py send --to you@example.com --subject "测试" --body "hello" --draft
python tools/lingxi_mail.py reply <message_id> --body "收到" --draft
```

## 注意

- 这不是官方 API 封装，依赖客户端本地登录态和日志里的 sid。
- 发信/回复当前只支持基础正文和收件人，不含附件。
- 不同灵犀版本如果改了接口字段，脚本可能需要同步调整。
