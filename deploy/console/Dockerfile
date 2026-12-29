FROM node:24.22.1-alpine@sha256:06d7adf3e0ef61a13f1d28682726366f97a15aa1888c934d3ecec86c33918b53 AS ui
WORKDIR /ui
COPY miniapp/package*.json ./
RUN npm ci
COPY miniapp/ ./
# Public files can inherit owner-only permissions from an extracted ZIP.
RUN npm run build && chmod -R a+rX /ui/dist

FROM nginx:mainline-alpine@sha256:25a0ee122bb000ec1286aa01f6dd34c8e01fb1a2c730e723398c513093cdc2c8
RUN apk upgrade --no-cache
COPY --from=ui /ui/dist /srv/ui
COPY --chmod=644 deploy/console/nginx.conf /etc/nginx/console.template
USER 10001:10001
ENTRYPOINT ["/bin/sh", "-ec", "envsubst '$TEST_HOST' < /etc/nginx/console.template > /tmp/console.conf && exec nginx -e stderr -c /tmp/console.conf -g 'daemon off;'"]
