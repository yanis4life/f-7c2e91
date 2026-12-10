import html
import logging
from html.parser import HTMLParser

from app.net import RemoteError

ICONS = {
    "post": "5348125953090403204", "tech": "5282843764451195532", "quran": "5222444124698853913",
    "confirm": "5206607081334906820", "cancel": "5210952531676504517",
    "status": "5231200819986047254", "pause": "5359543311897998264",
    "resume": "5348125953090403204", "back": "5416117059207572332",
    "search": "5231012545799666522", "settings": "5341715473882955310",
    "retry": "5375338737028841420", "preview": "5210956306952758910",
}


def btn(text, callback_data, icon="back", style="primary"):
    if style not in ("primary", "success", "danger") or icon not in ICONS:
        raise ValueError("Invalid button style or icon")
    return {"text": text, "callback_data": callback_data, "style": style,
            "icon_custom_emoji_id": ICONS[icon]}


class ClassicHTML(HTMLParser):
    allowed = {"b", "i", "u", "s", "code", "pre", "a", "tg-spoiler", "tg-emoji", "blockquote"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in self.allowed:
            attributes = "".join(f' {k}="{html.escape(v, quote=True)}"' for k, v in attrs
                                 if k in {"href", "emoji-id"} and v is not None)
            self.parts.append(f"<{tag}{attributes}>")

    def handle_endtag(self, tag):
        if tag in self.allowed:
            self.parts.append(f"</{tag}>")
        elif tag in {"p", "h2", "tr", "li", "summary", "figure"}:
            self.parts.append("\n")

    def handle_data(self, data):
        self.parts.append(html.escape(data))


class Telegram:
    def __init__(self, client, token, owner_id=7125289523):
        self.client, self.owner_id = client, owner_id
        self.base = f"https://api.telegram.org/bot{token}/"
        self.enabled = bool(token)

    def api(self, method, **params):
        response = self.client.post(self.base + method, json=params, timeout=45)
        try:
            data = response.json()
        except ValueError:
            raise RemoteError(f"Telegram HTTP {response.status_code}") from None
        if not data.get("ok"):
            description = data.get("description", "").lower()
            if method in {"sendRichMessage", "editMessageText"} and (
                "method not found" in description or "unknown method" in description
            ):
                logging.warning("Telegram Rich Messages unavailable; using classic HTML")
                rich = params.pop("rich_message")
                parser = ClassicHTML()
                parser.feed(rich["html"])
                params["text"] = "".join(parser.parts)
                params["parse_mode"] = "HTML"
                for attachment in rich.get("media", []):
                    url = attachment["media"]["media"]
                    params["text"] += '\n<a href="' + html.escape(url, quote=True) + '">معاينة</a>'
                return self.api("sendMessage" if method == "sendRichMessage" else method, **params)
            raise RemoteError(f"Telegram API error {data.get('error_code', response.status_code)}")
        return data["result"]

    def send_rich(self, chat_id, text, reply_markup=None, media=None):
        rich = {"html": text, "is_rtl": True}
        if media:
            rich["media"] = media
        params = {"chat_id": chat_id, "rich_message": rich}
        if reply_markup:
            params["reply_markup"] = reply_markup
        return self.api("sendRichMessage", **params)

    def edit_rich(self, chat_id, message_id, text, reply_markup=None):
        return self.api("editMessageText", chat_id=chat_id, message_id=message_id,
                        rich_message={"html": text, "is_rtl": True}, reply_markup=reply_markup)

    def notify(self, title, detail=""):
        if self.enabled:
            try:
                return self.send_rich(self.owner_id,
                                      f"<h2>{html.escape(title)}</h2><p>{html.escape(detail)}</p>")
            except Exception as error:
                logging.error("Notification failed: %s", type(error).__name__)
