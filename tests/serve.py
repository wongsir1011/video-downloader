"""Android 測試用的影片伺服器：python tests/serve.py <資料夾>"""
import functools
import http.server
import sys
import time


class Handler(http.server.SimpleHTTPRequestHandler):
    def copyfile(self, source, output):
        try:
            while block := source.read(65536):
                output.write(block)
                if "slow" in self.path:
                    time.sleep(0.5)
        except OSError:
            pass


http.server.ThreadingHTTPServer(
    ("127.0.0.1", 8791), functools.partial(Handler, directory=sys.argv[1])).serve_forever()
