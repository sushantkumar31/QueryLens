"""Offline validation adapter for a specific local GGUF. No service dependencies added."""

import hashlib
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import llama_cpp
import psutil

from scripts.evaluate_assistant import evaluate

digest = "2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d"


def main():
    path = Path(sys.argv[1])
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError("Unexpected model digest")
    model = llama_cpp.Llama(
        model_path=str(path),
        n_threads=2,
        n_threads_batch=2,
        n_ctx=2048,
        n_gpu_layers=0,
        seed=42,
        verbose=False,
    )
    observations = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            size = int(self.headers.get("Content-Length", "0"))
            if self.path != "/api/generate" or not 0 < size <= 16384:
                self.send_error(400)
                return
            body = json.loads(self.rfile.read(size))
            maximum = body["format"]["properties"]["choice"]["maximum"]
            if maximum not in (0, 1, 2):
                self.send_error(400)
                return
            grammar = llama_cpp.LlamaGrammar.from_string(
                'root ::= "{\\"choice\\":" [0-' + str(maximum) + '] "}"', verbose=False
            )
            prompt = (
                "<|im_start|>system\n"
                + body["system"]
                + "<|im_end|>\n<|im_start|>user\n"
                + body["prompt"]
                + "<|im_end|>\n<|im_start|>assistant\n"
            )
            reply = model(prompt, temperature=0, max_tokens=32, grammar=grammar)
            output = reply["choices"][0]["text"]
            observations.append(
                {
                    "candidates": maximum + 1,
                    "generated": output,
                    "usage": reply["usage"],
                }
            )
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"response": output}).encode())

    os.environ["QL_OLLAMA_MODEL"] = "smollm2-audit"
    with HTTPServer(("127.0.0.1", 11434), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            data = evaluate()
        finally:
            server.shutdown()
            thread.join()
    data.update(
        model="SmolLM2-135M-Instruct-Q4_K_M",
        sha256=digest,
        backend="llama-cpp-python " + llama_cpp.__version__,
        outputs=observations,
        rss_bytes=psutil.Process().memory_info().rss,
    )
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
