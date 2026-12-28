"""Проверка схем Kubernetes и обязательных ограничений выпуска."""

import re
import sys
from pathlib import Path

import kubernetes_validate
import yaml


def check(path):
    docs = [d for d in yaml.safe_load_all(Path(path).read_text(encoding="utf-8-sig")) if d]
    resources = {(d["kind"], d["metadata"]["name"]): d["spec"] for d in docs}
    assert len(resources) == len(docs)
    for doc in docs:
        kubernetes_validate.validate(doc, "1.33.0", strict=True)
    for (kind, name), spec in resources.items():
        if kind == "CronJob":
            assert spec["concurrencyPolicy"] == "Forbid"
            spec = spec["jobTemplate"]["spec"]
        elif kind not in {"Deployment", "Job"}:
            continue
        pod = spec["template"]["spec"]
        assert not pod["automountServiceAccountToken"]
        assert pod["securityContext"]["runAsNonRoot"] and pod["securityContext"]["runAsUser"] > 0
        assert pod["securityContext"]["seccompProfile"]["type"] == "RuntimeDefault"
        for c in pod["containers"]:
            assert re.fullmatch(r".+@sha256:[0-9a-f]{64}", c["image"]), name
            assert not c["securityContext"]["allowPrivilegeEscalation"]
            assert c["securityContext"]["readOnlyRootFilesystem"]
            assert "ALL" in c["securityContext"]["capabilities"]["drop"]
            assert {"cpu", "memory"} <= set(c["resources"]["limits"])
            assert ("NetworkPolicy", "polis-" + c["name"]) in resources
        assert not any(v.get("hostPath") for v in pod["volumes"])
    assert resources["Ingress", "polis"]["tls"]
    assert resources["HorizontalPodAutoscaler", "api"]["minReplicas"] >= 2
    print("Схемы и ограничения Kubernetes проверены. Ресурсов", len(docs))


if __name__ == "__main__":
    check(sys.argv[1])
