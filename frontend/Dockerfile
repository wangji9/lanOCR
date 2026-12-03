ARG NODE_BASE_IMAGE=docker.m.daocloud.io/library/node:22-bookworm-slim
ARG NGINX_BASE_IMAGE=docker.m.daocloud.io/library/nginx:1.27-alpine

FROM ${NODE_BASE_IMAGE} AS builder
WORKDIR /web

COPY package.json package-lock.json* ./
RUN npm config set registry https://registry.npmmirror.com \
    && npm install

COPY . .
RUN npm run build

FROM ${NGINX_BASE_IMAGE}
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /web/dist /usr/share/nginx/html
RUN mkdir -p /usr/share/nginx/html/fonts

EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
