"""
Terminal Dashboard — Rich kütüphanesi ile canlı görüntüleme.
"""

import logging
from datetime import datetime
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.layout import Layout
from rich.text import Text
from rich.live import Live

logger = logging.getLogger(__name__)
console = Console()


class Dashboard:
    """Terminal dashboard."""

    def __init__(self, exchange, risk_manager):
        self.exchange = exchange
        self.risk_manager = risk_manager
        self.trade_count = 0
        self.win_count = 0
        self.total_pnl = 0.0
        self.best_trade = 0.0
        self.worst_trade = 0.0

    def update_stats(self, trade_result: dict):
        """İşlem istatistiklerini güncelle."""
        pnl = trade_result.get("pnl", 0)
        self.trade_count += 1
        self.total_pnl += pnl
        if pnl > 0:
            self.win_count += 1
        self.best_trade = max(self.best_trade, pnl)
        self.worst_trade = min(self.worst_trade, pnl)

    def render(self, signals: dict = None):
        """Dashboard'u terminale yazdır."""
        console.clear()

        # Header
        now = datetime.utcnow().strftime("%H:%M:%S UTC")
        header = Text()
        header.append("  TRADING BOT  ", style="bold white on blue")
        header.append(f"  {now}  ", style="dim")
        header.append("  MOCK MOD  ", style="bold white on yellow")
        console.print(Panel(header, title="", border_style="blue"))

        # Portföy
        balance = self.exchange.get_balance()
        portfolio = Table(title="PORTFOY", show_header=True, border_style="green")
        portfolio.add_column("Metrik", style="cyan")
        portfolio.add_column("Deger", justify="right")

        total = balance.get("total", 0)
        free = balance.get("free", 0)
        pnl = balance.get("unrealized_pnl", 0)
        pnl_style = "green" if pnl >= 0 else "red"

        portfolio.add_row("Toplam Bakiye", f"{total:.2f} USDT")
        portfolio.add_row("Kullanilabilir", f"{free:.2f} USDT")
        portfolio.add_row("Unrealized PnL",
                          Text(f"{pnl:+.4f} USDT", style=pnl_style))

        console.print(portfolio)

        # Açık pozisyonlar
        positions = self.exchange.get_positions()
        if positions:
            pos_table = Table(title="ACIK POZISYONLAR", border_style="yellow")
            pos_table.add_column("Sembol")
            pos_table.add_column("Yon")
            pos_table.add_column("Giris", justify="right")
            pos_table.add_column("Guncel", justify="right")
            pos_table.add_column("PnL", justify="right")
            pos_table.add_column("PnL%", justify="right")

            for pos in positions:
                pnl_val = pos.get("unrealized_pnl", 0)
                pnl_pct = pos.get("pnl_pct", 0)
                style = "green" if pnl_val >= 0 else "red"
                direction = "LONG" if pos["side"] == "long" else "SHORT"
                dir_style = "green" if direction == "LONG" else "red"

                pos_table.add_row(
                    pos["symbol"],
                    Text(direction, style=dir_style),
                    f"{pos['entry_price']:,.2f}",
                    f"{pos.get('current_price', 0):,.2f}",
                    Text(f"{pnl_val:+.4f}", style=style),
                    Text(f"{pnl_pct:+.2f}%", style=style),
                )

            console.print(pos_table)
        else:
            console.print("[dim]Acik pozisyon yok[/dim]")

        # İstatistikler
        if self.trade_count > 0:
            stats = Table(title="ISTATISTIKLER", border_style="magenta")
            stats.add_column("Metrik", style="cyan")
            stats.add_column("Deger", justify="right")

            win_rate = (self.win_count / self.trade_count * 100) if self.trade_count else 0
            stats.add_row("Toplam Islem", str(self.trade_count))
            stats.add_row("Win Rate", f"%{win_rate:.1f}")
            stats.add_row("Toplam PnL",
                          Text(f"{self.total_pnl:+.4f} USDT",
                               style="green" if self.total_pnl >= 0 else "red"))
            stats.add_row("En Iyi", f"{self.best_trade:+.4f} USDT")
            stats.add_row("En Kotu", f"{self.worst_trade:+.4f} USDT")

            console.print(stats)

        # Son sinyaller
        if signals:
            sig_table = Table(title="SON SINYALLER", border_style="cyan")
            sig_table.add_column("Sembol")
            sig_table.add_column("Karar")
            sig_table.add_column("Skor", justify="right")
            sig_table.add_column("Neden")

            for sym, sig in signals.items():
                action = sig.get("action", "WAIT")
                if action == "LONG":
                    action_text = Text("LONG", style="bold green")
                elif action == "SHORT":
                    action_text = Text("SHORT", style="bold red")
                else:
                    action_text = Text("WAIT", style="dim")

                score = sig.get("signal", {}).get("score", 0)
                reason = sig.get("reason", sig.get("signal", {}).get("reason", ""))
                if len(reason) > 40:
                    reason = reason[:40] + "..."

                sig_table.add_row(sym, action_text, str(score), reason)

            console.print(sig_table)

        # Circuit breaker durumu
        cb = self.risk_manager.check_circuit_breakers(
            balance.get("total", 0), balance.get("free", 30)
        )
        if cb["should_stop"]:
            console.print(Panel(
                Text(f"CIRCUIT BREAKER AKTIF: {cb['reason']}", style="bold white on red"),
                border_style="red",
            ))

        console.print(f"\n[dim]Gunluk kayip: %{cb['daily_loss_pct']:.1f} | "
                       f"Haftalik: %{cb['weekly_loss_pct']:.1f} | "
                       f"Drawdown: %{cb['drawdown_pct']:.1f}[/dim]")
