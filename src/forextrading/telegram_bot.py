from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from telegram import Bot, BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, filters

from forextrading.config import (
    TAKE_PROFIT_TO_STOP_LOSS_RATIO,
    AppConfig,
    assert_leverage_safe,
    assert_position_size_safe,
    assert_take_profit_margin_safe,
)
from forextrading.decision.engine import PositionSide
from forextrading.execution.orders import close_position
from forextrading.execution.positions import PositionState, list_open_positions
from forextrading.scheduling import (
    assert_run_interval_safe,
    fetch_bot_state,
    set_bot_enabled,
    set_leverage,
    set_position_size_pct,
    set_run_interval_minutes,
    set_take_profit_margin_pct,
)
from forextrading.secrets import Secrets
from forextrading.utils.timeutils import format_naive

logger = logging.getLogger(__name__)

HISTORY_LOOKBACK_DAYS = 30
HISTORY_DISPLAY_LIMIT = 30


def require_telegram_secrets(secrets: Secrets) -> None:
    if not secrets.telegram_bot_token or not secrets.telegram_chat_id:
        raise RuntimeError(
            "TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID are not set. Create a bot via "
            "@BotFather and get your numeric chat id from @userinfobot (or the "
            "getUpdates trick), then add them to .env."
        )


def _is_authorized(chat_id: int, allowed_chat_id: int) -> bool:
    return chat_id == allowed_chat_id


async def _guarded(update: Update, secrets: Secrets) -> bool:
    """Second layer of access control, redundant with the per-handler
    filters.Chat() filter by design — so a future handler registered
    without that filter still fails closed, not open. Unauthorized senders
    get silence, not even a "not authorized" reply.
    """
    chat = update.effective_chat
    if chat is None or not _is_authorized(chat.id, secrets.telegram_chat_id):
        return False
    return True


def _fmt_num(value: float) -> str:
    text = f"{value:.5f}" if abs(value) < 10 else f"{value:.2f}"
    text = text.rstrip("0").rstrip(".")
    return text or "0"


_SIDE_LABELS = {PositionSide.LONG: "buy", PositionSide.SHORT: "sell"}


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    secrets: Secrets = context.bot_data["secrets"]
    if not await _guarded(update, secrets):
        return
    await update.message.reply_text(
        "ForexTrading\n\n"
        "Toca el botón de menú (☰ junto al campo de texto) para ver los "
        "comandos disponibles:\n\n"
        "/positions — posiciones abiertas ahora\n"
        "/history — últimos cierres y su PnL\n"
        "/balance — saldo total de la cuenta demo\n"
        "/close — cerrar una posición abierta manualmente\n"
        "/status — estado del bot (encendido/apagado, intervalo)\n"
        "/pause — detener el bot de emergencia (no abre más operaciones)\n"
        "/resume — reanudar el bot después de un /pause\n"
        "/settings — apalancamiento y riesgo actuales\n"
        "/set_leverage — cambiar el apalancamiento\n"
        "/set_risk — cambiar el tamaño de posición\n"
        "/set_take_profit — cambiar el take-profit (el stop-loss se ajusta junto)\n"
        "/set_interval — cambiar cada cuánto revisa el bot"
    )


async def cmd_positions(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    secrets: Secrets = context.bot_data["secrets"]
    if not await _guarded(update, secrets):
        return

    client = context.bot_data["client"]
    positions = list_open_positions(client)
    if not positions:
        await update.message.reply_text("Sin posiciones abiertas ahora mismo.")
        return

    header = f"{'Epic':<9}{'Lado':<6}{'Tam.':>8}{'PnL':>9}{'Fecha':>12}"
    rows = [header, "-" * len(header)]
    total_pnl = 0.0
    for epic, p in positions.items():
        pnl = p.unrealized_pnl or 0.0
        total_pnl += pnl
        date_str = p.opened_at[5:16].replace("-", "") if p.opened_at else "?"
        rows.append(
            f"{epic:<9}{_SIDE_LABELS.get(p.side, '?'):<6}{_fmt_num(p.size):>8}"
            f"{pnl:+8.2f}{date_str:>12}"
        )
    rows.append("-" * len(header))
    rows.append(f"{'TOTAL':<9}{'':<6}{'':>8}{total_pnl:+8.2f}{'':>12}")
    table = "\n".join(rows)
    await update.message.reply_text(f"Posiciones abiertas:\n<pre>{table}</pre>", parse_mode=ParseMode.HTML)


async def cmd_history(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    secrets: Secrets = context.bot_data["secrets"]
    if not await _guarded(update, secrets):
        return

    client = context.bot_data["client"]
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    since = format_naive(now - timedelta(days=HISTORY_LOOKBACK_DAYS))
    until = format_naive(now)
    response = client._request(
        "GET", "/api/v1/history/transactions", params={"from": since, "to": until}
    )
    trades = [t for t in response.get("transactions", []) if t.get("transactionType") == "TRADE"]
    if not trades:
        await update.message.reply_text("Sin cierres registrados en los últimos 30 días.")
        return

    trades = trades[:HISTORY_DISPLAY_LIMIT]
    header = f"{'Epic':<9}{'PnL':>9}{'Fecha':>12}"
    rows = [header, "-" * len(header)]
    total_pnl = 0.0
    for t in trades:
        pnl = float(t.get("size", 0.0))
        total_pnl += pnl
        date_str = t.get("dateUtc", "")[5:16].replace("-", "")
        rows.append(f"{t.get('instrumentName', '?'):<9}{pnl:+9.2f}{date_str:>12}")
    rows.append("-" * len(header))
    rows.append(f"{'TOTAL':<9}{total_pnl:+9.2f}{'':>12}")
    table = "\n".join(rows)
    await update.message.reply_text(f"Últimos cierres:\n<pre>{table}</pre>", parse_mode=ParseMode.HTML)


async def cmd_balance(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    secrets: Secrets = context.bot_data["secrets"]
    if not await _guarded(update, secrets):
        return

    client = context.bot_data["client"]
    accounts = client.get_accounts()["accounts"]
    account = next((a for a in accounts if a.get("preferred")), accounts[0])
    balance = account["balance"]
    currency = account.get("currency", "")

    await update.message.reply_text(
        f"Saldo total: {_fmt_num(balance['balance'])} {currency}\n"
        f"Disponible: {_fmt_num(balance['available'])} {currency}\n"
        f"PnL abierto: {_fmt_num(balance['profitLoss'])} {currency}"
    )


def _build_close_confirmation(epic: str, position: PositionState) -> tuple[str, InlineKeyboardMarkup]:
    pnl = position.unrealized_pnl
    pnl_str = f"{pnl:+.2f}" if pnl is not None else "?"
    text = f"¿Seguro que quieres cerrar {epic}? PnL actual: {pnl_str}\nEsta acción no se puede deshacer."
    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Sí, cerrar", callback_data=f"close_confirm:{epic}"),
                InlineKeyboardButton("Cancelar", callback_data="close_cancel"),
            ]
        ]
    )
    return text, keyboard


async def cmd_close(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    secrets: Secrets = context.bot_data["secrets"]
    if not await _guarded(update, secrets):
        return

    client = context.bot_data["client"]
    positions = list_open_positions(client)

    if context.args:
        epic = context.args[0].upper()
        position = positions.get(epic)
        if position is None:
            await update.message.reply_text(f"No hay posición abierta en {epic}.")
            return
        text, markup = _build_close_confirmation(epic, position)
        await update.message.reply_text(text, reply_markup=markup)
        return

    if not positions:
        await update.message.reply_text("No hay posiciones abiertas.")
        return

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"Cerrar {epic} — {_SIDE_LABELS.get(p.side, '?')}, {_fmt_num(p.size)}",
                    callback_data=f"close_pick:{epic}",
                )
            ]
            for epic, p in positions.items()
        ]
    )
    await update.message.reply_text("¿Cuál posición quieres cerrar?", reply_markup=keyboard)


async def on_close_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    secrets: Secrets = context.bot_data["secrets"]
    if not await _guarded(update, secrets):
        return

    query = update.callback_query
    await query.answer()

    if query.data == "close_cancel":
        await query.edit_message_text("Cancelado.")
        return

    action, _, epic = query.data.partition(":")
    client = context.bot_data["client"]

    positions = list_open_positions(client)
    position = positions.get(epic)
    if position is None:
        await query.edit_message_text(f"Ya no hay posición abierta en {epic}.")
        return

    if action == "close_pick":
        text, markup = _build_close_confirmation(epic, position)
        await query.edit_message_text(text, reply_markup=markup)
        return

    if action == "close_confirm":
        try:
            result = close_position(client, epic, position.deal_id)
        except Exception as exc:
            logger.warning("manual close failed for %s", epic, exc_info=True)
            await query.edit_message_text(f"ORDEN FALLÓ — {epic}: {exc}")
            return

        pnl = result.realized_pnl
        pnl_str = f"{pnl:+.2f}" if pnl is not None else "?"
        price_str = _fmt_num(result.filled_price) if result.filled_price is not None else "?"
        await query.edit_message_text(f"Cerrado {epic} @ {price_str}\nPnL: {pnl_str}")


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    secrets: Secrets = context.bot_data["secrets"]
    if not await _guarded(update, secrets):
        return

    state = fetch_bot_state(secrets)
    status = "ENCENDIDO" if state.bot_enabled else "APAGADO"
    last_run = state.last_run_at.strftime("%Y-%m-%d %H:%M UTC") if state.last_run_at else "nunca"
    await update.message.reply_text(
        f"Bot: {status}\nIntervalo: {state.run_interval_minutes} min\nÚltima corrida: {last_run}"
    )


async def cmd_pause(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Emergency stop: flips bot_enabled off, which run_scheduled_command
    checks before doing anything else — the next heartbeat skips entirely,
    no API calls, no new positions. Does NOT touch positions already open;
    their stop-loss/take-profit keep resting on Capital.com independently
    of this bot process running or not.
    """
    secrets: Secrets = context.bot_data["secrets"]
    if not await _guarded(update, secrets):
        return

    set_bot_enabled(secrets, False)
    await update.message.reply_text(
        "Bot PAUSADO. No se abrirán operaciones nuevas hasta que uses /resume.\n"
        "Las posiciones ya abiertas siguen con su stop-loss/take-profit activos en "
        "Capital.com, esto no las cierra ni las desprotege."
    )


async def cmd_resume(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    secrets: Secrets = context.bot_data["secrets"]
    if not await _guarded(update, secrets):
        return

    set_bot_enabled(secrets, True)
    await update.message.reply_text("Bot REANUDADO. Vuelve a revisar y operar normalmente.")


async def cmd_settings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    secrets: Secrets = context.bot_data["secrets"]
    if not await _guarded(update, secrets):
        return

    config: AppConfig = context.bot_data["config"]
    state = fetch_bot_state(secrets)

    if state.leverage is not None:
        leverage_line = f"Apalancamiento: {state.leverage}x (override activo)"
    else:
        leverage_line = f"Apalancamiento: {config.leverage}x (valor del YAML, sin override)"

    if state.position_size_pct is not None:
        risk_line = f"Tamaño de posición: {state.position_size_pct * 100:.1f}% (override activo)"
    else:
        risk_line = (
            f"Tamaño de posición: {config.risk.position_size_pct * 100:.1f}% "
            "(valor del YAML, sin override)"
        )

    if state.take_profit_margin_pct is not None:
        take_profit_pct = state.take_profit_margin_pct
        source = "override activo"
    else:
        take_profit_pct = config.risk.take_profit_margin_pct
        source = "valor del YAML, sin override"
    stop_loss_pct = take_profit_pct / TAKE_PROFIT_TO_STOP_LOSS_RATIO
    tp_line = (
        f"Take-profit: {take_profit_pct * 100:.1f}% de margen real ({source})\n"
        f"Stop-loss: {stop_loss_pct * 100:.1f}% de margen real (siempre la mitad del take-profit)"
    )

    await update.message.reply_text(f"{leverage_line}\n{risk_line}\n{tp_line}")


async def cmd_set_leverage(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    secrets: Secrets = context.bot_data["secrets"]
    if not await _guarded(update, secrets):
        return

    if not context.args:
        await update.message.reply_text("Uso: /set_leverage <1-30> o /set_leverage default")
        return

    arg = context.args[0].lower()
    if arg == "default":
        set_leverage(secrets, None)
        await update.message.reply_text("Apalancamiento: override eliminado, vuelve a usar el YAML.")
        return

    try:
        value = int(arg)
        assert_leverage_safe(value)
    except ValueError as exc:
        await update.message.reply_text(f"Valor inválido: {exc}")
        return

    set_leverage(secrets, value)
    await update.message.reply_text(
        f"Apalancamiento actualizado a {value}x. Se aplicará a la próxima posición que se "
        "abra (no afecta una posición ya abierta)."
    )


async def cmd_set_risk(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    secrets: Secrets = context.bot_data["secrets"]
    if not await _guarded(update, secrets):
        return

    if not context.args:
        await update.message.reply_text("Uso: /set_risk <porcentaje, ej. 4> o /set_risk default")
        return

    arg = context.args[0].lower()
    if arg == "default":
        set_position_size_pct(secrets, None)
        await update.message.reply_text("Tamaño de posición: override eliminado, vuelve a usar el YAML.")
        return

    try:
        value = float(arg) / 100
        assert_position_size_safe(value)
    except ValueError as exc:
        await update.message.reply_text(f"Valor inválido: {exc}")
        return

    set_position_size_pct(secrets, value)
    await update.message.reply_text(
        f"Tamaño de posición actualizado a {value * 100:.1f}%. Se aplicará a la próxima "
        "posición que se abra."
    )


async def cmd_set_take_profit(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Sets take_profit_margin_pct — stop_loss_margin_pct always derives as
    half of it, so there's no separate command to set the stop-loss
    independently; it moves with this one, keeping the 1:2 ratio intact.
    """
    secrets: Secrets = context.bot_data["secrets"]
    if not await _guarded(update, secrets):
        return

    if not context.args:
        await update.message.reply_text(
            "Uso: /set_take_profit <porcentaje de margen, ej. 20> o /set_take_profit default"
        )
        return

    arg = context.args[0].lower()
    if arg == "default":
        set_take_profit_margin_pct(secrets, None)
        await update.message.reply_text("Take-profit: override eliminado, vuelve a usar el YAML.")
        return

    try:
        value = float(arg) / 100
        assert_take_profit_margin_safe(value)
    except ValueError as exc:
        await update.message.reply_text(f"Valor inválido: {exc}")
        return

    set_take_profit_margin_pct(secrets, value)
    stop_loss_pct = value / TAKE_PROFIT_TO_STOP_LOSS_RATIO
    await update.message.reply_text(
        f"Take-profit actualizado a {value * 100:.1f}% de margen real.\n"
        f"Stop-loss se ajustó junto, a {stop_loss_pct * 100:.1f}% (siempre la mitad), "
        "para mantener la proporción 1:2.\n"
        "Se aplicará a la próxima posición que se abra, no a una ya abierta."
    )


async def cmd_set_interval(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    secrets: Secrets = context.bot_data["secrets"]
    if not await _guarded(update, secrets):
        return

    if not context.args:
        await update.message.reply_text("Uso: /set_interval <minutos, ej. 60>")
        return

    try:
        minutes = int(context.args[0])
        assert_run_interval_safe(minutes)
    except ValueError as exc:
        await update.message.reply_text(f"Valor inválido: {exc}")
        return

    set_run_interval_minutes(secrets, minutes)
    await update.message.reply_text(
        f"Intervalo de revisión actualizado a {minutes} min. Se aplica desde la próxima vez "
        "que el bot revise (no fuerza una revisión inmediata)."
    )


async def _set_command_menu(application: Application) -> None:
    await application.bot.set_my_commands(
        [
            BotCommand("positions", "Posiciones abiertas ahora"),
            BotCommand("history", "Últimos cierres y su PnL"),
            BotCommand("balance", "Saldo total de la cuenta demo"),
            BotCommand("close", "Cerrar una posición abierta"),
            BotCommand("status", "Estado del bot"),
            BotCommand("pause", "Detener el bot de emergencia"),
            BotCommand("resume", "Reanudar el bot"),
            BotCommand("settings", "Apalancamiento y riesgo actuales"),
            BotCommand("set_leverage", "Cambiar el apalancamiento"),
            BotCommand("set_risk", "Cambiar el tamaño de posición"),
            BotCommand("set_take_profit", "Cambiar el take-profit"),
            BotCommand("set_interval", "Cambiar cada cuánto revisa el bot"),
            BotCommand("start", "Mostrar el menú de botones"),
        ]
    )


def notify(secrets: Secrets, text: str) -> None:
    """Best-effort one-off notification, independent of the long-running
    polling bot — `scheduled-run` is a oneshot process, it can't run
    run_polling(). Silently does nothing if Telegram isn't configured;
    never raises on a send failure, since a notification hiccup must not
    make an already-finished trading cycle look like it failed.
    """
    if not secrets.telegram_bot_token or not secrets.telegram_chat_id:
        return
    try:
        asyncio.run(
            Bot(token=secrets.telegram_bot_token).send_message(
                chat_id=secrets.telegram_chat_id, text=text
            )
        )
    except Exception:
        logger.warning("failed to send Telegram notification", exc_info=True)


def run(config: AppConfig, secrets: Secrets, client: Any) -> None:
    require_telegram_secrets(secrets)

    application = (
        Application.builder().token(secrets.telegram_bot_token).post_init(_set_command_menu).build()
    )
    application.bot_data["config"] = config
    application.bot_data["secrets"] = secrets
    application.bot_data["client"] = client

    auth_filter = filters.Chat(chat_id=secrets.telegram_chat_id)
    application.add_handler(CommandHandler(["start", "help"], cmd_start, filters=auth_filter))
    application.add_handler(CommandHandler("positions", cmd_positions, filters=auth_filter))
    application.add_handler(CommandHandler("history", cmd_history, filters=auth_filter))
    application.add_handler(CommandHandler("balance", cmd_balance, filters=auth_filter))
    application.add_handler(CommandHandler("close", cmd_close, filters=auth_filter))
    application.add_handler(CommandHandler("status", cmd_status, filters=auth_filter))
    application.add_handler(CommandHandler("pause", cmd_pause, filters=auth_filter))
    application.add_handler(CommandHandler("resume", cmd_resume, filters=auth_filter))
    application.add_handler(CommandHandler("settings", cmd_settings, filters=auth_filter))
    application.add_handler(CommandHandler("set_leverage", cmd_set_leverage, filters=auth_filter))
    application.add_handler(CommandHandler("set_risk", cmd_set_risk, filters=auth_filter))
    application.add_handler(CommandHandler("set_take_profit", cmd_set_take_profit, filters=auth_filter))
    application.add_handler(CommandHandler("set_interval", cmd_set_interval, filters=auth_filter))
    application.add_handler(CallbackQueryHandler(on_close_callback, pattern=r"^close_"))

    logger.info("Telegram bot starting (long polling)")
    application.run_polling()
