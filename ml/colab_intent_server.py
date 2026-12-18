"""Serveur d'intention XLM-R (127.0.0.1 uniquement ; exposé seulement via le proxy à jeton : POST /intent {"text": "..."} -> {"label","confidence","top":[[label,p],...]} ; POST /embed {"texts":[...]} -> {"vectors":[[...]]} pour l'entropie sémantique).
Usage : python intent_server.py <dossier best_model> <port> <max_len> [hôte=127.0.0.1]
(sur PC Windows + Docker Desktop : hôte 0.0.0.0 pour que le conteneur backend l'atteigne via host.docker.internal ; pare-feu : réseau privé uniquement)"""
import http.server, socketserver, json, sys, threading, torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer
path, port, max_len = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
host = sys.argv[4] if len(sys.argv) > 4 else "127.0.0.1"
dev = "cuda" if torch.cuda.is_available() else "cpu"
tok = AutoTokenizer.from_pretrained(path)
m = AutoModelForSequenceClassification.from_pretrained(path, torch_dtype=torch.float32).to(dev).eval()
lock = threading.Lock()
EMB = {}                                   # modèle d'embeddings (entropie sémantique), chargé à la demande
EMB_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


def embed(texts):
    if not EMB:
        from transformers import AutoModel
        EMB["tok"] = AutoTokenizer.from_pretrained(EMB_NAME); EMB["m"] = AutoModel.from_pretrained(EMB_NAME).to(dev).eval()
    enc = {k: v.to(dev) for k, v in EMB["tok"](texts, return_tensors="pt", truncation=True, max_length=256, padding=True).items()}
    with lock, torch.no_grad():
        h = EMB["m"](**enc).last_hidden_state
        mask = enc["attention_mask"].unsqueeze(-1).float()
        v = (h * mask).sum(1) / mask.sum(1).clamp(min=1)           # mean pooling
        v = torch.nn.functional.normalize(v, dim=-1)
    return [[round(float(x), 5) for x in r] for r in v.cpu()]


class H(http.server.BaseHTTPRequestHandler):
    def _send(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        if self.path == "/ping": return self._send(200, {"ok": True, "device": dev})
        self._send(404, {})

    def do_POST(self):
        if self.path == "/embed":
            try:
                n = int(self.headers.get("Content-Length", 0))
                if n <= 0 or n > 20000: return self._send(413, {"error": "bad size"})
                texts = [str(t)[:1500] for t in json.loads(self.rfile.read(n))["texts"]][:10]
                return self._send(200, {"vectors": embed(texts)})
            except Exception as e:
                return self._send(400, {"error": type(e).__name__})
        if self.path != "/intent": return self._send(404, {})
        try:
            n = int(self.headers.get("Content-Length", 0))
            if n <= 0 or n > 4000: return self._send(413, {"error": "bad size"})
            text = str(json.loads(self.rfile.read(n))["text"])[:1000]
            enc = {k: v.to(dev) for k, v in tok(text, return_tensors="pt", truncation=True, max_length=max_len).items()}
            with lock, torch.no_grad():
                pr = torch.softmax(m(**enc).logits[0].float(), -1).cpu()
            idx = pr.argsort(descending=True)[:3].tolist()
            top = [[m.config.id2label[i], round(float(pr[i]), 4)] for i in idx]
            self._send(200, {"label": top[0][0], "confidence": top[0][1], "top": top})
        except Exception as e:
            self._send(400, {"error": type(e).__name__})

    def log_message(self, *a): pass


class S(socketserver.ThreadingMixIn, http.server.HTTPServer): daemon_threads = True


print("intent server prêt sur", dev, host, port, flush=True)
S((host, port), H).serve_forever()
