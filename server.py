"""REST API Web Server for Technical Jargon Simplifier Dashboard.

Uses Python's standard library http.server — zero external packages required.

Endpoints:
  GET  /                     -> Serves web/index.html
  GET  /web/*                -> Serves static frontend assets
  POST /api/simplify         -> Runs HarnessEngine & returns complete trace
  GET  /api/memory           -> Recalls or searches SQLite memory store
  GET  /api/history          -> Lists previous run output trace JSON files
  GET  /api/health           -> Backend status check
"""

import json
import os
import sys
import urllib.parse
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from typing import Dict, Any

# Ensure workspace root is in sys.path
root_dir = Path(__file__).resolve().parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from config.harness_config import load_config
from harness.engine import HarnessEngine
from memory.memory_store import get_memory_store
from agent.state import LoopState


PORT = int(os.environ.get("PORT", 8000))
WEB_DIR = root_dir / "web"


class DashboardHandler(SimpleHTTPRequestHandler):
    """Custom HTTP Handler serving API endpoints and static web UI files."""

    def translate_path(self, path: str) -> str:
        """Route root request to web/ directory."""
        parsed = urllib.parse.urlparse(path)
        rel_path = parsed.path.lstrip("/")

        if not rel_path or rel_path == "index.html":
            return str(WEB_DIR / "index.html")

        if rel_path.startswith("web/"):
            rel_path = rel_path[4:]

        target = WEB_DIR / rel_path
        if target.exists():
            return str(target)

        return super().translate_path(path)

    def _send_json(self, data: Dict[str, Any], status: int = 200) -> None:
        """Helper to return formatted JSON responses."""
        payload = json.dumps(data, default=str, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_OPTIONS(self) -> None:
        """Handle CORS pre-flight requests."""
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        if path == "/api/health":
            self._send_json({"status": "ok", "service": "Agentic Loop Dashboard API"})
            return

        if path == "/api/memory":
            session_id = query.get("session_id", ["demo_session_1"])[0]
            search_query = query.get("query", [""])[0]
            memory = get_memory_store()

            if search_query:
                results = memory.search(session_id, search_query)
                self._send_json({"session_id": session_id, "query": search_query, "results": results})
            else:
                glossary = memory.recall_all(session_id)
                self._send_json({"session_id": session_id, "glossary": glossary, "count": len(glossary)})
            return

        if path == "/api/history":
            outputs_dir = root_dir / "outputs"
            runs = []
            if outputs_dir.exists():
                for f in sorted(outputs_dir.glob("trace_*.json"), reverse=True)[:10]:
                    try:
                        with open(f, "r", encoding="utf-8") as jf:
                            d = json.load(jf)
                            runs.append({
                                "filename": f.name,
                                "task": d.get("task", "")[:100] + "...",
                                "done": d.get("done"),
                                "iterations": d.get("total_iterations"),
                                "readability": d.get("current_readability")
                            })
                    except Exception:
                        pass
            self._send_json({"recent_runs": runs})
            return

        # Serve static web files
        return super().do_GET()

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/simplify":
            content_len = int(self.headers.get("Content-Length", 0))
            body_bytes = self.rfile.read(content_len)
            try:
                payload = json.loads(body_bytes.decode("utf-8"))
            except Exception as e:
                self._send_json({"error": f"Invalid JSON payload: {str(e)}"}, status=400)
                return

            task = payload.get("task", "").strip()
            if not task:
                self._send_json({"error": "Field 'task' is required."}, status=400)
                return

            target_readability = float(payload.get("target_readability", 8.0))
            session_id = payload.get("session_id", "web_session").strip() or "web_session"
            max_iterations = payload.get("max_iterations")
            if max_iterations is not None:
                max_iterations = int(max_iterations)

            try:
                engine = HarnessEngine(session_id=session_id)
                final_state = engine.run(
                    task=task,
                    target_readability=target_readability,
                    max_iterations=max_iterations,
                )

                # Recall current memory glossary for this session
                memory = get_memory_store()
                glossary = memory.recall_all(session_id)

                # Prefer final_answer, then current_draft, then original task
                raw_output = (
                    final_state.final_answer
                    or (final_state.current_draft if final_state.current_draft else None)
                    or final_state.task
                )

                # Strip diagnostic fallback tags for clean UI display
                import re as _re
                best_output = _re.sub(
                    r"^\[FALLBACK: Iteration cap of \d+ reached\]\s*(Simplified draft so far:\s*)?",
                    "",
                    raw_output
                ).strip()

                response_payload = {
                    "session_id": session_id,
                    "task": final_state.task,
                    "final_answer": best_output,
                    "current_draft": final_state.current_draft,
                    "done": final_state.done,
                    "total_iterations": final_state.iteration,
                    "current_readability": final_state.current_readability,
                    "target_readability": final_state.target_readability,
                    "history": final_state.history,
                    "glossary": glossary,
                    "total_tokens_used": engine.guardrails.total_tokens_used,
                }
                self._send_json(response_payload)
            except Exception as err:
                self._send_json({"error": f"Agent loop error: {str(err)}"}, status=500)
            return

        self._send_json({"error": "Endpoint not found"}, status=404)


def run_server(port: int = PORT) -> None:
    """Start web server."""
    WEB_DIR.mkdir(exist_ok=True)
    server_address = ("", port)
    httpd = HTTPServer(server_address, DashboardHandler)
    print(f"==================================================================")
    print(f"   AGENCY DASHBOARD WEB SERVER STARTED ON PORT {port}")
    print(f"   URL: http://localhost:{port}")
    print(f"==================================================================")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server.")
        httpd.server_close()


if __name__ == "__main__":
    run_server()
