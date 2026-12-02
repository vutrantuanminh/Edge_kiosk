import { Module } from '@nestjs/common';
import { TypeOrmModule } from '@nestjs/typeorm';
import { Teacher } from './teacher.entity.js';
import { TeachersService } from './teachers.service.js';
import { TeachersController } from './teachers.controller.js';
import { Transaction } from '../transactions/transaction.entity.js';

@Module({
  imports: [TypeOrmModule.forFeature([Teacher, Transaction])],
  controllers: [TeachersController],
  providers: [TeachersService],
  exports: [TeachersService],
})
export class TeachersModule {}

