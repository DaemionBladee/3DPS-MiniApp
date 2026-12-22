FROM node:24.22.1-alpine@sha256:06d7adf3e0ef61a13f1d28682726366f97a15aa1888c934d3ecec86c33918b53 AS ui
WORKDIR /ui
COPY miniapp/package*.json ./
RUN npm ci
COPY miniapp/ ./
RUN npm run build

FROM caddy:2-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0
RUN if getcap /usr/bin/caddy | grep -q cap_net_bind_service; then setcap -r /usr/bin/caddy; fi
COPY --from=ui --chown=10001:10001 /ui/dist /srv/ui
COPY --chmod=644 deploy/console/Caddyfile /etc/caddy/Caddyfile
USER 10001:10001
