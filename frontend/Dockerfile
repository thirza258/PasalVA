# This file was empty, so `docker compose build frontend` could never work.
FROM node:22-alpine AS build

WORKDIR /app
COPY package.json package-lock.json ./
# Registry timeouts are common in CI and behind proxies; without these a
# transient stall fails the whole build.
RUN npm config set fetch-retries 5 \
    && npm config set fetch-retry-maxtimeout 120000 \
    && npm config set fetch-timeout 600000 \
    && npm ci --no-audit --no-fund

COPY . .
# Requests are relative and proxied by nginx, so no backend URL is baked in.
RUN npm run build

FROM nginx:1.27-alpine

COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD wget -qO- http://localhost/ >/dev/null || exit 1

CMD ["nginx", "-g", "daemon off;"]
