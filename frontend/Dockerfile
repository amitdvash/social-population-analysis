# Production image: builds the page, then nginx serves it. Used by docker-compose.prod.yml
# and docker-compose.local.yml; development runs the Vite dev server instead.
# Node 26 because frontend/.npmrc sets engine-strict. Both base images are pinned to an
# exact version so a rebuild never changes them on its own.
FROM node:26.15.0-alpine AS build
WORKDIR /app
COPY package.json package-lock.json .npmrc ./
RUN npm ci
COPY . .
# VITE_API_URL stays unset: the page calls /api on its own origin (see .env.example).
RUN npm run build

FROM nginx:1.30.9-alpine
COPY --from=build /app/dist /usr/share/nginx/html
