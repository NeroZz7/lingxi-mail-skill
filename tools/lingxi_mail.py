#!/usr/bin/env python3
import argparse
import email
import html
import json
import os
import platform
import re
import sqlite3
import sys
import warnings
import shutil
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

warnings.filterwarnings(
    "ignore",
    message=r".*urllib3 v2 only supports OpenSSL 1\.1\.1\+.*",
)

import requests


BASE_DIR = Path.home() / "Library/Application Support/sirius-desktop"
COOKIE_DB = BASE_DIR / "Partitions/sirius/Cookies"
LOG_DIR = BASE_DIR / "logs"
DOWNLOAD_DIR = BASE_DIR / "download"
TRASH_FOLDER_ID = 4
XMAILER_EXT = 0


class LingxiMailError(RuntimeError):
    pass


def _load_cookies() -> Dict[str, str]:
    if not COOKIE_DB.exists():
        raise LingxiMailError(f"找不到 Cookie 数据库: {COOKIE_DB}")

    conn = sqlite3.connect(str(COOKIE_DB))
    try:
        rows = conn.execute(
            """
            select name, value
            from cookies
            where host_key in ('.office.163.com', '.qiye.163.com')
            """
        )
        cookies = {name: value for name, value in rows if value}
    finally:
        conn.close()

    required = ["QIYE_SESS", "QIYE_TOKEN", "Coremail", "_deviceId", "bh"]
    missing = [name for name in required if not cookies.get(name)]
    if missing:
        raise LingxiMailError(f"缺少必要 Cookie: {', '.join(missing)}")
    return cookies


def _latest_log_file() -> Path:
    files = sorted(LOG_DIR.glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        raise LingxiMailError(f"找不到日志目录: {LOG_DIR}")
    return files[0]


def _recent_log_files(limit: int = 5) -> List[Path]:
    files = sorted(LOG_DIR.glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        raise LingxiMailError(f"找不到日志目录: {LOG_DIR}")
    return files[:limit]


def _find_latest_sid(log_text: str, func_name: str) -> str:
    pattern = rf"https://mailh\.qiye\.163\.com/js6/s\?func={re.escape(func_name)}&sid=([^&]+)"
    matches = re.findall(pattern, log_text)
    if matches:
        return matches[-1]
    raise LingxiMailError(f"没在日志里找到 sid，对应 func={func_name}")


def _device_meta(log_text: str, cookies: Dict[str, str]) -> Dict[str, str]:
    system_name = (platform.system() or "desktop").lower()
    system_version = platform.mac_ver()[0] or platform.release() or "unknown"
    meta = {
        "_deviceId": cookies["_deviceId"],
        "_device": "desktop",
        "_systemVersion": system_version,
        "_system": system_name,
        "_manufacturer": "generic",
        "_deviceName": "desktop",
        "_appName": "sirius-desktop",
        "_version": "unknown",
    }
    m = re.search(
        r'"_device":"([^"]+)".*?"_systemVersion":"([^"]+)".*?"_deviceName":"([^"]+)".*?"_appName":"([^"]+)".*?"_version":"([^"]+)"',
        log_text,
    )
    if m:
        meta["_device"], meta["_systemVersion"], meta["_deviceName"], meta["_appName"], meta["_version"] = m.groups()
    return meta


class LingxiMailClient:
    def __init__(self) -> None:
        self.cookies = _load_cookies()
        self.log_file = _latest_log_file()
        self.log_text = self.log_file.read_text(encoding="utf-8", errors="ignore")
        self.log_texts = [
            p.read_text(encoding="utf-8", errors="ignore")
            for p in _recent_log_files()
        ]
        self.device_meta = _device_meta(self.log_text, self.cookies)
        self.account = self.cookies["bh"]

    def _call(self, func_name: str, payload: Dict[str, Any], method: str = "post") -> Dict[str, Any]:
        params = {
            "func": func_name,
            "sid": self._resolve_sid(func_name),
            "p": "sirius",
            **self.device_meta,
        }
        headers = {"Accept": "application/json"}
        if method.lower() == "post":
            headers["Content-Type"] = "application/json;charset=UTF-8"
            resp = requests.post(
                "https://mailh.qiye.163.com/js6/s",
                params=params,
                json=payload,
                headers=headers,
                cookies=self.cookies,
                timeout=30,
            )
        else:
            headers["Content-Type"] = "application/x-www-form-urlencoded;charset=UTF-8"
            resp = requests.get(
                "https://mailh.qiye.163.com/js6/s",
                params={**params, **payload},
                headers=headers,
                cookies=self.cookies,
                timeout=30,
            )
        resp.raise_for_status()
        data = resp.json()
        if data.get("code") != "S_OK":
            raise LingxiMailError(json.dumps(data, ensure_ascii=False))
        return data

    def _resolve_sid(self, func_name: str) -> str:
        func_token = func_name.replace(":", "%3A")
        for text in self.log_texts:
            try:
                return _find_latest_sid(text, func_token)
            except LingxiMailError:
                continue
        for fallback in ("mbox%3AlistMessages", "mbox%3AgetAllFolders", "mbox%3AgetFolderStats"):
            for text in self.log_texts:
                try:
                    return _find_latest_sid(text, fallback)
                except LingxiMailError:
                    continue
        raise LingxiMailError(f"没在最近日志里找到可用 sid，对应 func={func_token}")

    def folders(self) -> Dict[str, Any]:
        return self._call("mbox:getAllFolders", {"order": "custom_virtual"})

    def list_messages(self, folder_id: int, start: int, limit: int) -> Dict[str, Any]:
        return self._call(
            "mbox:listMessages",
            {
                "limit": limit,
                "start": start,
                "summaryWindowSize": limit,
                "returnTotal": True,
                "returnTid": True,
                "returnTag": True,
                "returnAttachments": True,
                "order": "date",
                "desc": True,
                "skipLockedFolders": False,
                "filter": {},
                "fid": folder_id,
            },
        )

    def message_info(self, message_ids: Iterable[str]) -> Dict[str, Any]:
        ids = list(message_ids)
        return self._call(
            "mbox:getMessageInfos",
            {
                "limit": len(ids),
                "start": 0,
                "summaryWindowSize": len(ids),
                "returnTotal": True,
                "returnTid": True,
                "returnTag": True,
                "returnAttachments": True,
                "order": "date",
                "desc": True,
                "skipLockedFolders": False,
                "filter": {},
                "ids": ids,
            },
        )

    def list_attachments(self, start: int, limit: int) -> Dict[str, Any]:
        return self._call(
            "mbox:listAttachments",
            {
                "order": "date",
                "desc": True,
                "start": start,
                "limit": limit,
                "returnTotal": True,
                "skipLockedFolders": True,
            },
        )

    def attachment_rows_for_message(self, message_id: str, start: int = 0, limit: int = 200) -> List[Dict[str, Any]]:
        data = self.list_attachments(start=start, limit=limit)
        return [row for row in data.get("var", []) if row.get("id") == message_id]

    def read_message(self, message_id: str, folder_id: int) -> Dict[str, Any]:
        params = {
            "p": "sirius",
            **self.device_meta,
        }
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json;charset=UTF-8",
            "Lingxi-Language": "zh",
            "Origin": "https://lingxi.office.163.com",
            "Referer": "https://lingxi.office.163.com/",
        }
        resp = requests.post(
            "https://lingxi.office.163.com/sirius/mail-plus/api/biz/email/readMessage",
            params=params,
            json={"email": self.account, "mid": message_id, "fid": str(folder_id)},
            headers=headers,
            cookies=self.cookies,
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        if not isinstance(data, dict) or "data" not in data:
            raise LingxiMailError(f"readMessage 返回异常: {json.dumps(data, ensure_ascii=False)}")
        if data.get("success") is False and data.get("code") not in (0, "0", None):
            raise LingxiMailError(json.dumps(data, ensure_ascii=False))
        return data["data"]

    def mark_read(self, message_ids: Iterable[str], read: bool) -> Dict[str, Any]:
        ids = list(message_ids)
        if not ids:
            raise LingxiMailError("至少要传一封邮件 ID")
        return self._call(
            "mbox:updateMessageInfos",
            {
                "ids": ids,
                "attrs": {"flags": {"read": read}},
                "isThread": False,
                "needFilter": False,
            },
        )

    def move_messages(self, message_ids: Iterable[str], folder_id: int) -> Dict[str, Any]:
        ids = list(message_ids)
        if not ids:
            raise LingxiMailError("至少要传一封邮件 ID")
        return self._call(
            "mbox:updateMessageInfos",
            {
                "ids": ids,
                "attrs": {"fid": folder_id},
                "isThread": False,
                "needFilter": False,
            },
        )

    def delete_messages(self, message_ids: Iterable[str], hard: bool = False) -> Dict[str, Any]:
        ids = list(message_ids)
        if not ids:
            raise LingxiMailError("至少要传一封邮件 ID")
        if hard:
            return self._call(
                "mbox:deleteMessages",
                {
                    "ids": ids,
                    "riskHitIntercept": True,
                },
            )
        return self.move_messages(ids, TRASH_FOLDER_ID)

    def _reply_wrapper(self, message: Dict[str, Any]) -> Dict[str, str]:
        from_list = message.get("from") or []
        to_list = message.get("to") or []
        cc_list = message.get("cc") or []
        subject = message.get("subject") or ""
        sent_date = message.get("sentDate") or ""
        start = (
            '<div class="pre-mail-content"><div><blockquote>'
            '<div style="color: #7d8085">原始邮件:</div>'
            '<ul style="color: #7d8085; font-size:12px; padding-left: 20px">'
            f'<li>发件人：{html.escape(", ".join(from_list))}</li>'
            f'<li>日期：{html.escape(sent_date)}</li>'
            f'<li>收件人：{html.escape(", ".join(to_list))}</li>'
            f'<li>抄送：{html.escape(", ".join(cc_list))}</li>'
            f'<li>主题：{html.escape(subject)}</li>'
            "</ul>"
        )
        return {"start": start, "end": "</blockquote></div></div>"}

    def prepare_reply(
        self,
        message_id: str,
        folder_id: int,
        reply_all: bool = False,
        with_attachments: bool = False,
    ) -> Dict[str, Any]:
        message = self.read_message(message_id, folder_id)
        subject = message.get("subject") or ""
        wrapper = self._reply_wrapper(message)
        reply_subject = subject if subject.lower().startswith("re:") else f"Re: {subject}"
        return self._call(
            "mbox:replyMessage",
            {
                "mode": "quote",
                "attrs": {"subject": reply_subject},
                "id": message_id,
                "toAll": reply_all,
                "withAttachments": with_attachments,
                "quoteHTMLStart": wrapper["start"],
                "quoteHTMLEnd": wrapper["end"],
            },
        ).get("var", {})

    def compose_mail(
        self,
        *,
        subject: str,
        to: List[str],
        cc: Optional[List[str]] = None,
        bcc: Optional[List[str]] = None,
        body: str,
        is_html: bool = True,
        draft: bool = False,
        request_read_receipt: bool = False,
        save_sent_copy: bool = True,
        compose_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not draft and not to and not cc and not bcc:
            raise LingxiMailError("发信至少要有一个收件人")
        payload: Dict[str, Any] = {
            "delayTime": 0,
            "returnInfo": True,
            "action": "save" if draft else "deliver",
            "mailTrace": False,
            "attrs": {
                "subject": subject,
                "requestReadReceipt": request_read_receipt,
                "to": to,
                "cc": cc or [],
                "bcc": bcc or [],
                "content": body,
                "attachments": [],
                "cloudattachments": [],
                "account": self.account,
                "isHtml": is_html,
                "saveSentCopy": save_sent_copy,
                "showOneRcpt": False,
                "scheduleDate": None,
            },
            "noticeSenderReceivers": [],
            "riskHitIntercept": not draft,
            "xMailerExt": XMAILER_EXT,
        }
        if compose_id:
            payload["id"] = compose_id
        return self._call("mbox:compose", payload)

    def send_mail(
        self,
        *,
        subject: str,
        to: List[str],
        cc: Optional[List[str]] = None,
        bcc: Optional[List[str]] = None,
        body_text: str,
        draft: bool = False,
        request_read_receipt: bool = False,
    ) -> Dict[str, Any]:
        return self.compose_mail(
            subject=subject,
            to=to,
            cc=cc or [],
            bcc=bcc or [],
            body=_text_to_html(body_text),
            is_html=True,
            draft=draft,
            request_read_receipt=request_read_receipt,
            save_sent_copy=not draft,
        )

    def reply_mail(
        self,
        *,
        message_id: str,
        folder_id: int,
        body_text: str,
        reply_all: bool = False,
        draft: bool = False,
    ) -> Dict[str, Any]:
        prepared = self.prepare_reply(message_id, folder_id, reply_all=reply_all, with_attachments=False)
        quoted = prepared.get("content") or ""
        body_html = _text_to_html(body_text)
        if body_html:
            body_html = f"{body_html}<br><br>"
        return self.compose_mail(
            subject=prepared.get("subject") or "",
            to=list(prepared.get("to") or []),
            cc=list(prepared.get("cc") or []),
            bcc=list(prepared.get("bcc") or []),
            body=f"{body_html}{quoted}" if quoted else body_html,
            is_html=True,
            draft=draft,
            request_read_receipt=bool(prepared.get("requestReadReceipt")),
            save_sent_copy=bool(prepared.get("saveSentCopy", not draft)),
            compose_id=prepared.get("id"),
        )

    def cached_message_dir(self, folder_id: int, message_id: str) -> Path:
        return DOWNLOAD_DIR / self.account / "regular" / str(folder_id) / message_id


def _extract_text_part(msg: email.message.Message, preferred: str) -> Optional[str]:
    for part in msg.walk():
        if part.get_content_type() != preferred:
            continue
        if part.get_filename():
            continue
        payload = part.get_payload(decode=True)
        if payload is None:
            continue
        charset = part.get_content_charset() or "utf-8"
        try:
            return payload.decode(charset, errors="replace")
        except Exception:
            return payload.decode("utf-8", errors="replace")
    return None


def _parse_cached_eml(path: Path) -> Dict[str, Any]:
    msg = email.message_from_bytes(path.read_bytes())
    return {
        "path": str(path),
        "subject": msg.get("Subject"),
        "from": msg.get("From"),
        "to": msg.get("To"),
        "date": msg.get("Date"),
        "text": _extract_text_part(msg, "text/plain"),
        "html": _extract_text_part(msg, "text/html"),
    }


def _copy_tree(src: Path, dst: Path) -> List[str]:
    copied: List[str] = []
    dst.mkdir(parents=True, exist_ok=True)
    for item in src.iterdir():
        target = dst / item.name
        if item.is_dir():
            copied.extend(_copy_tree(item, target))
        else:
            shutil.copy2(item, target)
            copied.append(str(target))
    return copied


def _html_to_text(content: str) -> str:
    text = re.sub(r"(?is)<head.*?>.*?</head>", "", content)
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", "", text)
    text = re.sub(r"(?i)<br\\s*/?>", "\n", text)
    text = re.sub(r"(?i)</(p|div|li|tr|h[1-6])>", "\n", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = html.unescape(text)
    text = text.replace("\xa0", " ")
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n[ \t]+", "\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()


def _text_to_html(content: str) -> str:
    escaped = html.escape(content).replace("\r\n", "\n").replace("\r", "\n")
    return escaped.replace("\n", "<br>")


def _split_recipients(items: Optional[List[str]]) -> List[str]:
    if not items:
        return []
    result: List[str] = []
    for item in items:
        for part in item.split(","):
            value = part.strip()
            if value:
                result.append(value)
    return result


def _read_body_arg(body: Optional[str], body_file: Optional[str]) -> str:
    if body_file:
        return Path(body_file).expanduser().read_text(encoding="utf-8")
    return body or ""


def _body_preview(message: Dict[str, Any]) -> str:
    text_part = ((message.get("text") or {}).get("content") or "").strip()
    if text_part:
        return text_part
    html_part = ((message.get("html") or {}).get("content") or "").strip()
    if html_part:
        return _html_to_text(html_part)
    return ""


def _print(data: Any, as_json: bool) -> None:
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return
    if isinstance(data, str):
        print(data)
        return
    print(json.dumps(data, ensure_ascii=False, indent=2))


def cmd_status(args: argparse.Namespace) -> None:
    client = LingxiMailClient()
    folders = client.folders()["var"]
    inbox = next((folder for folder in folders if folder.get("id") == 1), None)
    payload = {
        "account": client.cookies["bh"],
        "log_file": str(client.log_file),
        "folder_count": len(folders),
        "inbox": inbox,
    }
    _print(payload, args.json)


def cmd_folders(args: argparse.Namespace) -> None:
    client = LingxiMailClient()
    folders = client.folders()["var"]
    if args.json:
        _print(folders, True)
        return
    for folder in folders:
        stats = folder.get("stats", {})
        print(
            f'{folder["id"]:>4}  {folder["name"]}  '
            f'未读:{stats.get("unreadMessageCount", 0)}  '
            f'总数:{stats.get("messageCount", 0)}'
        )


def cmd_list(args: argparse.Namespace) -> None:
    client = LingxiMailClient()
    data = client.list_messages(args.folder_id, args.start, args.limit)
    messages = data.get("var", [])
    if args.query:
        q = args.query.lower()
        messages = [
            message
            for message in messages
            if q in json.dumps(
                {
                    "subject": message.get("subject", ""),
                    "from": message.get("from", ""),
                    "to": message.get("to", ""),
                    "summary": message.get("summary", ""),
                },
                ensure_ascii=False,
            ).lower()
        ]
    if args.json:
        _print({"total": data.get("total"), "messages": messages}, True)
        return
    for message in messages:
        marker = "已读" if (message.get("flags") or {}).get("read") else "未读"
        print(
            f'{marker}  {message["id"]}  {message.get("receivedDate","")}  '
            f'{message.get("from","")}  {message.get("subject","")}'
        )


def cmd_show(args: argparse.Namespace) -> None:
    client = LingxiMailClient()
    data = client.message_info(args.ids)
    _print(data.get("var", []), args.json)


def cmd_attachments(args: argparse.Namespace) -> None:
    client = LingxiMailClient()
    rows = client.list_attachments(args.start, args.limit).get("var", [])
    if args.message_id:
        rows = [row for row in rows if row.get("id") == args.message_id]
    if args.json:
        _print(rows, True)
        return
    for row in rows:
        print(
            f'{row.get("id")}  fid={row.get("fid")}  part={row.get("partId")}  '
            f'{row.get("attn")}  {row.get("attsize", 0)} bytes'
        )


def cmd_cached(args: argparse.Namespace) -> None:
    client = LingxiMailClient()
    message_info = client.message_info([args.message_id]).get("var", [])
    if not message_info:
        raise LingxiMailError(f"没找到邮件: {args.message_id}")
    folder_id = message_info[0].get("fid", 1)
    cache_dir = client.cached_message_dir(folder_id, args.message_id)
    files = [str(p) for p in sorted(cache_dir.iterdir())] if cache_dir.exists() else []
    payload = {"message_id": args.message_id, "folder_id": folder_id, "cache_dir": str(cache_dir), "files": files}
    _print(payload, args.json)


def cmd_export_cached(args: argparse.Namespace) -> None:
    client = LingxiMailClient()
    message_info = client.message_info([args.message_id]).get("var", [])
    if not message_info:
        raise LingxiMailError(f"没找到邮件: {args.message_id}")
    folder_id = message_info[0].get("fid", 1)
    src_dir = client.cached_message_dir(folder_id, args.message_id)
    if not src_dir.exists():
        raise LingxiMailError(f"本地没有这封邮件的缓存附件: {src_dir}")
    target_dir = Path(args.output_dir).expanduser().resolve()
    copied = _copy_tree(src_dir, target_dir / args.message_id)
    _print({"message_id": args.message_id, "output_dir": str(target_dir / args.message_id), "files": copied}, args.json)


def cmd_eml(args: argparse.Namespace) -> None:
    client = LingxiMailClient()
    message_info = client.message_info([args.message_id]).get("var", [])
    if not message_info:
        raise LingxiMailError(f"没找到邮件: {args.message_id}")
    folder_id = message_info[0].get("fid", 1)
    cache_dir = client.cached_message_dir(folder_id, args.message_id)
    if not cache_dir.exists():
        raise LingxiMailError(f"这封邮件没有本地 .eml 缓存: {cache_dir}")
    eml_files = sorted([p for p in cache_dir.iterdir() if p.suffix.lower() == ".eml"])
    if not eml_files:
        raise LingxiMailError(f"这封邮件缓存目录里没有 .eml 文件: {cache_dir}")
    parsed = _parse_cached_eml(eml_files[0])
    if args.json:
        _print(parsed, True)
        return
    print(f'Subject: {parsed.get("subject") or ""}')
    print(f'From: {parsed.get("from") or ""}')
    print(f'To: {parsed.get("to") or ""}')
    print(f'Date: {parsed.get("date") or ""}')
    print("")
    body = parsed.get("text") or parsed.get("html") or ""
    print(body[: args.max_chars])


def cmd_body(args: argparse.Namespace) -> None:
    client = LingxiMailClient()
    message_info = client.message_info([args.message_id]).get("var", [])
    if not message_info:
        raise LingxiMailError(f"没找到邮件: {args.message_id}")
    folder_id = message_info[0].get("fid", 1)
    message = client.read_message(args.message_id, folder_id)
    payload = {
        "message_id": args.message_id,
        "folder_id": folder_id,
        "subject": message.get("subject"),
        "from": message.get("from"),
        "to": message.get("to"),
        "sentDate": message.get("sentDate"),
        "text": (message.get("text") or {}).get("content"),
        "html": (message.get("html") or {}).get("content"),
        "preview": _body_preview(message),
    }
    if args.json:
        _print(payload, True)
        return
    print(f'Subject: {payload.get("subject") or ""}')
    print(f'From: {", ".join(payload.get("from") or [])}')
    print(f'To: {", ".join(payload.get("to") or [])}')
    print(f'Date: {payload.get("sentDate") or ""}')
    print("")
    print((payload.get("preview") or "")[: args.max_chars])


def cmd_mark(args: argparse.Namespace) -> None:
    client = LingxiMailClient()
    read = args.read
    client.mark_read(args.ids, read)
    rows = client.message_info(args.ids).get("var", [])
    payload = {
        "updated": len(args.ids),
        "read": read,
        "messages": [
            {
                "id": row.get("id"),
                "subject": row.get("subject"),
                "flags": row.get("flags") or {},
            }
            for row in rows
        ],
    }
    if args.json:
        _print(payload, True)
        return
    print(f'已{"标记已读" if read else "标记未读"} {len(args.ids)} 封')
    for row in payload["messages"]:
        marker = "已读" if row["flags"].get("read") else "未读"
        print(f'{marker}  {row["id"]}  {row.get("subject") or ""}')


def cmd_move(args: argparse.Namespace) -> None:
    client = LingxiMailClient()
    client.move_messages(args.ids, args.folder_id)
    rows = client.message_info(args.ids).get("var", [])
    payload = {
        "moved": len(args.ids),
        "folder_id": args.folder_id,
        "messages": [{"id": row.get("id"), "subject": row.get("subject"), "fid": row.get("fid")} for row in rows],
    }
    if args.json:
        _print(payload, True)
        return
    print(f"已移动 {len(args.ids)} 封到文件夹 {args.folder_id}")
    for row in payload["messages"]:
        print(f'{row["id"]}  fid={row.get("fid")}  {row.get("subject") or ""}')


def cmd_delete(args: argparse.Namespace) -> None:
    client = LingxiMailClient()
    client.delete_messages(args.ids, hard=args.hard)
    payload = {
        "deleted": len(args.ids),
        "hard": args.hard,
        "ids": args.ids,
    }
    if args.json:
        _print(payload, True)
        return
    print(f'已{"彻底删除" if args.hard else "移到废件箱"} {len(args.ids)} 封')
    for message_id in args.ids:
        print(message_id)


def cmd_send(args: argparse.Namespace) -> None:
    client = LingxiMailClient()
    to = _split_recipients(args.to)
    cc = _split_recipients(args.cc)
    bcc = _split_recipients(args.bcc)
    body_text = _read_body_arg(args.body, args.body_file)
    data = client.send_mail(
        subject=args.subject,
        to=to,
        cc=cc,
        bcc=bcc,
        body_text=body_text,
        draft=args.draft,
        request_read_receipt=args.read_receipt,
    )
    payload = {
        "draft": args.draft,
        "subject": args.subject,
        "to": to,
        "cc": cc,
        "bcc": bcc,
        "response": data,
    }
    if args.json:
        _print(payload, True)
        return
    print("已保存草稿" if args.draft else "已发出邮件")
    print(f"Subject: {args.subject}")
    print(f"To: {', '.join(to)}")
    if cc:
        print(f"CC: {', '.join(cc)}")
    if bcc:
        print(f"BCC: {', '.join(bcc)}")


def cmd_reply(args: argparse.Namespace) -> None:
    client = LingxiMailClient()
    message_info = client.message_info([args.message_id]).get("var", [])
    if not message_info:
        raise LingxiMailError(f"没找到邮件: {args.message_id}")
    folder_id = int(message_info[0].get("fid", 1))
    body_text = _read_body_arg(args.body, args.body_file)
    data = client.reply_mail(
        message_id=args.message_id,
        folder_id=folder_id,
        body_text=body_text,
        reply_all=args.reply_all,
        draft=args.draft,
    )
    payload = {
        "message_id": args.message_id,
        "folder_id": folder_id,
        "reply_all": args.reply_all,
        "draft": args.draft,
        "response": data,
    }
    if args.json:
        _print(payload, True)
        return
    print("已保存回复草稿" if args.draft else "已发送回复")
    print(args.message_id)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="复用网易灵犀办公登录态的邮件管理 CLI")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    sub = parser.add_subparsers(dest="command", required=True)

    status = sub.add_parser("status", help="查看接入状态")
    status.set_defaults(func=cmd_status)

    folders = sub.add_parser("folders", help="列文件夹")
    folders.set_defaults(func=cmd_folders)

    list_cmd = sub.add_parser("list", help="列邮件")
    list_cmd.add_argument("--folder-id", type=int, default=1, help="文件夹 ID，默认 1=收件箱")
    list_cmd.add_argument("--start", type=int, default=0, help="分页起点")
    list_cmd.add_argument("--limit", type=int, default=10, help="返回条数")
    list_cmd.add_argument("--query", help="按发件人/主题/摘要做本地过滤")
    list_cmd.set_defaults(func=cmd_list)

    show = sub.add_parser("show", help="看邮件头信息")
    show.add_argument("ids", nargs="+", help="邮件 ID")
    show.set_defaults(func=cmd_show)

    attachments = sub.add_parser("attachments", help="列附件记录")
    attachments.add_argument("--message-id", help="只看某封邮件的附件")
    attachments.add_argument("--start", type=int, default=0, help="分页起点")
    attachments.add_argument("--limit", type=int, default=20, help="返回条数")
    attachments.set_defaults(func=cmd_attachments)

    cached = sub.add_parser("cached", help="看本地缓存文件")
    cached.add_argument("message_id", help="邮件 ID")
    cached.set_defaults(func=cmd_cached)

    export_cached = sub.add_parser("export-cached", help="导出本地缓存附件")
    export_cached.add_argument("message_id", help="邮件 ID")
    export_cached.add_argument("output_dir", help="导出目录")
    export_cached.set_defaults(func=cmd_export_cached)

    eml = sub.add_parser("eml", help="解析本地缓存的 .eml 正文")
    eml.add_argument("message_id", help="邮件 ID")
    eml.add_argument("--max-chars", type=int, default=4000, help="正文最大输出字符数")
    eml.set_defaults(func=cmd_eml)

    body = sub.add_parser("body", help="读取邮件正文")
    body.add_argument("message_id", help="邮件 ID")
    body.add_argument("--max-chars", type=int, default=4000, help="正文最大输出字符数")
    body.set_defaults(func=cmd_body)

    mark = sub.add_parser("mark", help="标记已读或未读")
    mark.add_argument("ids", nargs="+", help="邮件 ID")
    state = mark.add_mutually_exclusive_group(required=True)
    state.add_argument("--read", action="store_true", help="标记为已读")
    state.add_argument("--unread", action="store_true", help="标记为未读")
    mark.set_defaults(func=cmd_mark)

    move = sub.add_parser("move", help="移动邮件到指定文件夹")
    move.add_argument("ids", nargs="+", help="邮件 ID")
    move.add_argument("--folder-id", type=int, required=True, help="目标文件夹 ID")
    move.set_defaults(func=cmd_move)

    delete = sub.add_parser("delete", help="删除邮件，默认移到废件箱")
    delete.add_argument("ids", nargs="+", help="邮件 ID")
    delete.add_argument("--hard", action="store_true", help="彻底删除")
    delete.set_defaults(func=cmd_delete)

    send = sub.add_parser("send", help="发新邮件")
    send.add_argument("--to", action="append", required=True, help="收件人，可重复或逗号分隔")
    send.add_argument("--cc", action="append", help="抄送，可重复或逗号分隔")
    send.add_argument("--bcc", action="append", help="密送，可重复或逗号分隔")
    send.add_argument("--subject", required=True, help="主题")
    send.add_argument("--body", help="正文文本")
    send.add_argument("--body-file", help="从文件读取正文文本")
    send.add_argument("--draft", action="store_true", help="只保存草稿，不外发")
    send.add_argument("--read-receipt", action="store_true", help="请求已读回执")
    send.set_defaults(func=cmd_send)

    reply = sub.add_parser("reply", help="回复邮件")
    reply.add_argument("message_id", help="原邮件 ID")
    reply.add_argument("--body", help="回复正文文本")
    reply.add_argument("--body-file", help="从文件读取回复正文文本")
    reply.add_argument("--reply-all", action="store_true", help="回复全部")
    reply.add_argument("--draft", action="store_true", help="只保存草稿，不外发")
    reply.set_defaults(func=cmd_reply)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        args.func(args)
    except LingxiMailError as exc:
        print(f"[lingxi-mail] {exc}", file=sys.stderr)
        return 2
    except requests.HTTPError as exc:
        print(f"[lingxi-mail] HTTP {exc.response.status_code}: {exc.response.text[:500]}", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
