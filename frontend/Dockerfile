# Multi-stage: build the static bundle with Node, then serve it with a
# minimal nginx image - the Node toolchain never ships in the final image.
FROM node:22-alpine AS build

WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

COPY . .
# VITE_API_BASE_URL is baked in at build time (Vite is a static-site
# builder - env vars are read at `npm run build`, not at container
# startup). Override it with --build-arg for a different backend URL.
# VITE_API_BASE_URL is baked in at build time (Vite is a static-site
# builder - env vars are read at `npm run build`, not at container
# startup). Default is empty, which makes the frontend call relative
# paths like /api/v1/... - nginx.conf then proxies those to the backend
# container on the same origin, avoiding CORS entirely in production.
# Override with --build-arg VITE_API_BASE_URL=https://api.example.com
# if the frontend and backend are served from different origins.
ARG VITE_API_BASE_URL=
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
RUN npm run build

FROM nginx:1.27-alpine AS runtime
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD wget -qO- http://localhost/ || exit 1

EXPOSE 80
