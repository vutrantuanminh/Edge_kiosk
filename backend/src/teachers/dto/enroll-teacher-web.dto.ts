import { IsString, IsNotEmpty, IsOptional, IsEnum, MaxLength } from 'class-validator';
import { TeacherRole } from '../teacher.entity.js';

export class EnrollTeacherWebDto {
  @IsString()
  @IsNotEmpty()
  @MaxLength(20)
  employeeCode: string;

  @IsString()
  @IsNotEmpty()
  @MaxLength(100)
  name: string;

  @IsOptional()
  @IsString()
  @MaxLength(100)
  department?: string;

  @IsOptional()
  @IsEnum(TeacherRole)
  role?: TeacherRole;

  @IsString()
  @IsNotEmpty()
  imageBase64: string;
}

