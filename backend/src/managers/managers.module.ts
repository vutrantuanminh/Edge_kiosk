import { Module } from '@nestjs/common';
import { TypeOrmModule } from '@nestjs/typeorm';
import { Manager } from './manager.entity.js';
import { LectureHall } from '../lecture-halls/lecture-hall.entity.js';
import { ManagersService } from './managers.service.js';
import { ManagersController } from './managers.controller.js';

@Module({
  imports: [TypeOrmModule.forFeature([Manager, LectureHall])],
  controllers: [ManagersController],
  providers: [ManagersService],
  exports: [ManagersService],
})
export class ManagersModule {}

