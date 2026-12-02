FROM node:22-alpine

WORKDIR /app

COPY package.json ./
RUN npm install --no-audit --no-fund

COPY . .

USER node

EXPOSE 5173

CMD ["npm", "run", "dev"]
