import { IsString, IsNotEmpty, IsOptional, IsEnum, MaxLength, IsUUID } from 'class-validator';
import { TeacherRole, TeacherStatus } from '../teacher.entity.js';

export class UpdateTeacherDto {
  @IsOptional()
  @IsString()
  @IsNotEmpty()
  @MaxLength(20)
  employeeCode?: string;

  @IsOptional()
  @IsString()
  @IsNotEmpty()
  @MaxLength(100)
  name?: string;

  @IsOptional()
  @IsString()
  @MaxLength(100)
  department?: string;

  @IsOptional()
  @IsUUID()
  createdByManagerId?: string;

  @IsOptional()
  @IsEnum(TeacherRole)
  role?: TeacherRole;

  @IsOptional()
  @IsEnum(TeacherStatus)
  status?: TeacherStatus;

  @IsOptional()
  @IsString()
  @MaxLength(255)
  embeddingPath?: string | null;
}

export class UpdateTeacherStatusDto {
  @IsEnum(TeacherStatus)
  status: TeacherStatus;
}

export class UpdateEmbeddingPathDto {
  @IsString()
  @IsNotEmpty()
  @MaxLength(255)
  embeddingPath: string;
}
