# Stage 1: Build the Next.js app
FROM node:20-alpine AS builder
WORKDIR /app

# Install deps first for better caching
COPY package*.json ./
RUN npm ci --include=dev

# Copy the rest and build
COPY . .
RUN npm run build

# Stage 2: Run the Next.js app
FROM node:20-alpine
WORKDIR /app
ENV NODE_ENV=production

RUN apk add --no-cache curl wget

# Bring in built app
COPY --from=builder /app ./

EXPOSE 3000
CMD ["npm", "start"]
