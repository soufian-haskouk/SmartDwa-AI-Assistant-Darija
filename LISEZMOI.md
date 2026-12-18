# Patch abstention (à copier par-dessus le projet, en conservant les chemins)
Remplace/ajoute : backend/app/{config,health,orchestrator,semantic}.py, docker-compose.yml, README.md, docs/abstention_fr.md, ml/*, tests/test_abstention.py.
Puis : `docker compose up --build`. Pour le notebook Colab, utiliser la version régénérée SmartDwa_Ollama_Colab_Tunnel.ipynb (route /embed).
Aucun entraînement requis. 121 tests passent (sandbox).
