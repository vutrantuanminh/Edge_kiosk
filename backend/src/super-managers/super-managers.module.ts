import { Module } from '@nestjs/common';
import { TypeOrmModule } from '@nestjs/typeorm';
import { SuperManager } from './super-manager.entity.js';
import { SuperManagersService } from './super-managers.service.js';
import { SuperManagersController } from './super-managers.controller.js';

@Module({
  imports: [TypeOrmModule.forFeature([SuperManager])],
  controllers: [SuperManagersController],
  providers: [SuperManagersService],
  exports: [SuperManagersService],
})
export class SuperManagersModule {}

