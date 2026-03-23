"""
Telegram bildirim modülü — opsiyonel.
Token yoksa sessizce geçer.
"""

import logging
import config

logger = logging.getLogger(__name__)


class TelegramNotifier:
    """Telegram bildirim gönderici."""

    def __init__(self):
        self.enabled = bool(config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID)
        self.bot = None

        if self.enabled:
            try:
                from telegram import Bot
                self.bot = Bot(token=config.TELEGRAM_BOT_TOKEN)
                logger.info("Telegram bildirimleri aktif")
            except ImportError:
                logger.warning("python-telegram-bot yüklü değil, bildirimler kapalı")
                self.enabled = False
            except Exception as e:
                logger.warning("Telegram bağlantı hatası: %s", e)
                self.enabled = False
        else:
            logger.info("Telegram token yok, bildirimler kapalı")

    async def send(self, message: str):
        """Mesaj gönder."""
        if not self.enabled:
            return
        try:
            await self.bot.send_message(
                chat_id=config.TELEGRAM_CHAT_ID,
                text=message,
                parse_mode="HTML",
            )
        except Exception as e:
            logger.error("Telegram gönderim hatası: %s", e)

    def send_sync(self, message: str):
        """Senkron mesaj gönder (basit kullanım)."""
        if not self.enabled:
            logger.debug("Telegram (devre dışı): %s", message[:80])
            return
        import asyncio
        try:
            asyncio.get_event_loop().run_until_complete(self.send(message))
        except RuntimeError:
            loop = asyncio.new_event_loop()
            loop.run_until_complete(self.send(message))

    def notify_position_opened(self, data: dict):
        """Pozisyon açıldı bildirimi."""
        msg = (
            f"<b>YENi POZISYON</b>\n"
            f"Sembol: {data['symbol']}\n"
            f"Yon: {data['direction']}\n"
            f"Giris: {data['entry']:.2f}\n"
            f"Stop: {data['stop_loss']:.2f}\n"
            f"TP1: {data['take_profits']['tp1']:.2f}\n"
            f"TP2: {data['take_profits']['tp2']:.2f}\n"
            f"TP3: {data['take_profits']['tp3']:.2f}"
        )
        self.send_sync(msg)

    def notify_position_closed(self, symbol: str, pnl: float, reason: str):
        """Pozisyon kapatıldı bildirimi."""
        emoji = "+" if pnl >= 0 else ""
        msg = (
            f"<b>POZISYON KAPANDI</b>\n"
            f"Sembol: {symbol}\n"
            f"PnL: {emoji}{pnl:.4f} USDT\n"
            f"Sebep: {reason}"
        )
        self.send_sync(msg)

    def notify_circuit_breaker(self, reason: str):
        """Circuit breaker bildirimi."""
        msg = f"<b>CIRCUIT BREAKER AKTIF</b>\nBot durdu!\n{reason}"
        self.send_sync(msg)
