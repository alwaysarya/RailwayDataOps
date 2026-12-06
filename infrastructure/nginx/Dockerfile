# Build the React SPA from source, then serve it with nginx in front of the
# Flask/Waitress backend (see docker-compose.yml).

FROM node:22-alpine AS spa

WORKDIR /spa

# Install dependencies from the lockfile for a reproducible build.
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./

# Public Supabase configuration is baked into the SPA bundle at build time.
ARG VITE_SUPABASE_URL=
ARG VITE_SUPABASE_ANON_KEY=
ENV VITE_SUPABASE_URL=$VITE_SUPABASE_URL \
    VITE_SUPABASE_ANON_KEY=$VITE_SUPABASE_ANON_KEY

RUN npm run build

FROM nginx:1.27-alpine

# nginx.conf is also bind-mounted by docker-compose for easy edits; copying it
# keeps the image usable on its own.
COPY infrastructure/nginx/nginx.conf /etc/nginx/nginx.conf
COPY --from=spa /spa/dist /usr/share/nginx/html

EXPOSE 80

# Fails when the proxied backend is unreachable (nginx answers 502).
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD wget -q -O /dev/null http://127.0.0.1/health || exit 1
