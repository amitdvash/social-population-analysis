# Production image: builds the page, then nginx serves it. Used only by
# docker-compose.prod.yml; development runs the Vite dev server instead.
# Node 26 because frontend/.npmrc sets engine-strict.
FROM node:26-alpine AS build
WORKDIR /app
COPY package.json package-lock.json .npmrc ./
RUN npm ci
COPY . .
# VITE_API_URL stays unset: the page calls /api on its own origin (see .env.example).
RUN npm run build

FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
