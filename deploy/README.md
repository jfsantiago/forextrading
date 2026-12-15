# Unidades de systemd (VPS)

Copiadas tal cual desde `/etc/systemd/system/` en el servidor de producción (el mismo Hetzner de AutoTrading, `/opt/forextrading`) — es documentación/respaldo, no se instalan solas.

Para instalar o actualizar en el servidor:

```bash
scp deploy/forextrading-*.service deploy/forextrading-*.timer root@<ip>:/etc/systemd/system/
ssh root@<ip> 'systemctl daemon-reload && systemctl enable --now forextrading-heartbeat.timer forextrading-telegram-bot.service'
```

- `forextrading-heartbeat.timer` + `.service`: corre `forextrading scheduled-run` cada 5 minutos (oneshot) — wrapper de kill-switch (`fx_bot_state.bot_enabled`) + due-check (`fx_bot_state.run_interval_minutes`, default 60 min) antes de llamar a `trade --confirm`. Idempotente — si ya hay una posición abierta que coincide con la señal, o la señal es HOLD, no hace nada.
- `forextrading-telegram-bot.service`: proceso permanente (`Restart=always`) para el bot de Telegram — `/positions`, `/history`, `/balance`, `/close`, `/pause`, `/resume`, `/settings`, `/set_leverage`, `/set_risk`, `/set_take_profit`, `/set_interval`.
- Requiere `SUPABASE_DB_URL` en `.env` (mismo proyecto que AutoTrading, tablas con prefijo `fx_`) — correr `supabase/schema.sql` una vez antes del primer despliegue.
