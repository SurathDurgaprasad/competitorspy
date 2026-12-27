import json, unittest
from competitorspy.mailer import Mailer, SendDisabled


class FakeHTTP:
    def __init__(self, status=200):
        self.calls, self.status = [], status

    def __call__(self, url, headers, body):
        self.calls.append((url, headers, json.loads(body)))
        return self.status, '{"id":"m_1"}'


MSG = dict(to="owner@shop.example", subject="Weekly", html="<p>hi</p>", text="hi")


class MailerTest(unittest.TestCase):
    def test_refuses_when_sending_is_off(self):
        m = Mailer({"CS_RESEND_API_KEY": "k", "CS_MAIL_FROM": "r@cs.example"}, http=FakeHTTP())
        with self.assertRaises(SendDisabled):
            m.send(**MSG)

    def test_refuses_without_key(self):
        m = Mailer({"CS_SEND_ENABLED": "1", "CS_MAIL_FROM": "r@cs.example"}, http=FakeHTTP())
        with self.assertRaises(SendDisabled):
            m.send(**MSG)

    def test_sends_through_resend_api(self):
        http = FakeHTTP()
        m = Mailer({"CS_SEND_ENABLED": "1", "CS_RESEND_API_KEY": "k", "CS_MAIL_FROM": "r@cs.example"}, http=http)
        self.assertEqual(m.send(**MSG), "m_1")
        url, headers, body = http.calls[0]
        self.assertEqual(url, "https://api.resend.com/emails")
        self.assertEqual(headers["Authorization"], "Bearer k")
        self.assertEqual(body["to"], ["owner@shop.example"])
        self.assertEqual(body["from"], "r@cs.example")

    def test_allow_list_blocks_other_recipients(self):
        m = Mailer({"CS_SEND_ENABLED": "1", "CS_RESEND_API_KEY": "k", "CS_MAIL_FROM": "r@cs.example",
                    "CS_SEND_ONLY_TO": "me@mine.example"}, http=FakeHTTP())
        with self.assertRaises(SendDisabled):
            m.send(**MSG)

    def test_api_error_raises(self):
        m = Mailer({"CS_SEND_ENABLED": "1", "CS_RESEND_API_KEY": "k", "CS_MAIL_FROM": "r@cs.example"}, http=FakeHTTP(422))
        with self.assertRaises(RuntimeError):
            m.send(**MSG)


if __name__ == "__main__":
    unittest.main()
