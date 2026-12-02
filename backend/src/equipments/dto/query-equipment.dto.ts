import { IsOptional, IsString, IsEnum } from 'class-validator';
import { EquipmentStatus } from '../equipment.entity.js';

export class QueryEquipmentDto {
  @IsOptional()
  @IsString()
  search?: string;

  @IsOptional()
  @IsString()
  type?: string;

  @IsOptional()
  @IsEnum(EquipmentStatus)
  status?: EquipmentStatus;
}
