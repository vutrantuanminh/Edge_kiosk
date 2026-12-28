/**
 * TypeORM DataSource dùng cho CLI migration.
 * Chạy: npx typeorm migration:run -d dist/data-source.js
 *
 * Khi synchronize=false (production), migration kiểm soát schema thay vì TypeORM tự sửa.
 */
import 'reflect-metadata';
import { DataSource } from 'typeorm';
import { Teacher } from './teachers/teacher.entity.js';
import { Equipment } from './equipments/equipment.entity.js';
import { EquipmentIncident } from './equipments/equipment-incident.entity.js';
import { Transaction } from './transactions/transaction.entity.js';
import { TransactionItem } from './transactions/transaction-item.entity.js';

export const AppDataSource = new DataSource({
  type: 'postgres',
  host: process.env.DB_HOST ?? 'localhost',
  port: parseInt(process.env.DB_PORT ?? '5432', 10),
  username: process.env.DB_USERNAME ?? 'postgres',
  password: process.env.DB_PASSWORD ?? 'postgres',
  database: process.env.DB_NAME ?? 'kiosk_db',
  entities: [Teacher, Equipment, EquipmentIncident, Transaction, TransactionItem],
  migrations: ['dist/database/migrations/*.js'],
  synchronize: false,
  logging: true,
});
