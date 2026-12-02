import { Module } from '@nestjs/common';
import { TypeOrmModule } from '@nestjs/typeorm';
import { LectureHall } from './lecture-hall.entity.js';
import { LectureHallsService } from './lecture-halls.service.js';
import { LectureHallsController } from './lecture-halls.controller.js';

@Module({
  imports: [TypeOrmModule.forFeature([LectureHall])],
  controllers: [LectureHallsController],
  providers: [LectureHallsService],
  exports: [LectureHallsService],
})
export class LectureHallsModule {}

