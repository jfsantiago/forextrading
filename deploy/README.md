# Unidades de systemd (VPS)

Copiadas tal cual desde `/etc/systemd/system/` en el servidor de producción (el mismo Hetzner de AutoTrading, `/opt/forextrading`) — es documentación/respaldo, no se instalan solas.

Para instalar o actualizar en el servidor:

```bash
scp deploy/forextrading-*.service deploy/forextrading-*.timer root@<ip>:/etc/systemd/system/
ssh root@<ip> 'systemctl daemon-reload && systemctl enable --now forextrading-heartbeat.timer'
```

- `forextrading-heartbeat.timer` + `.service`: corre `forextrading trade --confirm` cada 15 minutos (oneshot). Idempotente — si ya hay una posición abierta que coincide con la señal, o la señal es HOLD, no hace nada; solo abre/cierra cuando `decide_trade_action` lo indica.
- Sin kill-switch ni `bot_state` todavía (a diferencia de `autotrading-heartbeat`) — fase 1 de despliegue: correr solo, sin control remoto. El bot de Telegram (pausa/resume/settings) es la fase siguiente.
