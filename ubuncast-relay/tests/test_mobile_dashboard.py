import json
import unittest

from tests import test_delivery_dashboard as dashboard
from tests.test_viewer_script import JSC


@unittest.skipUnless(JSC, "JavaScriptCore is optional for dashboard behavior tests")
class MobileDashboardTests(unittest.TestCase):
    evaluate = dashboard.DeliveryDashboardTests.evaluate
    context = dashboard.DeliveryDashboardTests.context

    def test_access_settings_use_scoped_action_and_do_not_change_desktop_settings(self):
        context = self.context()
        self.evaluate(context, "nodes['mobile-network'].value='allowlist';nodes['mobile-networks'].value='10.66.0.0/24';nodes['mobile-password'].value='mobile-publish-password';nodes['mobile-save'].onclick();")
        post = json.loads(self.evaluate(context, "JSON.stringify(posts[0])").to_string())
        self.assertEqual(post["path"], "/api/mobile-admin/settings")
        self.assertEqual(post["body"]["password"], "mobile-publish-password")
        self.assertEqual(post["body"]["settings"]["allowed_networks"], "10.66.0.0/24")
        self.assertNotIn("stream_key", post["body"]["settings"])
        self.assertNotIn("password_hash", post["body"]["settings"])
        self.assertNotIn("transcode", post["body"])

    def test_mobile_tab_enter_key_saves_only_mobile_policy(self):
        context = self.context()
        self.evaluate(context, "tab('mobile');nodes['settings-form'].onsubmit({preventDefault(){}});")
        self.assertTrue(self.evaluate(context, "nodes.savebar.hidden").to_boolean())
        post = json.loads(self.evaluate(context, "JSON.stringify(posts[0])").to_string())
        self.assertEqual(post["path"], "/api/mobile-admin/settings")
