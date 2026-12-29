import {
  IsUUID,
  IsArray,
  ArrayUnique,
  IsString,
  IsOptional,
  MaxLength,
  IsISO8601,
  IsIn,
  IsNotEmpty,
  ValidateNested,
} from 'class-validator';
import { Type } from 'class-transformer';
import { EquipmentStatus } from '../../equipments/equipment.entity.js';

export class ReturnIncidentDto {
  @IsString()
  @IsNotEmpty()
  @MaxLength(64)
  epc: string;

  @IsIn([EquipmentStatus.DAMAGED, EquipmentStatus.LOST])
  status: EquipmentStatus.DAMAGED | EquipmentStatus.LOST;

  @IsOptional()
  @IsString()
  @MaxLength(150)
  reportedBy?: string;

  @IsOptional()
  @IsString()
  reason?: string;
}

export class ReturnDto {
  @IsUUID()
  teacherId: string;

  @IsArray()
  @ArrayUnique()
  @IsString({ each: true })
  scannedEpcList: string[];

  @IsOptional()
  @IsString()
  @MaxLength(64)
  borrowRef?: string;

  @IsOptional()
  @IsString()
  @MaxLength(64)
  clientTxId?: string;

  @IsOptional()
  @IsISO8601()
  occurredAt?: string;

  @IsOptional()
  @IsUUID()
  lectureHallId?: string;

  @IsOptional()
  @IsArray()
  @ValidateNested({ each: true })
  @Type(() => ReturnIncidentDto)
  incidents?: ReturnIncidentDto[];
}
