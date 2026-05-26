---
name: lingxi-mail
description: 复用本机 `网易灵犀办公.app` 当前登录态管理企业邮箱。适用于查文件夹、看收件箱、按主题/发件人筛最近邮件、查看邮件头信息、直接读取正文。优先走 `tools/lingxi_mail.py`，避免重新登录。
---

# Lingxi Mail

当用户提到这些意图时，直接用这个 skill：

- “查一下灵犀邮箱”
- “看看收件箱最近邮件”
- “找找某个主题/某个发件人的邮件”
- “灵犀邮箱接上了吗”

## 工作方式

复用本机 `网易灵犀办公.app` 的本地登录态：

- Cookie: `~/Library/Application Support/sirius-desktop/Partitions/sirius/Cookies`
- 日志: `~/Library/Application Support/sirius-desktop/logs/*.log`
- CLI: `python tools/lingxi_mail.py`

## 常用命令

```bash
python tools/lingxi_mail.py status
python tools/lingxi_mail.py folders
python tools/lingxi_mail.py list --limit 10
python tools/lingxi_mail.py list --query CASETiFY --limit 20
python tools/lingxi_mail.py show ABcAxgCqKVAGeHDux5Vltqpt
python tools/lingxi_mail.py body ABcAxgCqKVAGeHDux5Vltqpt --max-chars 4000
python tools/lingxi_mail.py mark ABcAxgCqKVAGeHDux5Vltqpt --read
python tools/lingxi_mail.py mark ABcAxgCqKVAGeHDux5Vltqpt --unread
python tools/lingxi_mail.py move ABcAxgCqKVAGeHDux5Vltqpt --folder-id 4
python tools/lingxi_mail.py delete ABcAxgCqKVAGeHDux5Vltqpt
python tools/lingxi_mail.py delete ABcAxgCqKVAGeHDux5Vltqpt --hard
python tools/lingxi_mail.py send --to you@example.com --subject "测试" --body "hello"
python tools/lingxi_mail.py send --to you@example.com --subject "测试草稿" --body "hello" --draft
python tools/lingxi_mail.py reply ABcAxgCqKVAGeHDux5Vltqpt --body "收到"
python tools/lingxi_mail.py reply ABcAxgCqKVAGeHDux5Vltqpt --body "收到" --draft
python tools/lingxi_mail.py attachments --limit 20
python tools/lingxi_mail.py attachments --message-id AC2AeQC-KbImCetDOMd9Q4qU
python tools/lingxi_mail.py cached AC2AeQC-KbImCetDOMd9Q4qU
python tools/lingxi_mail.py export-cached AC2AeQC-KbImCetDOMd9Q4qU workspace/lingxi-export
python tools/lingxi_mail.py eml AC2AeQC-KbImCetDOMd9Q4qU --max-chars 4000
python tools/lingxi_mail.py list --json
```

## 边界

- 当前版本已打通：文件夹、邮件列表、邮件头信息、直接读取正文、标记已读/未读、移动、删除、发新邮件、回复、附件记录查询、本地缓存附件定位、本地缓存附件导出、已缓存 `.eml` 解析。
- 发信/回复这版先支持基础正文和收件人；附件、转发、定时发送还没补。
- 这套能力依赖本机灵犀客户端保持登录；若用户退出登录，先让用户重新登录客户端。
