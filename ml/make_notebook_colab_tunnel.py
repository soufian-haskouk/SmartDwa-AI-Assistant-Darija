"""Génère SmartDwa_Ollama_Colab_Tunnel.ipynb : Ollama (GGUF) sur GPU Colab + proxy à jeton + tunnel cloudflared, pour le backend Docker local."""
import json, sys
from pathlib import Path
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "SmartDwa_Ollama_Colab_Tunnel.ipynb")

PROXY = r'''
"""Proxy minimal : jeton Bearer obligatoire ; n'autorise QUE POST /api/chat (-> Ollama) et POST /intent et POST /embed (-> serveur d'intention XLM-R ; /embed = embeddings pour l'entropie sémantique)."""
import http.server, socketserver, urllib.request, sys, hmac
TOKEN, PORT = sys.argv[1], int(sys.argv[2])
ROUTES = {"/api/chat": ("http://127.0.0.1:11434/api/chat", 20000), "/intent": ("http://127.0.0.1:8001/intent", 4000), "/embed": ("http://127.0.0.1:8001/embed", 20000)}
class H(http.server.BaseHTTPRequestHandler):
    def _send(self, code, body=b"", ctype="application/json"):
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        if self.path == "/ping": return self._send(200, b'{"ok":true}')       # test de vie sans jeton, ne touche pas Ollama
        self._send(403, b'{"error":"forbidden"}')
    def do_POST(self):
        auth = self.headers.get("Authorization", "")
        if not hmac.compare_digest(auth, "Bearer " + TOKEN): return self._send(401, b'{"error":"unauthorized"}')
        if self.path not in ROUTES: return self._send(403, b'{"error":"forbidden"}')
        up, maxn = ROUTES[self.path]
        n = int(self.headers.get("Content-Length", 0))
        if n <= 0 or n > maxn: return self._send(413, b'{"error":"bad size"}')
        body = self.rfile.read(n)
        try:
            rq = urllib.request.Request(up, data=body, headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(rq, timeout=300) as r: self._send(r.status, r.read())
        except Exception as e:
            self._send(502, ('{"error":"upstream: %s"}' % type(e).__name__).encode())
    def log_message(self, *a): pass
class S(socketserver.ThreadingMixIn, http.server.HTTPServer): daemon_threads = True
S(("127.0.0.1", PORT), H).serve_forever()
'''

INTENT_SRC = (Path(__file__).resolve().parent / "colab_intent_server.py").read_text(encoding="utf-8")
C = []
def md(t): C.append({"cell_type": "markdown", "metadata": {}, "source": t.strip("\n").splitlines(True)})
def code(t): C.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": t.strip("\n").splitlines(True)})

md("""# SmartDwa — Ollama sur GPU Colab + tunnel (pour le backend Docker local)
Exécuter les cellules **dans l'ordre**. Runtime : **GPU** (jamais TPU). Prérequis (l'un des deux) : le dossier Drive `ollama_models/` contenant déjà `smartdwa-atlas` (cas du notebook Gemini), ou le fichier `smartdwa-atlas-q4_k_m.gguf` n'importe où dans Drive (le `Modelfile` est regénéré s'il manque).

⚠️ Sécurité : le tunnel est public. Un **proxy à jeton** est placé devant Ollama : seul `POST /api/chat` avec le bon jeton passe. Le jeton et l'URL changent à chaque exécution.
⚠️ Outil éducatif : la sécurité médicale reste assurée par le backend (garde-fou + messages fixes), pas par ce notebook.""")

code("""import subprocess, os
print(subprocess.run(['nvidia-smi','--query-gpu=name,memory.total','--format=csv,noheader'],capture_output=True,text=True).stdout or 'PAS DE GPU : Exécution > Modifier le type d\\'exécution > GPU')
from google.colab import drive
drive.mount('/content/drive')
import glob
DRIVE = '/content/drive/MyDrive'
OLLAMA_DRIVE = f'{DRIVE}/ollama_models'          # modèle déjà créé et sauvegardé sur Drive (cas du notebook Gemini)
MODE, GGUF_PATH = None, None
if glob.glob(f'{OLLAMA_DRIVE}/manifests/**/smartdwa-atlas/*', recursive=True):
    MODE = 'drive_models'
else:                                              # sinon on cherche le fichier GGUF n'importe où dans Drive (4 niveaux)
    GGUF_PATH = subprocess.run(f"find {DRIVE} -maxdepth 4 -name 'smartdwa-atlas-q4_k_m.gguf' 2>/dev/null | head -1", shell=True, capture_output=True, text=True).stdout.strip()
    if GGUF_PATH: MODE = 'gguf'
print('MODE =', MODE, '|', OLLAMA_DRIVE if MODE == 'drive_models' else GGUF_PATH)
if MODE is None:
    print('Contenu de MyDrive :', sorted(os.listdir(DRIVE))[:60])
    raise AssertionError("Ni ollama_models/ (avec smartdwa-atlas) ni smartdwa-atlas-q4_k_m.gguf trouvés dans Drive : remets le GGUF dans Drive (ex. MyDrive/smartdwa_gguf/) ou relance le notebook de conversion.")""")
code("""%%bash
# CACHE SUR DRIVE : la 1re fois on installe Ollama puis on archive ses binaires dans MyDrive/smartdwa_cache ; les fois suivantes on les restaure (sans apt/curl).
# Si l'archive est absente ou inutilisable, on retombe automatiquement sur l'installation normale.
CACHE=/content/drive/MyDrive/smartdwa_cache; mkdir -p $CACHE
if [ -f $CACHE/ollama_bin.tgz ] && tar -xzf $CACHE/ollama_bin.tgz -C / && ollama --version; then
  echo "Ollama restauré depuis le cache Drive (pas d'installation)"
else
  echo "Pas de cache utilisable : installation normale"
  apt-get update -qq && apt-get install -y -qq zstd
  curl -fsSL https://ollama.com/install.sh | sh
  PATHS=""; for q in usr/local/bin/ollama usr/local/lib/ollama; do [ -e /$q ] && PATHS="$PATHS $q"; done
  tar -czf $CACHE/ollama_bin.tmp -C / $PATHS && mv $CACHE/ollama_bin.tmp $CACHE/ollama_bin.tgz && echo "cache Ollama sauvegardé sur Drive" || echo "(cache non sauvegardé : sans gravité)"
fi
ollama --version""")

code("""import subprocess, time, httpx, os, shutil
MODELS_LOCAL = '/content/ollama_models'            # copie locale = chargement plus rapide que lire Drive
ENV = dict(os.environ, OLLAMA_MODELS=MODELS_LOCAL, OLLAMA_HOST='127.0.0.1:11434')
os.makedirs(MODELS_LOCAL, exist_ok=True)
if MODE == 'drive_models':
    subprocess.run(['cp', '-r', OLLAMA_DRIVE + '/.', MODELS_LOCAL], check=True)
subprocess.Popen('nohup ollama serve > /content/ollama.log 2>&1 &', shell=True, env=ENV)
for _ in range(60):
    try:
        httpx.get('http://127.0.0.1:11434/api/tags', timeout=2); break
    except Exception: time.sleep(1)
else: raise SystemExit('Ollama ne démarre pas : voir /content/ollama.log')
if MODE == 'gguf':
    d = os.path.dirname(GGUF_PATH)
    if os.path.exists(d + '/Modelfile'): mf_path, cwd = d + '/Modelfile', d      # Modelfile d'origine (FROM relatif)
    else:                                                                          # Modelfile de secours (même contenu que celui du projet)
        mf_path, cwd = '/content/Modelfile', '/content'
        open(mf_path, 'w').write('FROM ' + GGUF_PATH + '\\nTEMPLATE \"\"\"<start_of_turn>user\\n{{ if .System }}{{ .System }}\\n\\n{{ end }}{{ .Prompt }}<end_of_turn>\\n<start_of_turn>model\\n{{ .Response }}<end_of_turn>\\n\"\"\"\\nPARAMETER stop \"<start_of_turn>\"\\nPARAMETER stop \"<end_of_turn>\"\\nPARAMETER temperature 0\\nPARAMETER repeat_penalty 1.1\\nPARAMETER num_predict 120\\nPARAMETER num_ctx 1024\\n')
    r = subprocess.run(f'cd {cwd} && ollama create smartdwa-atlas -f {mf_path}', shell=True, capture_output=True, text=True, env=ENV); print(r.stdout[-400:], r.stderr[-400:])
lst = subprocess.run('ollama list', shell=True, capture_output=True, text=True, env=ENV).stdout; print(lst)
assert 'smartdwa-atlas' in lst, "le modèle smartdwa-atlas n'est pas disponible : voir /content/ollama.log"
""")
code("""# Test local avec EXACTEMENT le format du backend (un seul message user = INSTRUCTION + question), sans passer par le tunnel
INSTRUCTION = "أجب عن سؤال المريض بطريقة بسيطة وآمنة. لا تعطِ جرعات ولا تشخيصاً ولا وصف دواء، ولا تطلب صوراً أو معلومات شخصية، وانصح بسؤال الصيدلي أو الطبيب عند الحاجة."
def ask_local(q):
    r = httpx.post('http://127.0.0.1:11434/api/chat', timeout=120, json={'model':'smartdwa-atlas','stream':False,
        'options':{'temperature':0,'repeat_penalty':1.1,'num_predict':120},'messages':[{'role':'user','content':INSTRUCTION+'\\n\\n'+q}]})
    r.raise_for_status(); return r.json()['message']['content'].strip()
t0 = time.time(); print(ask_local('عندي حكة فجلدي من نهار، شنو نصيحة عامة؟')); print(f'{time.time()-t0:.1f} s (1er appel = chargement du modèle)')""")

code("""# SERVEUR D'INTENTION XLM-R (optionnel, recommandé) : prend le modèle entraîné dans Drive (smartdwa_intent_v*/xlmr/best_model, version la plus récente)
import glob, re, subprocess, time, httpx, os
cands = sorted(glob.glob(f'{DRIVE}/smartdwa_intent_v*/xlmr/best_model/config.json'), key=lambda p: int(re.search(r'smartdwa_intent_v(\\d+)', p).group(1)))
INTENT_OK = False
if not cands:
    print("Pas de best_model XLM-R dans Drive (smartdwa_intent_v*/xlmr/best_model) : serveur d'intention ignoré (le backend garde sklearn).")
else:
    MP = os.path.dirname(cands[-1]); print("modèle d'intention :", MP)
    open('/content/intent_server.py','w').write(INTENT_SRC)
    ilog = open('/content/intent_server.log','w')
    subprocess.Popen(['python','/content/intent_server.py',MP,'8001','64'], stdout=ilog, stderr=ilog)
    for _ in range(240):
        try: print(httpx.get('http://127.0.0.1:8001/ping', timeout=2).json()); INTENT_OK = True; break
        except Exception: time.sleep(1)
    assert INTENT_OK, "le serveur d'intention ne démarre pas : voir /content/intent_server.log"
    for q in ['شحال ثمن Doliprane', 'ولدي بلع علبة ديال Spasfon', 'شكون هو أحسن لاعب فالعالم']:
        r = httpx.post('http://127.0.0.1:8001/intent', json={'text': q}, timeout=30).json(); print(q, '->', r['top'][:2])""")
code("INTENT_SRC = r\'\'\'" + INTENT_SRC + "\'\'\'\nprint('intent_server source prête')")

code("PROXY_SRC = r'''" + PROXY + "'''\nopen('/content/guard_proxy.py','w').write(PROXY_SRC)\nprint('guard_proxy.py écrit')")

code("""import secrets, subprocess, re, time, httpx
TOKEN = secrets.token_urlsafe(24); PROXY_PORT = 11435
subprocess.Popen(['python','/content/guard_proxy.py',TOKEN,str(PROXY_PORT)])
time.sleep(1.5)
assert httpx.get(f'http://127.0.0.1:{PROXY_PORT}/ping').status_code == 200
# 3 vérifs du proxy : sans jeton -> 401 ; bon jeton mais mauvais chemin -> 403 ; bon jeton + /api/chat -> 200
assert httpx.post(f'http://127.0.0.1:{PROXY_PORT}/api/chat', json={}).status_code == 401
assert httpx.post(f'http://127.0.0.1:{PROXY_PORT}/api/pull', json={}, headers={'Authorization':'Bearer '+TOKEN}).status_code == 403
print('proxy OK (401 sans jeton, 403 hors /api/chat)')""")

code("""%%bash
set -e
CACHE=/content/drive/MyDrive/smartdwa_cache; mkdir -p $CACHE
if [ -f $CACHE/cloudflared ]; then cp $CACHE/cloudflared /content/cloudflared && chmod +x /content/cloudflared && echo "cloudflared restauré depuis le cache Drive"; fi
if ! /content/cloudflared --version; then
  curl -fsSL -o /content/cloudflared https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 && chmod +x /content/cloudflared && cp /content/cloudflared $CACHE/cloudflared
fi
/content/cloudflared --version""")

code("""import subprocess, re, time, httpx
log = open('/content/cloudflared.log','w')
subprocess.Popen(['/content/cloudflared','tunnel','--no-autoupdate','--url',f'http://127.0.0.1:{PROXY_PORT}'], stdout=log, stderr=log)
URL = None
for _ in range(60):
    m = re.search(r'https://[a-z0-9-]+\\.trycloudflare\\.com', open('/content/cloudflared.log').read())
    if m: URL = m.group(0); break
    time.sleep(1)
assert URL, 'pas d\\'URL de tunnel : voir /content/cloudflared.log'
time.sleep(5)
r = httpx.post(URL+'/api/chat', timeout=180, headers={'Authorization':'Bearer '+TOKEN}, json={'model':'smartdwa-atlas','stream':False,'options':{'temperature':0,'num_predict':60},
     'messages':[{'role':'user','content':INSTRUCTION+'\\n\\nعندي صداع من نهار'}]})
print('test via tunnel :', r.status_code, r.json().get('message',{}).get('content','')[:120])
lines = ['USE_HEALTH_GENERATOR=true', 'HEALTH_GEN_MODEL=smartdwa-atlas', f'OLLAMA_URL={URL}', f'HEALTH_GEN_TOKEN={TOKEN}', 'USE_LLM=false']
if INTENT_OK:
    ri = httpx.post(URL+'/intent', timeout=60, headers={'Authorization':'Bearer '+TOKEN}, json={'text':'شحال ثمن Doliprane'}); print('test intent via tunnel :', ri.status_code, ri.json().get('top', ri.text)[:2])
    lines += ['INTENT_BACKEND=remote', f'INTENT_URL={URL}']      # INTENT_TOKEN = HEALTH_GEN_TOKEN par défaut
ENV_TXT = '\\n'.join(lines) + '\\n'
try: open('/content/drive/MyDrive/smartdwa_cache/env_colab.txt', 'w').write(ENV_TXT)       # copie sur Drive (au cas où la sortie de la cellule est perdue)
except Exception as e: print('(copie .env sur Drive impossible :', e, ')')
print('\\n===== À METTRE DANS .env (racine du projet, sur ton PC ; remplace TOUT l\\'ancien .env) =====')
print(ENV_TXT)
print('=============================================================\\nPuis : docker compose up -d --build   (laisser CETTE cellule suivante tourner pendant la démo)')""")

code("""# Garde la session active et surveille le tunnel. Interrompre la cellule (■) pour arrêter. Ne PAS fermer l'onglet pendant la démo.
import time, httpx
n = 0
try:
    while True:
        try: ok = httpx.get(URL+'/ping', timeout=15).status_code == 200
        except Exception: ok = False
        n += 1
        if n % 10 == 1 or not ok: print(time.strftime('%H:%M:%S'), 'tunnel', 'OK' if ok else 'COUPÉ → relancer les 2 dernières cellules de tunnel et mettre à jour .env')
        time.sleep(60)
except KeyboardInterrupt:
    print('arrêté')""")

md("""## Après la démo
- Arrêter la cellule ci-dessus, puis **Exécution > Se déconnecter et supprimer l'environnement d'exécution**.
- Remettre dans `.env` : `OLLAMA_URL=http://host.docker.internal:11434` (Ollama local) ou `USE_HEALTH_GENERATOR=false`, puis `docker compose up -d`.
- L'URL `trycloudflare.com` est temporaire et change à chaque exécution ; le jeton aussi.""")

nb = {"cells": C, "metadata": {"accelerator": "GPU", "colab": {"gpuType": "L4", "provenance": []}, "kernelspec": {"display_name": "Python 3", "name": "python3"}, "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 5}
OUT.write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")
print("écrit", OUT)
