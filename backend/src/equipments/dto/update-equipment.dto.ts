import { IsString, IsNotEmpty, IsOptional, MaxLength, IsEnum, IsUUID, IsISO8601 } from 'class-validator';
import { EquipmentStatus } from '../equipment.entity.js';

export class UpdateEquipmentDto {
  @IsOptional()
  @IsString()
  @IsNotEmpty()
  @MaxLength(64)
  epc?: string;

  @IsOptional()
  @IsString()
  @IsNotEmpty()
  @MaxLength(100)
  name?: string;

  @IsOptional()
  @IsString()
  @IsNotEmpty()
  @MaxLength(50)
  type?: string;

  @IsOptional()
  @IsString()
  @MaxLength(50)
  room?: string | null;

  @IsOptional()
  @IsUUID()
  lectureHallId?: string;

  @IsOptional()
  @IsUUID()
  createdByManagerId?: string;

  @IsOptional()
  @IsString()
  notes?: string;

  @IsOptional()
  @IsEnum(EquipmentStatus)
  status?: EquipmentStatus;

  @IsOptional()
  @IsString()
  @MaxLength(150)
  reportedBy?: string | null;

  @IsOptional()
  @IsISO8601()
  reportedAt?: string | null;

  @IsOptional()
  @IsString()
  reportReason?: string | null;
}
