"""
WorkerManager : lance et pilote des workers persistants (un par technique deep).

Chaque worker charge son modele + le cache targetlist UNE fois et reste en vie ;
on lui envoie des captures a scorer via un protocole JSON stdin/stdout. Cela
elimine le rechargement du modele a chaque version (gros gain pour les 3
techniques deep). Les techniques rapides (emd/visualphishnet/phishzoo) restent
sur le chemin sous-processus (deja rapides) : elles n'ont pas de worker ici.
"""
import os
import sys
import json
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)


def envpy(env):
    # CONDA_ROOT: conda installation holding the env_* environments
    return os.path.join(os.environ.get("CONDA_ROOT", os.path.expanduser("~/miniconda3")), "envs", env, "bin", "python")


# techniques disposant d'un worker persistant (les 3 deep)
WORKERS = {
    "phishpedia": {
        "env": "env_phishpedia",
        "cwd": os.path.join(REPO, "code", "reproduce_phishpedia"),
        "script": "worker_phishpedia.py",
        "args": ["-targetlist=../../data/targetlist/expand277",
                 "-siamese_weights=models/bit.pth.tar"]},
    "phishintention": {
        "env": "env_phishintention",
        "cwd": os.path.join(REPO, "code", "reproduce_phishintention"),
        "script": "worker_phishintention.py",
        "args": ["-expand=N"]},
    "involution": {
        "env": "env_involution",
        "cwd": os.path.join(REPO, "code", "Involution", "involution_paddlepaddle"),
        "script": "worker_involution.py",
        "args": ["-targetlist=../../../data/targetlist/expand277"]},
}


class Worker:
    def __init__(self, tech, log=None):
        spec = WORKERS[tech]
        self.tech = tech
        self._log = open(log, "a") if log else subprocess.DEVNULL
        self.p = subprocess.Popen(
            [envpy(spec["env"]), spec["script"]] + spec["args"],
            cwd=spec["cwd"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=self._log, text=True, bufsize=1)

    def score(self, screenshot, brand, domain):
        if self.p.poll() is not None:
            return {"error": "worker_dead", "flagged": False}
        try:
            self.p.stdin.write(json.dumps({
                "screenshot": os.path.abspath(screenshot),
                "brand": brand, "domain": domain}) + "\n")
            self.p.stdin.flush()
            line = self.p.stdout.readline()
            if not line:
                return {"error": "worker_no_response", "flagged": False}
            return json.loads(line)
        except Exception as e:
            return {"error": f"worker_io:{e}", "flagged": False}

    def close(self):
        try:
            self.p.stdin.write(json.dumps({"cmd": "quit"}) + "\n")
            self.p.stdin.flush()
            self.p.wait(timeout=10)
        except Exception:
            self.p.kill()
        if self._log not in (None, subprocess.DEVNULL):
            self._log.close()


class WorkerManager:
    """Lance des workers pour les techniques demandees qui en ont un."""
    def __init__(self, techniques, log=None):
        self.workers = {}
        for t in techniques:
            if t in WORKERS:
                try:
                    self.workers[t] = Worker(t, log=log)
                except Exception as e:
                    print(f"[workers] impossible de lancer {t}: {e}", file=sys.stderr)

    def has(self, tech):
        return tech in self.workers

    def score(self, tech, screenshot, brand, domain):
        return self.workers[tech].score(screenshot, brand, domain)

    def close_all(self):
        for w in self.workers.values():
            w.close()
        self.workers = {}
