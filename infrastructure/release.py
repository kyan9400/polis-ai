"""Сформировать заявку Argo CD без доступа к кластеру и без ключей."""

import json
import re
import sys
from pathlib import Path


def application(repo, revision, digests, host):
    if not re.fullmatch(r"[a-z0-9-]+/polis-ai", repo) or not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("Неверная ссылка на исходный код")
    if set(digests) != {"api", "worker", "web", "tools", "recovery"} or not all(
        re.fullmatch("sha256:[a-f0-9]{64}", value) for value in digests.values()
    ):
        raise ValueError("Неполный набор проверенных образов")
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]+[.][a-z]{2,}", host):
        raise ValueError("Укажите домен стенда")
    return {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Application",
        "metadata": {"name": "polis-stage", "namespace": "argocd"},
        "spec": {
            "project": "polis-stage",
            "source": {
                "repoURL": f"https://github.com/{repo}.git",
                "targetRevision": revision,
                "path": "infrastructure/k8s",
                "helm": {
                    "valuesObject": {
                        "registry": "ghcr.io/" + repo.split("/")[0],
                        "host": host,
                        "digests": digests,
                    }
                },
            },
            "destination": {"server": "https://kubernetes.default.svc", "namespace": "polis-stage"},
            "syncPolicy": {
                "automated": {"prune": False, "selfHeal": True},
                "syncOptions": ["CreateNamespace=false"],
            },
        },
    }


if __name__ == "__main__":
    repo, revision, host, manifest = sys.argv[1:]
    digests = dict(row.split() for row in Path(manifest).read_text().splitlines())
    print(json.dumps(application(repo, revision, digests, host), indent=2))
