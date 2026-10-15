#     Copyright 2026. ThingsBoard
#
#     Licensed under the Apache License, Version 2.0 (the "License");
#     you may not use this file except in compliance with the License.
#     You may obtain a copy of the License at
#
#         http://www.apache.org/licenses/LICENSE-2.0
#
#     Unless required by applicable law or agreed to in writing, software
#     distributed under the License is distributed on an "AS IS" BASIS,
#     WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#     See the License for the specific language governing permissions and
#     limitations under the License.

"""Topic namespacing for a plain MQTT broker (e.g. Mosquitto).

ThingsBoard isolates every connection in its own topic space and never echoes
a client's own publishes back to it. A plain broker does neither, so with a
prefix configured every topic is rewritten at the paho boundary:

    publish   v1/gateway/telemetry  ->  <prefix>up/v1/gateway/telemetry
    subscribe v1/gateway/rpc        ->  <prefix>down/v1/gateway/rpc
    receive   <prefix>down/v1/gateway/rpc  ->  v1/gateway/rpc

The gateway only publishes under ``up/`` and only subscribes under ``down/``,
so it never receives its own messages, and the prefix (one per gateway, e.g.
``gw/<gatewayId>/``) keeps gateways from seeing each other's traffic. The
rest of the gateway keeps comparing against the original ThingsBoard topics.

An empty prefix leaves the client untouched (upstream behaviour).
"""

UP = 'up/'
DOWN = 'down/'


def normalize_prefix(prefix):
    if not prefix:
        return ''
    prefix = str(prefix).strip().strip('/')
    if not prefix:
        return ''
    if '+' in prefix or '#' in prefix:
        raise ValueError("Topic prefix must not contain MQTT wildcards: %r" % prefix)
    return prefix + '/'


class TopicPrefixer:
    def __init__(self, prefix):
        self.prefix = normalize_prefix(prefix)

    def outbound(self, topic):
        return self.prefix + UP + topic

    def subscription(self, topic):
        return self.prefix + DOWN + topic

    def inbound(self, topic):
        head = self.prefix + DOWN
        return topic[len(head):] if topic.startswith(head) else topic


def apply_topic_prefix(paho_client, prefix):
    """Wrap ``publish``, ``subscribe``, ``unsubscribe`` and ``on_message`` of a paho client instance.

    Must be called after the TB client has registered its ``on_message`` callback.
    Returns the prefixer, or ``None`` when the prefix is empty.
    """
    if not normalize_prefix(prefix):
        return None
    if getattr(paho_client, '_tb_topic_prefixer', None) is not None:
        return paho_client._tb_topic_prefixer

    prefixer = TopicPrefixer(prefix)
    original_publish = paho_client.publish
    original_subscribe = paho_client.subscribe
    original_unsubscribe = paho_client.unsubscribe
    original_on_message = paho_client.on_message

    def publish(topic=None, *args, **kwargs):
        return original_publish(prefixer.outbound(topic), *args, **kwargs)

    def subscribe(topic=None, *args, **kwargs):
        if isinstance(topic, str):
            topic = prefixer.subscription(topic)
        elif isinstance(topic, tuple):
            topic = (prefixer.subscription(topic[0]),) + tuple(topic[1:])
        elif isinstance(topic, list):
            topic = [(prefixer.subscription(item[0]),) + tuple(item[1:]) for item in topic]
        return original_subscribe(topic, *args, **kwargs)

    def unsubscribe(topic=None, *args, **kwargs):
        if isinstance(topic, str):
            topic = prefixer.subscription(topic)
        elif isinstance(topic, list):
            topic = [prefixer.subscription(item) for item in topic]
        return original_unsubscribe(topic, *args, **kwargs)

    def on_message(client, userdata, message):
        message.topic = prefixer.inbound(message.topic).encode('utf-8')
        if original_on_message is not None:
            original_on_message(client, userdata, message)

    paho_client.publish = publish
    paho_client.subscribe = subscribe
    paho_client.unsubscribe = unsubscribe
    paho_client.on_message = on_message
    paho_client._tb_topic_prefixer = prefixer
    return prefixer
