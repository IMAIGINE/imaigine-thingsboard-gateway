# Running the gateway against a plain MQTT broker (Mosquitto)

This fork can publish to any MQTT broker instead of ThingsBoard, keeping the
ThingsBoard gateway MQTT protocol as the payload contract. Enable it by
setting `thingsboard.topicPrefix` (or the `TB_GW_TOPIC_PREFIX` environment
variable). Leave it empty and the gateway behaves exactly like upstream.

See `thingsboard_gateway/config/tb_gateway.mosquitto.example.json`.

## Topics

With `"topicPrefix": "gw/<gatewayId>"` every topic is rewritten at the MQTT
client boundary (`thingsboard_gateway/gateway/topic_prefix.py`):

| Direction | On the broker | ThingsBoard topic |
|---|---|---|
| gateway → platform | `gw/<gatewayId>/up/v1/gateway/telemetry` | `v1/gateway/telemetry` |
| | `gw/<gatewayId>/up/v1/gateway/{attributes,connect,disconnect,rpc}` | `v1/gateway/...` |
| | `gw/<gatewayId>/up/v1/devices/me/...` (gateway statistics, RPC requests) | `v1/devices/me/...` |
| platform → gateway | `gw/<gatewayId>/down/v1/gateway/rpc` | `v1/gateway/rpc` |
| | `gw/<gatewayId>/down/v1/gateway/attributes` | `v1/gateway/attributes` |
| | `gw/<gatewayId>/down/v1/devices/me/rpc/{request,response}/<id>` | same |

Why the split: ThingsBoard never echoes a client's own publishes back to it;
a plain broker does, and the gateway subscribes to topics it also publishes
on. Publishing only under `up/` and subscribing only under `down/` removes
the echo. The per-gateway prefix keeps gateways from seeing each other's
traffic; make `<gatewayId>` the MQTT username and enforce it on the broker:

```
# mosquitto acl
user bms-backend
topic readwrite gw/#
pattern readwrite gw/%u/#
```

## Session limits

On connect the gateway asks ThingsBoard for its session limits
(`getSessionLimits`) and does not consider itself connected until it gets an
answer. A plain broker never answers, so with a prefix configured the gateway
skips the wait and applies the rate limits from `tb_gateway.json`. Set them
explicitly: against a non-ThingsBoard host the defaults are "no limit".

## Not available without ThingsBoard

Remote configuration, remote shell and remote logging are ThingsBoard
features; keep `remoteConfiguration` and `remoteShell` off and manage the
configuration files directly.
