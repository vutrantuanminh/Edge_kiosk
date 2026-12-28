import { Module } from '@nestjs/common';
import { TypeOrmModule } from '@nestjs/typeorm';
import { Equipment } from './equipment.entity.js';
import { EquipmentIncident } from './equipment-incident.entity.js';
import { TransactionItem } from '../transactions/transaction-item.entity.js';
import { EquipmentsService } from './equipments.service.js';
import { EquipmentsController } from './equipments.controller.js';

@Module({
  imports: [TypeOrmModule.forFeature([Equipment, EquipmentIncident, TransactionItem])],
  controllers: [EquipmentsController],
  providers: [EquipmentsService],
  exports: [EquipmentsService],
})
export class EquipmentsModule {}
