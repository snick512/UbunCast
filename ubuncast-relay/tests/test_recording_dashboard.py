import json
import unittest

from tests import test_delivery_dashboard as dashboard
from tests.test_viewer_script import JSC


@unittest.skipUnless(JSC, "JavaScriptCore is optional for dashboard behavior tests")
class RecordingDashboardTests(unittest.TestCase):
    evaluate = dashboard.DeliveryDashboardTests.evaluate
    context = dashboard.DeliveryDashboardTests.context

    def test_recording_preferences_and_live_controls_use_saved_settings(self):
        context = self.context()
        self.assertEqual(self.evaluate(context, "nodes['recording-mode'].value").to_string(), "manual")
        self.evaluate(context, "nodes['recording-mode'].value='auto';nodes['recording-tracks'].value='audio';nodes['recording-segment'].value='5';")
        recording = json.loads(self.evaluate(context, "JSON.stringify(collectSettings().recording)").to_string())
        self.assertEqual((recording["mode"], recording["tracks"], recording["segment_minutes"]), ("auto", "audio", 5))
        self.evaluate(context, "renderRecordings({mode:'manual',connected:true,active:false,items:[]});")
        self.assertFalse(self.evaluate(context, "nodes['recording-start'].disabled").to_boolean())
        self.assertTrue(self.evaluate(context, "nodes['recording-stop'].disabled").to_boolean())
        self.evaluate(context, "nodes['recording-start'].onclick();nodes['recording-stop'].onclick();")
        posts = json.loads(self.evaluate(context, "JSON.stringify(posts)").to_string())
        self.assertEqual([row["path"] for row in posts], ["/api/recording/start", "/api/recording/stop"])
        self.evaluate(context, "renderRecordings({mode:'off',connected:true,active:false,items:[]});")
        self.assertTrue(self.evaluate(context, "nodes['recording-start'].disabled").to_boolean())

    def test_complete_archive_has_private_mp4_download_and_interrupted_archive_has_retry(self):
        context = self.context()
        self.evaluate(context, "nodes['recording-list'].replaceChildren=(...rows)=>{globalThis.rows=rows;};document.createElement=tag=>{const node=new Element();node.tag=tag;node.children=[];node.append=(...items)=>node.children.push(...items);return node;};")
        items = [dict(id="a" * 32, filename="broadcast.mp4", started=1, tracks="source", error="", duration=65, bytes=1024, state="ready"),
                 dict(id="b" * 32, filename="interrupted.mp4", started=2, tracks="audio", error="Disk full", duration=5, bytes=1024, state="interrupted")]
        self.evaluate(context, "renderRecordings({mode:'manual',connected:false,items:" + json.dumps(items) + "});")
        href = self.evaluate(context, "rows[0].children[3].children[0].children[0].href").to_string()
        self.assertEqual(href, "/api/recordings/" + "a" * 32 + "/download")
        self.assertEqual(self.evaluate(context, "rows[1].children[3].children[0].children[0].textContent").to_string(), "Combine again")
        self.evaluate(context, "rows[1].children[3].children[0].children[0].onclick();")
        post = json.loads(self.evaluate(context, "JSON.stringify(posts[0])").to_string())
        self.assertEqual(post, {"path": "/api/recordings/combine", "body": {"id": "b" * 32}})
