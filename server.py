"""
零依赖本地服务器。运行：python3 server.py ，然后浏览器打开 http://localhost:8000
只用于本地预览；部署到 GitHub Pages 后可直接用静态页面。
"""
import http.server
import socketserver
import os

PORT = 8000
HERE = os.path.dirname(os.path.abspath(__file__))


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=HERE, **kwargs)

    def log_message(self, fmt, *args):
        pass  # 保持控制台干净


if __name__ == "__main__":
    with socketserver.TCPServer(("", PORT), Handler) as httpd:
        print(f"CAE Copilot running at  http://localhost:{PORT}")
        print("Press Ctrl+C to stop.")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")
