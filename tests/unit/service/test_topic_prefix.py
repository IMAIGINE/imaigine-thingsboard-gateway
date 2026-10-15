import unittest

from thingsboard_gateway.gateway.topic_prefix import apply_topic_prefix, normalize_prefix, TopicPrefixer


class FakeMessage:
    def __init__(self, topic):
        self._topic = topic.encode('utf-8')

    @property
    def topic(self):
        return self._topic.decode('utf-8')

    @topic.setter
    def topic(self, value):
        self._topic = value


class FakePahoClient:
    def __init__(self):
        self.published = []
        self.subscribed = []
        self.unsubscribed = []
        self.received = []
        self.on_message = self._on_message

    def publish(self, topic, payload=None, qos=0, retain=False, properties=None):
        self.published.append(topic)
        return topic

    def subscribe(self, topic, qos=0, options=None, properties=None):
        self.subscribed.append(topic)
        return topic

    def unsubscribe(self, topic, properties=None):
        self.unsubscribed.append(topic)
        return topic

    def _on_message(self, client, userdata, message):
        self.received.append(message.topic)


class TestNormalizePrefix(unittest.TestCase):
    def test_empty_values_disable_prefix(self):
        for value in (None, '', '   ', '/', '//'):
            self.assertEqual(normalize_prefix(value), '')

    def test_adds_single_trailing_slash(self):
        self.assertEqual(normalize_prefix('gw/acme-hq-gw1'), 'gw/acme-hq-gw1/')
        self.assertEqual(normalize_prefix('/gw/acme-hq-gw1/'), 'gw/acme-hq-gw1/')

    def test_rejects_wildcards(self):
        with self.assertRaises(ValueError):
            normalize_prefix('gw/+')
        with self.assertRaises(ValueError):
            normalize_prefix('gw/#')


class TestTopicPrefixer(unittest.TestCase):
    def setUp(self):
        self.prefixer = TopicPrefixer('gw/g1')

    def test_directions(self):
        self.assertEqual(self.prefixer.outbound('v1/gateway/telemetry'), 'gw/g1/up/v1/gateway/telemetry')
        self.assertEqual(self.prefixer.subscription('v1/gateway/rpc'), 'gw/g1/down/v1/gateway/rpc')
        self.assertEqual(self.prefixer.inbound('gw/g1/down/v1/gateway/rpc'), 'v1/gateway/rpc')

    def test_inbound_leaves_foreign_topics_alone(self):
        self.assertEqual(self.prefixer.inbound('gw/g2/down/v1/gateway/rpc'), 'gw/g2/down/v1/gateway/rpc')


class TestApplyTopicPrefix(unittest.TestCase):
    def setUp(self):
        self.client = FakePahoClient()

    def test_empty_prefix_leaves_client_untouched(self):
        original_publish = self.client.publish
        self.assertIsNone(apply_topic_prefix(self.client, ''))
        self.assertEqual(self.client.publish, original_publish)
        self.client.publish('v1/gateway/telemetry', '{}')
        self.assertEqual(self.client.published, ['v1/gateway/telemetry'])

    def test_publish_goes_up(self):
        apply_topic_prefix(self.client, 'gw/g1')
        self.client.publish('v1/gateway/telemetry', '{}', qos=1)
        self.client.publish(topic='v1/devices/me/rpc/request/1', payload='{}')
        self.assertEqual(self.client.published, ['gw/g1/up/v1/gateway/telemetry',
                                                 'gw/g1/up/v1/devices/me/rpc/request/1'])

    def test_subscribe_goes_down_in_every_paho_form(self):
        apply_topic_prefix(self.client, 'gw/g1')
        self.client.subscribe('v1/gateway/rpc', 1)
        self.client.subscribe(topic='v1/devices/me/rpc/request/+', qos=1)
        self.client.subscribe(('v1/gateway/attributes', 1))
        self.client.subscribe([('v1/devices/me/attributes', 1)])
        self.assertEqual(self.client.subscribed, ['gw/g1/down/v1/gateway/rpc',
                                                  'gw/g1/down/v1/devices/me/rpc/request/+',
                                                  ('gw/g1/down/v1/gateway/attributes', 1),
                                                  [('gw/g1/down/v1/devices/me/attributes', 1)]])

    def test_unsubscribe_goes_down(self):
        apply_topic_prefix(self.client, 'gw/g1')
        self.client.unsubscribe('v1/gateway/rpc')
        self.client.unsubscribe(['v1/gateway/attributes'])
        self.assertEqual(self.client.unsubscribed, ['gw/g1/down/v1/gateway/rpc',
                                                    ['gw/g1/down/v1/gateway/attributes']])

    def test_received_topic_is_restored_before_dispatch(self):
        apply_topic_prefix(self.client, 'gw/g1')
        self.client.on_message(self.client, None, FakeMessage('gw/g1/down/v1/gateway/rpc'))
        self.assertEqual(self.client.received, ['v1/gateway/rpc'])

    def test_own_publish_can_never_match_own_subscription(self):
        """The echo trap: a plain broker delivers a client's own publishes back to it."""
        apply_topic_prefix(self.client, 'gw/g1')
        for topic in ('v1/devices/me/attributes', 'v1/devices/me/rpc/request/1', 'v1/gateway/rpc',
                      'v1/gateway/attributes'):
            self.client.publish(topic, '{}')
            self.client.subscribe(topic)
        self.assertTrue(set(self.client.published).isdisjoint(self.client.subscribed))

    def test_applying_twice_does_not_double_prefix(self):
        apply_topic_prefix(self.client, 'gw/g1')
        apply_topic_prefix(self.client, 'gw/g1')
        self.client.publish('v1/gateway/telemetry', '{}')
        self.assertEqual(self.client.published, ['gw/g1/up/v1/gateway/telemetry'])


if __name__ == '__main__':
    unittest.main()
