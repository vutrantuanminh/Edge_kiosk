import { IsString, IsNotEmpty, IsOptional, MaxLength, IsUUID, IsEnum } from 'class-validator';
import { ManagerStatus } from '../manager.entity.js';

export class CreateManagerDto {
  @IsString()
  @IsNotEmpty()
  @MaxLength(20)
  managerCode: string; // 'CB001'

  @IsString()
  @IsNotEmpty()
  @MaxLength(100)
  fullName: string;

  @IsUUID()
  @IsNotEmpty()
  lectureHallId: string;

  @IsOptional()
  @IsString()
  @MaxLength(20)
  phone?: string;

  @IsOptional()
  @IsString()
  @MaxLength(64)
  rfidCardEpc?: string;

  @IsOptional()
  @IsEnum(ManagerStatus)
  status?: ManagerStatus;
}

