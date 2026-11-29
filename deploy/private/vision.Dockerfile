FROM node:22-bookworm-slim
WORKDIR /service
COPY --chown=node:node deploy/private/vision-runtime/package.json deploy/private/vision-runtime/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund && mkdir /data && chown node:node /data
COPY --chown=node:node backend/src ./backend/src
COPY --chown=node:node vision-contract.js ./
COPY --chown=node:node deploy/private/vision.mjs ./deploy/private/vision.mjs
USER node
ENV HOME=/tmp
CMD ["node", "deploy/private/vision.mjs"]
