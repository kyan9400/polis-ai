FROM nginxinc/nginx-unprivileged:alpine@sha256:b5047b9b76845eac124358373c6852377c52e4b05834a47647e955dd91cb8f1e
USER 0
RUN apk upgrade --no-cache && apk del curl
COPY nginx.conf /etc/nginx/nginx.conf
COPY dist/ /srv/polis/
USER 101:101
ENTRYPOINT ["nginx","-g","daemon off;"]
