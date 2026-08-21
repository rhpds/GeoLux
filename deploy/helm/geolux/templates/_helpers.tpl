{{- define "geolux.fullname" -}}
{{- printf "%s-geolux" .Release.Name | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "geolux.labels" -}}
app: geolux
app.kubernetes.io/name: geolux
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" }}
{{- end -}}

{{- define "geolux.selectorLabels" -}}
app: geolux
app.kubernetes.io/name: geolux
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}

{{- define "geolux.serviceAccountName" -}}
{{- if .Values.serviceAccount.create -}}
{{- .Values.serviceAccount.name | default (include "geolux.fullname" .) -}}
{{- else -}}
{{- required "serviceAccount.name is required when serviceAccount.create=false" .Values.serviceAccount.name -}}
{{- end -}}
{{- end -}}

{{- define "geolux.secretName" -}}
{{- required "secrets.existingSecret is required" .Values.secrets.existingSecret -}}
{{- end -}}

{{- define "geolux.oauthServingCertSecretName" -}}
{{- .Values.oauth.servingCertSecretName | default (printf "%s-tls" (include "geolux.fullname" .)) -}}
{{- end -}}

{{- define "geolux.image" -}}
{{- if .Values.image.digest -}}
{{- printf "%s@%s" .Values.image.repository .Values.image.digest -}}
{{- else -}}
{{- printf "%s:%s" .Values.image.repository (required "image.tag or image.digest is required" .Values.image.tag) -}}
{{- end -}}
{{- end -}}
