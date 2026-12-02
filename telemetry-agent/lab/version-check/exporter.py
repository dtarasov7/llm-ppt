from http.server import BaseHTTPRequestHandler, HTTPServer
class Exporter(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'version_lab_requests_total 42\n')
HTTPServer(('0.0.0.0', 8000), Exporter).serve_forever()
