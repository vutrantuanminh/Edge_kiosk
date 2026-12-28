import { Logger, Module } from '@nestjs/common';
import { ConfigModule, ConfigService } from '@nestjs/config';
import { TypeOrmModule } from '@nestjs/typeorm';
import databaseConfig from './config/database.config.js';
import { Admin } from './admins/admin.entity.js';
import { LectureHall } from './lecture-halls/lecture-hall.entity.js';
import { Manager } from './managers/manager.entity.js';
import { Teacher } from './teachers/teacher.entity.js';
import { Equipment } from './equipments/equipment.entity.js';
import { EquipmentIncident } from './equipments/equipment-incident.entity.js';
import { Transaction } from './transactions/transaction.entity.js';
import { TransactionItem } from './transactions/transaction-item.entity.js';
import { SuperManager } from './super-managers/super-manager.entity.js';
import { AdminsModule } from './admins/admins.module.js';
import { LectureHallsModule } from './lecture-halls/lecture-halls.module.js';
import { ManagersModule } from './managers/managers.module.js';
import { SuperManagersModule } from './super-managers/super-managers.module.js';
import { TeachersModule } from './teachers/teachers.module.js';
import { EquipmentsModule } from './equipments/equipments.module.js';
import { TransactionsModule } from './transactions/transactions.module.js';
import { AppController } from './app.controller.js';
import { AppService } from './app.service.js';

@Module({
  imports: [
    // Load .env toàn cục
    ConfigModule.forRoot({
      isGlobal: true,
      load: [databaseConfig],
    }),

    // Kết nối PostgreSQL qua TypeORM
    TypeOrmModule.forRootAsync({
      inject: [ConfigService],
      useFactory: (config: ConfigService) => {
        const isProd = process.env.NODE_ENV === 'production';
        const synchronize = !isProd || process.env.TYPEORM_SYNCHRONIZE === 'true';
        if (synchronize) {
          Logger.warn(
            'TypeORM synchronize=true đang bật (chỉ dùng cho dev; đặt NODE_ENV=production khi triển khai thật).',
            'AppModule',
          );
        }
        return {
          type: 'postgres',
          host: config.get<string>('database.host'),
          port: config.get<number>('database.port'),
          username: config.get<string>('database.username'),
          password: config.get<string>('database.password'),
          database: config.get<string>('database.name'),
          entities: [
            Admin,
            SuperManager,
            LectureHall,
            Manager,
            Teacher,
            Equipment,
            EquipmentIncident,
            Transaction,
            TransactionItem,
          ],
          // synchronize tự động tắt khi NODE_ENV=production trừ khi bật tường minh
          synchronize,
          logging: !isProd,
        };
      },
    }),

    AdminsModule,
    SuperManagersModule,
    LectureHallsModule,
    ManagersModule,
    TeachersModule,
    EquipmentsModule,
    TransactionsModule,
  ],
  controllers: [AppController],
  providers: [AppService],
})
export class AppModule {}
