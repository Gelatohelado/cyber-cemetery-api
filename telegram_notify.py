"""
Telegram notification service for Cyber Cemetery.
Sends notifications when someone visits a grave.
Gracefully degrades if httpx or token is not available.
"""
import os

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
NOTIFY_ENABLED = bool(BOT_TOKEN)

try:
    import httpx
    HAS_HTTPX = True
except ImportError:
    HAS_HTTPX = False


def _get_httpx():
    """Lazy import httpx for send operations."""
    if HAS_HTTPX:
        import httpx
        return httpx
    return None


async def send_telegram_message(telegram_id: str, text: str, parse_mode: str = "Markdown"):
    """Send a message to a Telegram user via the bot."""
    httpx_mod = _get_httpx()
    if not NOTIFY_ENABLED or not httpx_mod:
        return False
    
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    async with httpx_mod.AsyncClient(timeout=10) as client:
        try:
            resp = await client.post(url, json={
                "chat_id": telegram_id,
                "text": text,
                "parse_mode": parse_mode,
                "disable_web_page_preview": True,
            })
            return resp.status_code == 200
        except Exception:
            return False


def notify_visit_sync(telegram_id: str, visitor_name: str, grave_title: str, grave_id: str):
    """Sync wrapper for sending visit notification."""
    if not NOTIFY_ENABLED or not telegram_id:
        return
    
    text = (
        f"🌸 *有人来祭拜了*\n\n"
        f"*{visitor_name}* 在你的墓碑 *{grave_title}* 前献了花。"
    )
    
    # Try to send async, fall back to sync
    try:
        import asyncio
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(send_telegram_message(telegram_id, text))
        except RuntimeError:
            loop = asyncio.new_event_loop()
            loop.run_until_complete(send_telegram_message(telegram_id, text))
            loop.close()
    except Exception:
        pass  # Notifications are best-effort


def notify_burial_sync(telegram_id: str, username: str, grave_title: str, grave_id: str):
    """Notify when someone buries in a shared grave."""
    if not NOTIFY_ENABLED or not telegram_id:
        return
    
    text = (
        f"🕯️ *新的埋葬*\n\n"
        f"*{username}* 在 *{grave_title}* 里埋葬了一段记忆。"
    )
    
    try:
        import asyncio
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(send_telegram_message(telegram_id, text))
        except RuntimeError:
            loop = asyncio.new_event_loop()
            loop.run_until_complete(send_telegram_message(telegram_id, text))
            loop.close()
    except Exception:
        pass
