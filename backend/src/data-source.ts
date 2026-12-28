/**
 * TypeORM DataSource dùng cho CLI migration.
 * Chạy: npx typeorm migration:run -d dist/data-source.js
 *
 * Khi synchronize=false (production), migration kiểm soát schema thay vì TypeORM tự sửa.
 */
import 'reflect-metadata';
import 'dotenv/config';
import { fileURLToPath } from 'node:url';
import { DataSource } from 'typeorm';
export const AppDataSource = new DataSource({
  type: 'postgres',
  host: process.env.DB_HOST ?? 'localhost',
  port: parseInt(process.env.DB_PORT ?? '5432', 10),
  username: process.env.DB_USERNAME ?? 'postgres',
  password: process.env.DB_PASSWORD ?? 'postgres',
  database: process.env.DB_NAME ?? 'kiosk_db',
  entities: [fileURLToPath(new URL('./**/*.entity.js', import.meta.url))],
  migrations: ['dist/database/migrations/*.js'],
  synchronize: false,
  logging: true,
});
