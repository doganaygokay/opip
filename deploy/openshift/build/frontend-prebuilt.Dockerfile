# Frontend image from an interface built outside the cluster (npm run build on a computer that reaches
# the npm registry). Used when build pods cannot download npm packages. Context: a folder with this
# file as Dockerfile, nginx/ and dist/ of frontend; scripts/build-frontend-openshift.ps1 prepares it.
# Same as the runtime stage of frontend/Dockerfile; keep the two in step.
ARG NGINX_IMAGE=docker.io/nginxinc/nginx-unprivileged:1.30.6-alpine3.24
FROM ${NGINX_IMAGE}
ENV NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1 \
    OPIP_BACKEND_UPSTREAM=backend:8000
COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY dist /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=5 \
    CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8080/healthz"]
