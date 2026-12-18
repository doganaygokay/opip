# syntax=docker/dockerfile:1
ARG NODE_IMAGE=docker.io/library/node:24.24.0-alpine3.25
ARG NGINX_IMAGE=docker.io/nginxinc/nginx-unprivileged:1.30.6-alpine3.24

FROM ${NODE_IMAGE} AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund

# Vite dev server, used by compose.dev.yaml.
FROM deps AS dev
COPY . .
RUN mkdir -p node_modules/.vite node_modules/.vite-temp && chown -R node node_modules/.vite node_modules/.vite-temp
USER node
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --start-period=30s --retries=5 \
    CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8080/"]
CMD ["npm", "run", "dev"]

FROM deps AS test
COPY . .
CMD ["sh", "-c", "npm run lint && npm run typecheck && npm run test"]

FROM deps AS build
COPY . .
RUN npm run build

FROM ${NGINX_IMAGE} AS runtime
ENV NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1 \
    OPIP_BACKEND_UPSTREAM=backend:8000
COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=5 \
    CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8080/healthz"]
