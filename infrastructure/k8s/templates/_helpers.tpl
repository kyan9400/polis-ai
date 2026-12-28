{{- define "polis.image" -}}
{{- $hash := index .root.Values.digests .name | default "" -}}
{{- if not (regexMatch "^sha256:[0-9a-f]{64}$" $hash) }}{{ fail (printf "Нужен digest образа %s" .name) }}{{ end -}}
{{- printf "%s/polis-%s@%s" .root.Values.registry .name $hash -}}
{{- end -}}

{{- define "polis.pod" -}}
{{- $svc := .svc -}}
{{- $name := .name -}}
{{- $v := .root.Values -}}
automountServiceAccountToken: false
enableServiceLinks: false
terminationGracePeriodSeconds: 45
{{- if $v.pullSecret }}
imagePullSecrets: [{name: {{ $v.pullSecret | quote }}}]
{{- end }}
securityContext:
  runAsNonRoot: true
  runAsUser: {{ default 10001 $svc.uid }}
  runAsGroup: {{ default 10001 $svc.uid }}
  fsGroup: {{ default 10001 $svc.uid }}
  seccompProfile: {type: RuntimeDefault}
containers:
  - name: {{ $name }}
    image: {{ include "polis.image" (dict "root" .root "name" $svc.image) | quote }}
    imagePullPolicy: IfNotPresent
    securityContext:
      allowPrivilegeEscalation: false
      readOnlyRootFilesystem: true
      capabilities: {drop: ["ALL"]}
    {{- if $svc.args }}
    command: {{ $svc.args | toJson }}
    {{- end }}
    env:
      - {name: POLIS_SEED_DEMO, value: "0"}
      - {name: POLIS_REQUIRE_REDIS, value: "1"}
      {{- if eq $name "backup" }}
      - {name: RESTIC_REPOSITORY, value: {{ $v.backup.repository | quote }}}
      - {name: GOMAXPROCS, value: "2"}
      {{- end }}
      {{- if and $v.hooks.enabled (has $name (list "hooks" "workflow")) }}
      - {name: POLIS_HOOK_DEPARTMENT, value: {{ required "Укажите отдел" $v.hooks.department | quote }}}
      - {name: POLIS_HOOK_URL, value: {{ required "Укажите адрес" $v.hooks.url | quote }}}
      - {name: POLIS_HOOK_FROM, value: {{ required "Укажите начало доставки" $v.hooks.since | quote }}}
      {{- end }}
    {{- if $svc.port }}
    ports: [{name: http, containerPort: {{ $svc.port }}}]
    {{- if ne $name "exporter" }}
    readinessProbe:
      httpGet: {port: http, path: {{ ternary "/ready" "/healthz" (eq $name "api") }}}
      timeoutSeconds: 7
      periodSeconds: 15
    livenessProbe:
      httpGet: {port: http, path: {{ ternary "/live" "/healthz" (eq $name "api") }}}
      initialDelaySeconds: 25
      timeoutSeconds: 4
      periodSeconds: 20
    {{- else }}
    readinessProbe:
      httpGet: {port: http, path: /metrics}
      timeoutSeconds: 12
      periodSeconds: 60
    {{- end }}
    {{- end }}
    resources:
      requests: {cpu: 100m, memory: 128Mi, ephemeral-storage: 64Mi}
      limits: {cpu: "1", memory: 768Mi, ephemeral-storage: {{ ternary "22Gi" "512Mi" (eq $name "backup") }}}
    volumeMounts:
      - {name: tmp, mountPath: /tmp}
      {{- if $svc.secrets }}
      - {name: secrets, mountPath: /run/secrets, readOnly: true}
      {{- end }}
volumes:
  - name: tmp
    emptyDir: {sizeLimit: {{ ternary "20Gi" "256Mi" (eq $name "backup") }}}
  {{- if $svc.secrets }}
  - name: secrets
    secret:
      secretName: {{ $v.secret | quote }}
      defaultMode: 288
      items:
        {{- range $svc.secrets }}
        - {key: {{ . }}, path: {{ . }}}
        {{- end }}
  {{- end }}
{{- end }}
