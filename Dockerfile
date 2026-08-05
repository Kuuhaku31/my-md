FROM node:24-alpine AS frontend
WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci
COPY web ./web
RUN npm run build

FROM python:3.12-alpine
WORKDIR /app
COPY app.py ./
COPY --from=frontend /build/dist ./dist
EXPOSE 13304
CMD ["python", "app.py"]
