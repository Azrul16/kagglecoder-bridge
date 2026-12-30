import json
import os
import unittest
from unittest.mock import patch
import bridge as b


class BridgeTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.req = {"tools":[{"type":"function","function":{"name":"read_file",
            "parameters":{"type":"object","properties":{"path":{"type":"string"}},"required":["path"]}}}]}
        self.raw = '{"name":"read_file","arguments":{"path":"main.py"}}'

    def convert(self, text):
        self.result = dict(id="sample",created=1,choices=[dict(finish_reason="stop",
            message=dict(role="assistant",content=text))])
        b.normalize(self.req,self.result,"test")
        return self.result["choices"][0]["message"]

    def test_formats(self):
        for fmt in ("{}", "<tools>{}</tools>", "<tool_call>{}</tool_call>"):
            call = self.convert(fmt.format(self.raw))["tool_calls"][0]
            self.assertEqual(json.loads(call["function"]["arguments"]),{"path":"main.py"})
            chunks = list(b.events(self.result,False))
            self.assertEqual(chunks[1]["choices"][0]["delta"]["tool_calls"][0]["id"],call["id"])
            self.assertEqual(chunks[-1]["choices"][0]["finish_reason"],"tool_calls")

    def test_rejected(self):
        for text in ["Example "+self.raw,self.raw.replace("read_file","view"),
                     self.raw.replace('"main.py"','3'), self.raw.replace('"path":','"path":"x","path":'),
                     self.raw.replace("read_file","shell")]:
            self.assertEqual(self.convert(text)["content"],text)
        self.req["tool_choice"]="none"
        self.assertEqual(self.convert(self.raw)["content"],self.raw)

    def test_create_opt_in(self):
        self.req["tools"][0]["function"]=dict(name="create_file",parameters=dict(type="object",
            properties={x:dict(type="string") for x in ("filePath","content")},required=["filePath","content"]))
        text=json.dumps(dict(name="create",arguments=dict(path="demo.txt",file_text="hello")))
        self.assertEqual(self.convert(text)["content"],text)
        os.environ["BRIDGE_ALLOW_TEXT_EDITS"]="1"
        f=self.convert(text)["tool_calls"][0]["function"]
        self.assertEqual(json.loads(f["arguments"]),dict(filePath="demo.txt",content="hello"))

    def test_settings(self):
        os.environ.update(NGROK_DOMAIN="demo.example.org",NGROK_AUTHTOKEN="dummy",OLLAMA_PROXY_TOKEN="x"*40)
        self.assertEqual(b._settings()[0],"https://demo.example.org")
        self.assertNotIn("OLLAMA_PROXY_TOKEN",b._env())
        os.environ["NGROK_DOMAIN"]="https://example.org/invalid"
        with self.assertRaises(ValueError):
            b._settings()


class ProxyTests(unittest.TestCase):
    def setUp(self):
        import types
        import threading
        import http.server
        self.owner = types.SimpleNamespace(instance="mock",model="demo",key="mock",
            agent_model="adapted",url="http://127.0.0.1",live=lambda:True,stopped=False)
        server=http.server.ThreadingHTTPServer(("127.0.0.1",0),b.handler_for(self.owner))
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port=server.server_port

    def request(self,path,key="mock",body=None):
        import http.client
        conn=http.client.HTTPConnection("127.0.0.1",self.port,timeout=4)
        self.addCleanup(conn.close)
        conn.request("POST" if body else "GET",path,json.dumps(body) if body else None,
                     {"Authorization":"Bearer "+key})
        r=conn.getresponse()
        return r.status,r.read()

    def test_routes(self):
        self.assertEqual(self.request("/v1/models","bad")[0],401)
        self.assertEqual(self.request("/api/pull")[0],404)
        self.assertEqual(json.loads(self.request("/v1/models")[1])["data"][0]["id"],"demo")

    def test_sse(self):
        import io
        def fake(req,timeout):
            self.assertFalse(req.has_header("Authorization"))
            self.assertFalse(json.loads(req.data)["stream"])
            msg=dict(content='{"name":"view","arguments":{"path":"test.py"}}')
            response=io.BytesIO(json.dumps(dict(created=1,id="demo",choices=[
                dict(message=msg,finish_reason="stop")])).encode())
            response.status=200
            return response
        tool=dict(type="function",function=dict(name="view",parameters=dict(
            type="object",properties=dict(path=dict(type="string")),required=["path"])))
        with patch.object(b.local_http,"open",fake):
            code,data=self.request("/v1/chat/completions",body=dict(stream=True,messages=[],tools=[tool]))
        self.assertEqual(code,200)
        self.assertIn(b'"tool_calls"',data)
        self.assertTrue(data.endswith(b"data: [DONE]"+bytes([10,10])))
